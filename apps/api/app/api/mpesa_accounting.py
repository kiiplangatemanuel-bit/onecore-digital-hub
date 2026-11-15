"""Controlled M-Pesa settlement accounting: mapping, maker-checker, posting and reversal."""
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AccountingAccount, AccountingJournal, AccountingJournalLine, AccountingFiscalPeriod, AuditEvent
from app.core.mpesa_settlement_models import MpesaSettlementBatch, MpesaSettlementLine
from app.core.mpesa_accounting_models import MpesaAccountingMapping, MpesaAccountingPosting
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, branch_scope_ids

router = APIRouter(prefix="/api/v1/integrations/mpesa/accounting", tags=["M-Pesa accounting"])
CENT = Decimal("0.01")
FINANCE_ROLES = {"org_admin", "accountant"}


class MappingIn(BaseModel):
    collection_clearing_account_id: int = Field(gt=0)
    collection_counter_account_id: int = Field(gt=0)
    payout_clearing_account_id: int = Field(gt=0)
    payout_counter_account_id: int = Field(gt=0)
    refund_clearing_account_id: int = Field(gt=0)
    refund_debit_account_id: int = Field(gt=0)


class ReversalIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


def _require_finance(membership):
    if (membership.role or "").lower() not in FINANCE_ROLES:
        raise HTTPException(403, "M-Pesa accounting approval requires an organization administrator or accountant")


def _require_org_scope(membership):
    if branch_scope_ids(membership) is not None:
        raise HTTPException(403, "M-Pesa settlement batches are organization-wide; organization-wide branch access is required")


def _mapping_payload(mapping):
    if not mapping:
        return None
    return {name: getattr(mapping, name) for name in MappingIn.model_fields}


def _validate_mapping(db, organization_id, values):
    ids = set(values.values())
    if len(ids) != len(values):
        raise HTTPException(422, "Each M-Pesa clearing and counterpart role must use a distinct ledger account")
    accounts = db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == organization_id,
        AccountingAccount.is_active.is_(True),
        AccountingAccount.id.in_(ids),
    ).all()
    by_id = {row.id: row for row in accounts}
    if set(by_id) != ids:
        raise HTTPException(422, "Every mapped account must be active and owned by this organization")
    expected = {
        "collection_clearing_account_id": {"asset"},
        "collection_counter_account_id": {"asset", "revenue"},
        "payout_clearing_account_id": {"asset"},
        "payout_counter_account_id": {"liability"},
        "refund_clearing_account_id": {"asset"},
        "refund_debit_account_id": {"expense", "revenue"},
    }
    for field, allowed in expected.items():
        if by_id[values[field]].account_type not in allowed:
            raise HTTPException(422, f"{field} must map to an account of type: {', '.join(sorted(allowed))}")


def _journal_lines(batch, statement_lines, mapping):
    result = []
    for row in statement_lines:
        amount = Decimal(str(row.amount)).quantize(CENT)
        if amount <= 0 or row.status != "matched":
            raise HTTPException(409, "Only positive, matched statement lines can be posted")
        if row.matched_type == "collection" and row.transaction_type == "collection":
            debit, credit = mapping.collection_clearing_account_id, mapping.collection_counter_account_id
            memo = f"M-Pesa collection {row.receipt_number}"
        elif row.matched_type == "supplier_payout" and row.transaction_type == "payout":
            debit, credit = mapping.payout_counter_account_id, mapping.payout_clearing_account_id
            memo = f"M-Pesa supplier payout {row.receipt_number}"
        elif row.matched_type == "refund" and row.transaction_type == "payout":
            debit, credit = mapping.refund_debit_account_id, mapping.refund_clearing_account_id
            memo = f"M-Pesa refund {row.receipt_number}"
        else:
            raise HTTPException(409, f"Unsupported or inconsistent matched settlement type for receipt {row.receipt_number}")
        result.extend([
            {"account_id": debit, "description": memo, "debit": amount, "credit": Decimal("0.00")},
            {"account_id": credit, "description": memo, "debit": Decimal("0.00"), "credit": amount},
        ])
    debits = sum((line["debit"] for line in result), Decimal("0.00")).quantize(CENT)
    credits = sum((line["credit"] for line in result), Decimal("0.00")).quantize(CENT)
    if not result or debits <= 0 or debits != credits:
        raise HTTPException(409, "Settlement journal must contain positive, exactly balanced debit and credit totals")
    return result


def _assert_period_open(db, organization_id, entry_date):
    closed = db.query(AccountingFiscalPeriod).filter(
        AccountingFiscalPeriod.organization_id == organization_id,
        AccountingFiscalPeriod.status == "closed",
        AccountingFiscalPeriod.start_date <= entry_date,
        AccountingFiscalPeriod.end_date >= entry_date,
    ).first()
    if closed:
        raise HTTPException(409, f"Settlement date falls in closed fiscal period {closed.code}")


@router.get("/mapping")
def get_mapping(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    row = db.query(MpesaAccountingMapping).filter_by(organization_id=membership.organization_id).first()
    return _mapping_payload(row)


@router.put("/mapping")
def put_mapping(payload: MappingIn, membership=Depends(active_membership),
                user=Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    _require_finance(membership)
    _require_org_scope(membership)
    values = payload.model_dump()
    _validate_mapping(db, membership.organization_id, values)
    row = db.query(MpesaAccountingMapping).filter_by(
        organization_id=membership.organization_id
    ).with_for_update().first()
    if row is None:
        row = MpesaAccountingMapping(organization_id=membership.organization_id,
                                     updated_by=user.id, **values)
        db.add(row)
    else:
        for key, value in values.items():
            setattr(row, key, value)
        row.updated_by = user.id
        row.updated_at = datetime.now(timezone.utc)
    db.add(AuditEvent(organization_id=membership.organization_id, actor_user_id=user.id,
        action="mpesa.accounting.mapping.updated", resource_type="mpesa_accounting_mapping",
        resource_id=str(membership.organization_id), detail="M-Pesa GL mappings updated"))
    db.commit()
    return _mapping_payload(row)


@router.post("/batches/{batch_id}/submit")
def submit_batch(batch_id: int, membership=Depends(active_membership),
                 user=Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "create")
    _require_org_scope(membership)
    batch = db.query(MpesaSettlementBatch).filter_by(
        id=batch_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not batch:
        raise HTTPException(404, "Settlement batch not found")
    if batch.status != "reconciled" or batch.exception_lines != 0 or batch.total_lines != batch.matched_lines:
        raise HTTPException(409, "Only fully reconciled batches with zero exceptions can be submitted")
    lines = db.query(MpesaSettlementLine).filter_by(
        organization_id=membership.organization_id, batch_id=batch.id
    ).order_by(MpesaSettlementLine.id).with_for_update().all()
    if not lines or any(row.status != "matched" for row in lines):
        raise HTTPException(409, "Every statement line must be matched before submission")
    total = sum((Decimal(str(row.amount)) for row in lines), Decimal("0.00")).quantize(CENT)
    if total != Decimal(str(batch.total_amount)).quantize(CENT) or total != Decimal(str(batch.matched_amount)).quantize(CENT):
        raise HTTPException(409, "Persisted statement totals do not agree; reconcile the batch before submission")
    mapping = db.query(MpesaAccountingMapping).filter_by(organization_id=membership.organization_id).first()
    if not mapping:
        raise HTTPException(409, "Configure M-Pesa clearing and counterpart account mappings first")
    _journal_lines(batch, lines, mapping)
    row = db.query(MpesaAccountingPosting).filter_by(
        organization_id=membership.organization_id, batch_id=batch.id
    ).with_for_update().first()
    if row:
        if row.status in {"pending", "posted"}:
            return {"id": row.id, "status": row.status, "journal_id": row.journal_id}
        raise HTTPException(409, "This settlement batch has already been reversed and cannot be resubmitted")
    row = MpesaAccountingPosting(organization_id=membership.organization_id,
                                 batch_id=batch.id, submitted_by=user.id, status="pending")
    db.add(row)
    db.add(AuditEvent(organization_id=membership.organization_id, actor_user_id=user.id,
        action="mpesa.accounting.submitted", resource_type="mpesa_settlement_batch",
        resource_id=str(batch.id), detail=f"posting_id_pending;lines={len(lines)};amount={total}"))
    db.commit()
    return {"id": row.id, "status": row.status, "batch_id": batch.id, "amount": str(total)}


@router.post("/batches/{batch_id}/approve")
def approve_batch(batch_id: int, membership=Depends(active_membership),
                  user=Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "update")
    _require_finance(membership)
    _require_org_scope(membership)
    batch = db.query(MpesaSettlementBatch).filter_by(
        id=batch_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not batch:
        raise HTTPException(404, "Settlement batch not found")
    posting = db.query(MpesaAccountingPosting).filter_by(
        organization_id=membership.organization_id, batch_id=batch.id
    ).with_for_update().first()
    if not posting or posting.status != "pending":
        raise HTTPException(409, "Settlement batch has no pending accounting approval")
    if posting.submitted_by == user.id:
        raise HTTPException(403, "The maker cannot approve their own M-Pesa settlement posting")
    if batch.status != "reconciled" or batch.exception_lines or batch.total_lines != batch.matched_lines:
        raise HTTPException(409, "Settlement batch is no longer fully reconciled")
    lines = db.query(MpesaSettlementLine).filter_by(
        organization_id=membership.organization_id, batch_id=batch.id
    ).order_by(MpesaSettlementLine.id).with_for_update().all()
    mapping = db.query(MpesaAccountingMapping).filter_by(organization_id=membership.organization_id).first()
    if not mapping:
        raise HTTPException(409, "M-Pesa accounting mapping is missing")
    _validate_mapping(db, membership.organization_id, _mapping_payload(mapping))
    if batch.exception_lines != 0 or batch.total_lines != len(lines) or batch.matched_lines != len(lines):
        raise HTTPException(409, "Settlement batch line counts are inconsistent")
    statement_total = sum((Decimal(str(row.amount)) for row in lines), Decimal("0.00")).quantize(CENT)
    if statement_total != Decimal(str(batch.total_amount)).quantize(CENT) or statement_total != Decimal(str(batch.matched_amount)).quantize(CENT):
        raise HTTPException(409, "Settlement totals changed; reconcile the batch again")
    journal_lines = _journal_lines(batch, lines, mapping)
    entry_date = max(row.transaction_at for row in lines).astimezone(timezone.utc)
    _assert_period_open(db, membership.organization_id, entry_date)
    journal = AccountingJournal(
        organization_id=membership.organization_id, branch_id=None,
        journal_number=f"MPESA-STL-{batch.id}",
        reference=f"MPESA-SETTLEMENT-BATCH:{batch.id}",
        memo=f"M-Pesa settlement batch {batch.id}", status="posted",
        entry_date=entry_date, created_by=posting.submitted_by,
        posted_by=user.id, posted_at=datetime.now(timezone.utc),
    )
    db.add(journal)
    db.flush()
    for line in journal_lines:
        db.add(AccountingJournalLine(
            organization_id=membership.organization_id, journal_id=journal.id,
            account_id=line["account_id"], branch_id=None, description=line["description"],
            debit=line["debit"], credit=line["credit"],
        ))
    posting.journal_id = journal.id
    posting.status = "posted"
    posting.approved_by = user.id
    posting.approved_at = datetime.now(timezone.utc)
    db.add(AuditEvent(organization_id=membership.organization_id, actor_user_id=user.id,
        action="mpesa.accounting.posted", resource_type="accounting_journal",
        resource_id=str(journal.id),
        detail=f"batch_id={batch.id};debits={sum((x['debit'] for x in journal_lines), Decimal('0.00'))};credits={sum((x['credit'] for x in journal_lines), Decimal('0.00'))}"))
    db.commit()
    return {"id": posting.id, "status": posting.status, "batch_id": batch.id, "journal_id": journal.id}


@router.post("/batches/{batch_id}/reverse")
def reverse_batch(batch_id: int, payload: ReversalIn,
                  membership=Depends(active_membership), user=Depends(current_user),
                  db: Session = Depends(get_db)):
    require_permission(membership, "update")
    _require_finance(membership)
    _require_org_scope(membership)
    posting = db.query(MpesaAccountingPosting).filter_by(
        organization_id=membership.organization_id, batch_id=batch_id
    ).with_for_update().first()
    if not posting:
        raise HTTPException(404, "Posted M-Pesa settlement journal not found")
    if posting.status != "posted" or not posting.journal_id:
        raise HTTPException(409, "Only a posted M-Pesa settlement journal can be reversed")
    if posting.approved_by == user.id or posting.submitted_by == user.id:
        raise HTTPException(403, "Reversal requires a different finance user from the maker and original approver")
    original = db.query(AccountingJournal).filter_by(
        id=posting.journal_id, organization_id=membership.organization_id, status="posted"
    ).first()
    if not original:
        raise HTTPException(409, "Original posted journal is missing")
    original_lines = db.query(AccountingJournalLine).filter_by(
        organization_id=membership.organization_id, journal_id=original.id
    ).order_by(AccountingJournalLine.id).all()
    if not original_lines:
        raise HTTPException(409, "Original journal has no lines")
    entry_date = datetime.now(timezone.utc)
    _assert_period_open(db, membership.organization_id, entry_date)
    reversal = AccountingJournal(
        organization_id=membership.organization_id, branch_id=original.branch_id,
        journal_number=f"MPESA-REV-{batch_id}",
        reference=f"REVERSAL-OF:{original.journal_number}",
        memo=f"Reversal of M-Pesa settlement batch {batch_id}: {payload.reason}",
        status="posted", entry_date=entry_date, created_by=user.id,
        posted_by=user.id, posted_at=entry_date,
    )
    db.add(reversal)
    db.flush()
    for line in original_lines:
        db.add(AccountingJournalLine(
            organization_id=membership.organization_id, journal_id=reversal.id,
            account_id=line.account_id, branch_id=line.branch_id,
            description=f"Reversal: {line.description}",
            debit=line.credit, credit=line.debit,
        ))
    posting.status = "reversed"
    posting.reversal_journal_id = reversal.id
    posting.reversed_by = user.id
    posting.reversal_reason = payload.reason
    posting.reversed_at = entry_date
    db.add(AuditEvent(organization_id=membership.organization_id, actor_user_id=user.id,
        action="mpesa.accounting.reversed", resource_type="accounting_journal",
        resource_id=str(reversal.id), detail=f"original_journal_id={original.id};batch_id={batch_id};reason={payload.reason}"))
    db.commit()
    return {"id": posting.id, "status": posting.status, "journal_id": original.id,
            "reversal_journal_id": reversal.id}


@router.get("/batches")
def list_accounting_postings(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    rows = db.query(MpesaAccountingPosting).filter_by(
        organization_id=membership.organization_id
    ).order_by(MpesaAccountingPosting.id.desc()).limit(200).all()
    return [{"id": row.id, "batch_id": row.batch_id, "status": row.status,
             "journal_id": row.journal_id, "reversal_journal_id": row.reversal_journal_id,
             "submitted_by": row.submitted_by, "approved_by": row.approved_by}
            for row in rows]
