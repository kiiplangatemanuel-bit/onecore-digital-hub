"""Shared general-ledger posting helpers for hospital, pharmacy and laboratory billing."""
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import HTTPException

from app.core.models import (
    AccountingAccount, AccountingFiscalPeriod, AccountingJournal, AccountingJournalLine,
    HealthcareAccountingMapping, HealthcareAccountingPosting, HealthcareResource,
)


def _mapping(db, organization_id):
    return db.query(HealthcareAccountingMapping).filter_by(
        organization_id=organization_id
    ).with_for_update().first()


def post_healthcare_general_ledger(
    db, membership, user, source, posting_type, *,
    revenue_kind=None, amount=None, dispense=None, payload_reader=None,
):
    """Post one healthcare source once; caller keeps this in the source transaction."""
    locked_source = db.query(HealthcareResource).filter_by(
        id=source.id, organization_id=membership.organization_id,
    ).with_for_update().first()
    if not locked_source:
        raise HTTPException(404, "Healthcare billing source is not available in this organization")
    source = locked_source
    existing = db.query(HealthcareAccountingPosting).filter_by(
        organization_id=membership.organization_id, source_resource_id=source.id,
    ).first()
    if existing:
        journal = db.query(AccountingJournal).filter_by(
            id=existing.journal_id, organization_id=membership.organization_id,
        ).first()
        expected_reference = (
            f"HEALTHCARE-{posting_type.upper()}-{source.resource_type.upper()}-{source.id}"
        )
        if (not journal or existing.posting_type != posting_type
                or journal.status != "posted"
                or journal.reference != expected_reference
                or journal.branch_id != source.branch_id):
            raise HTTPException(409, "Existing healthcare source-to-ledger link does not match this posting request")
        return journal

    mapping = _mapping(db, membership.organization_id)
    if not mapping:
        raise HTTPException(409, "Configure healthcare ledger accounts before posting")
    if source.organization_id != membership.organization_id or source.currency != mapping.currency:
        raise HTTPException(409, "Healthcare source tenant or currency does not match its ledger mapping")
    mapped_ids = [
        mapping.receivables_account_id, mapping.cash_clearing_account_id,
        mapping.clinical_revenue_account_id, mapping.pharmacy_revenue_account_id,
        mapping.laboratory_revenue_account_id, mapping.pharmacy_inventory_account_id,
        mapping.pharmacy_cogs_account_id,
    ]
    if len(set(mapped_ids)) != len(mapped_ids):
        raise HTTPException(409, "Healthcare ledger mapping must use seven distinct accounts")
    amount = Decimal(str(amount if amount is not None else source.amount or "0")).quantize(Decimal("0.01"))
    if amount <= 0:
        raise HTTPException(422, "Healthcare posting amount must be positive")

    now = datetime.now(timezone.utc)
    closed = db.query(AccountingFiscalPeriod).filter(
        AccountingFiscalPeriod.organization_id == membership.organization_id,
        AccountingFiscalPeriod.status == "closed",
        AccountingFiscalPeriod.start_date <= now,
        AccountingFiscalPeriod.end_date >= now,
    ).first()
    if closed:
        raise HTTPException(409, "Healthcare posting date falls inside a closed accounting period")

    if posting_type == "payment":
        account_ids = [mapping.cash_clearing_account_id, mapping.receivables_account_id]
        types = {mapping.cash_clearing_account_id: "asset", mapping.receivables_account_id: "asset"}
        lines = [
            (mapping.cash_clearing_account_id, "Healthcare cash clearing", amount, Decimal("0.00")),
            (mapping.receivables_account_id, "Healthcare receivable settled", Decimal("0.00"), amount),
        ]
    elif posting_type == "invoice":
        revenue_id = {
            "clinical": mapping.clinical_revenue_account_id,
            "pharmacy": mapping.pharmacy_revenue_account_id,
            "laboratory": mapping.laboratory_revenue_account_id,
        }.get(revenue_kind)
        if revenue_id is None:
            raise HTTPException(422, "Unsupported healthcare revenue category")
        account_ids = [mapping.receivables_account_id, revenue_id]
        types = {mapping.receivables_account_id: "asset", revenue_id: "income"}
        lines = [
            (mapping.receivables_account_id, "Healthcare patient receivable", amount, Decimal("0.00")),
            (revenue_id, f"Healthcare {revenue_kind} revenue", Decimal("0.00"), amount),
        ]
        if revenue_kind == "pharmacy" and dispense is not None:
            data = payload_reader(dispense)
            cost = Decimal("0.00")
            for allocation in data.get("allocations", []):
                batch = db.query(HealthcareResource).filter_by(
                    id=int(allocation["batch_id"]),
                    organization_id=membership.organization_id,
                    resource_type="pharmacy_batch",
                    branch_id=source.branch_id,
                ).first()
                if not batch:
                    raise HTTPException(409, "Dispense references a missing or out-of-branch stock batch")
                batch_data = payload_reader(batch)
                cost += (Decimal(str(batch_data["unit_cost"])) *
                         Decimal(str(allocation["quantity"]))).quantize(Decimal("0.01"))
            if cost:
                account_ids.extend([mapping.pharmacy_cogs_account_id, mapping.pharmacy_inventory_account_id])
                types.update({
                    mapping.pharmacy_cogs_account_id: "expense",
                    mapping.pharmacy_inventory_account_id: "asset",
                })
                lines.extend([
                    (mapping.pharmacy_cogs_account_id, "Pharmacy cost of goods dispensed", cost, Decimal("0.00")),
                    (mapping.pharmacy_inventory_account_id, "Pharmacy inventory issued", Decimal("0.00"), cost),
                ])
    else:
        raise HTTPException(422, "Unsupported healthcare posting type")

    accounts = db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == membership.organization_id,
        AccountingAccount.id.in_(set(account_ids)),
        AccountingAccount.is_active.is_(True),
    ).all()
    by_id = {x.id: x for x in accounts}
    if set(by_id) != set(account_ids):
        raise HTTPException(409, "Mapped healthcare account is missing, inactive or outside this organization")
    if any(by_id[key].account_type != kind for key, kind in types.items()):
        raise HTTPException(409, "Healthcare account types changed; review the accounting mapping")
    debit = sum((x[2] for x in lines), Decimal("0.00"))
    credit = sum((x[3] for x in lines), Decimal("0.00"))
    if debit != credit:
        raise HTTPException(409, "Healthcare journal is not balanced")

    journal = AccountingJournal(
        organization_id=membership.organization_id,
        branch_id=source.branch_id,
        journal_number="JRN-" + __import__("uuid").uuid4().hex[:16].upper(),
        reference=f"HEALTHCARE-{posting_type.upper()}-{source.resource_type.upper()}-{source.id}",
        memo=f"Healthcare {posting_type} source {source.id}",
        status="posted", entry_date=now, created_by=user.id, posted_by=user.id, posted_at=now,
    )
    db.add(journal)
    db.flush()
    for account_id, description, debit_value, credit_value in lines:
        db.add(AccountingJournalLine(
            organization_id=membership.organization_id, journal_id=journal.id,
            account_id=account_id, branch_id=source.branch_id,
            description=description, debit=debit_value, credit=credit_value,
        ))
    db.flush()
    db.add(HealthcareAccountingPosting(
        organization_id=membership.organization_id, source_resource_id=source.id,
        journal_id=journal.id, posting_type=posting_type, created_by=user.id,
    ))
    db.flush()
    return journal
