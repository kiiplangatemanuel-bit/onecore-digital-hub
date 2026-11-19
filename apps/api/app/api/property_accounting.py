"""Property rent, receipt and tenant-deposit subledger with immutable GL links."""
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AccountingJournal, AccountingJournalLine, AuditEvent, Record, User
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch, branch_scope_ids
from app.api.industry_workflows import _assert_industry_branch
from app.api.routes import _accounting_get_accounts, _accounting_make_journal

router = APIRouter(prefix="/api/v1/property", tags=["property rent accounting"])
CENT = Decimal("0.01")


def _money(value):
    try:
        return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    except Exception:
        raise HTTPException(422, "Invalid monetary amount")


def _record(db, membership, record_id, record_type):
    row = db.query(Record).filter_by(
        id=record_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type=f"property.{record_type}",
    ).with_for_update().first()
    if not row or (row.branch_id and not can_access_branch(membership, row.branch_id)):
        raise HTTPException(404, "Property record not found")
    _assert_industry_branch(membership, row.branch_id)
    return row


def _audit(db, membership, user, action, row, detail):
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action=action, resource_type="property.rent_invoice",
        resource_id=str(row.id), detail=detail[:1000],
    ))


class RentInvoiceIn(BaseModel):
    lease_id: int = Field(gt=0)
    tenant_id: int = Field(gt=0)
    invoice_number: str = Field(min_length=3, max_length=80)
    amount: Decimal = Field(gt=0, le=Decimal("9999999999999999"), multiple_of=CENT)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    issue_date: date
    due_date: date
    receivable_account_id: int = Field(gt=0)
    revenue_account_id: int = Field(gt=0)


class RentEntryIn(BaseModel):
    entry_type: str = Field(pattern=r"^(receipt|deposit|deposit_application|deposit_refund)$")
    amount: Decimal = Field(gt=0, le=Decimal("9999999999999999"), multiple_of=CENT)
    effective_date: date
    description: str = Field(min_length=2, max_length=240)
    idempotency_key: str = Field(min_length=8, max_length=100)
    cash_account_id: int | None = Field(default=None, gt=0)
    receivable_account_id: int | None = Field(default=None, gt=0)
    deposit_liability_account_id: int | None = Field(default=None, gt=0)
    provider_reference: str = Field(default="", max_length=120)


@router.post("/rent-invoices", status_code=201)
def create_rent_invoice(payload: RentInvoiceIn, membership=Depends(active_membership),
                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "create")
    if payload.due_date < payload.issue_date:
        raise HTTPException(422, "Rent invoice due date cannot precede issue date")
    lease = _record(db, membership, payload.lease_id, "leases")
    lease_data = lease.data or {}
    if lease_data.get("status") != "active":
        raise HTTPException(409, "Rent can only be invoiced against an active lease")
    if str(lease_data.get("tenant_id")) != str(payload.tenant_id):
        raise HTTPException(409, "Tenant does not match the selected lease")
    tenant = _record(db, membership, payload.tenant_id, "tenants")
    if (tenant.branch_id != lease.branch_id or (tenant.data or {}).get("status") != "active"):
        raise HTTPException(409, "Tenant is inactive or belongs to another branch")
    duplicate = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="industry_operations",
        record_type="property.rent_invoices",
    ).all()
    if any((row.data or {}).get("invoice_number") == payload.invoice_number for row in duplicate):
        raise HTTPException(409, "Rent invoice number already exists")
    amount = _money(payload.amount)
    accounts = _accounting_get_accounts(db, membership.organization_id,
                                         {payload.receivable_account_id, payload.revenue_account_id})
    if payload.receivable_account_id == payload.revenue_account_id:
        raise HTTPException(422, "Receivable and rent revenue accounts must be distinct")
    if accounts[payload.receivable_account_id].account_type != "asset" or accounts[payload.revenue_account_id].account_type != "revenue":
        raise HTTPException(422, "Rent invoicing requires an asset receivable and revenue account")
    journal = _accounting_make_journal(
        db, membership, user, payload.issue_date, f"PROPERTY-RENT-{payload.invoice_number}",
        f"Rent invoice {payload.invoice_number}",
        [
            {"account_id": payload.receivable_account_id, "description": "Tenant rent receivable", "debit": amount, "credit": Decimal("0")},
            {"account_id": payload.revenue_account_id, "description": "Rent revenue", "debit": Decimal("0"), "credit": amount},
        ], lease.branch_id,
    )
    row = Record(
        organization_id=membership.organization_id, module_key="industry_operations",
        record_type="property.rent_invoices", branch_id=lease.branch_id, created_by=user.id,
        data={
            "status": "issued", "lease_id": lease.id, "tenant_id": tenant.id,
            "invoice_number": payload.invoice_number, "amount": str(amount),
            "currency": payload.currency.upper(), "issue_date": payload.issue_date.isoformat(),
            "due_date": payload.due_date.isoformat(), "receivable_account_id": payload.receivable_account_id,
            "revenue_account_id": payload.revenue_account_id, "journal_id": journal.id, "journal_account_ids": [payload.receivable_account_id, payload.revenue_account_id],
            "entries": [], "balance_due": str(amount), "deposit_balance": "0.00",
        },
    )
    db.add(row)
    db.flush()
    _audit(db, membership, user, "property.rent.invoice_issued", row,
           f"invoice={payload.invoice_number};amount={amount};journal_id={journal.id}")
    db.commit()
    db.refresh(row)
    return {"id": row.id, **row.data, "branch_id": row.branch_id}


@router.post("/rent-invoices/{invoice_id}/entries", status_code=201)
def post_rent_entry(invoice_id: int, payload: RentEntryIn, membership=Depends(active_membership),
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "create")
    invoice = _record(db, membership, invoice_id, "rent_invoices")
    data = dict(invoice.data or {})
    if data.get("status") not in {"issued", "part_paid", "overdue", "paid"}:
        raise HTTPException(409, "Rent invoice is not open for accounting entries")
    entries = list(data.get("entries") or [])
    prior = next((e for e in entries if e.get("idempotency_key") == payload.idempotency_key), None)
    if prior:
        if prior.get("entry_type") != payload.entry_type or _money(prior.get("amount")) != _money(payload.amount):
            raise HTTPException(409, "Idempotency key was reused with different rent entry data")
        return {"status": "already_applied", "invoice_id": invoice.id, **prior}
    amount = _money(payload.amount)
    due = _money(data.get("balance_due", "0"))
    deposit = _money(data.get("deposit_balance", "0"))
    kind = payload.entry_type
    if kind in {"receipt", "deposit"} and not payload.cash_account_id:
        raise HTTPException(422, "A cash/bank asset account is required")
    if kind in {"receipt", "deposit"} and payload.provider_reference.strip():
        all_invoices = db.query(Record).filter_by(
            organization_id=membership.organization_id, module_key="industry_operations",
            record_type="property.rent_invoices").all()
        if any(e.get("provider_reference") == payload.provider_reference.strip()
               for inv in all_invoices for e in ((inv.data or {}).get("entries") or [])):
            raise HTTPException(409, "Payment reference has already been recorded")
    if kind == "receipt":
        if amount > due or not payload.receivable_account_id:
            raise HTTPException(422, "Receipt cannot exceed rent arrears and requires the receivable account")
        ids = {payload.cash_account_id, payload.receivable_account_id}
        expected = {payload.cash_account_id: "asset", payload.receivable_account_id: "asset"}
        lines = [
            {"account_id": payload.cash_account_id, "description": "Rent receipt", "debit": amount, "credit": Decimal("0")},
            {"account_id": payload.receivable_account_id, "description": "Clear tenant receivable", "debit": Decimal("0"), "credit": amount},
        ]
        due -= amount
    elif kind == "deposit":
        if not payload.deposit_liability_account_id:
            raise HTTPException(422, "Tenant deposit requires a deposit-liability account")
        ids = {payload.cash_account_id, payload.deposit_liability_account_id}
        expected = {payload.cash_account_id: "asset", payload.deposit_liability_account_id: "liability"}
        lines = [
            {"account_id": payload.cash_account_id, "description": "Tenant deposit received", "debit": amount, "credit": Decimal("0")},
            {"account_id": payload.deposit_liability_account_id, "description": "Tenant deposit liability", "debit": Decimal("0"), "credit": amount},
        ]
        deposit += amount
    elif kind == "deposit_application":
        if not payload.deposit_liability_account_id or not payload.receivable_account_id or amount > min(deposit, due):
            raise HTTPException(422, "Deposit application exceeds available deposit or rent arrears")
        ids = {payload.deposit_liability_account_id, payload.receivable_account_id}
        expected = {payload.deposit_liability_account_id: "liability", payload.receivable_account_id: "asset"}
        lines = [
            {"account_id": payload.deposit_liability_account_id, "description": "Release tenant deposit liability", "debit": amount, "credit": Decimal("0")},
            {"account_id": payload.receivable_account_id, "description": "Apply deposit to rent receivable", "debit": Decimal("0"), "credit": amount},
        ]
        deposit -= amount
        due -= amount
    else:
        if not payload.deposit_liability_account_id or not payload.cash_account_id or amount > deposit:
            raise HTTPException(422, "Deposit refund exceeds refundable balance or lacks accounts")
        ids = {payload.deposit_liability_account_id, payload.cash_account_id}
        expected = {payload.deposit_liability_account_id: "liability", payload.cash_account_id: "asset"}
        lines = [
            {"account_id": payload.deposit_liability_account_id, "description": "Release tenant deposit liability", "debit": amount, "credit": Decimal("0")},
            {"account_id": payload.cash_account_id, "description": "Tenant deposit refund", "debit": Decimal("0"), "credit": amount},
        ]
        deposit -= amount
    if len(ids) != 2:
        raise HTTPException(422, "Rent entry requires two distinct ledger accounts")
    accounts = _accounting_get_accounts(db, membership.organization_id, ids)
    for account_id, account_type in expected.items():
        if accounts[account_id].account_type != account_type:
            raise HTTPException(422, f"Account {account_id} must be an active {account_type} account")
    journal = _accounting_make_journal(
        db, membership, user, payload.effective_date,
        f"PROPERTY-RENT-{invoice.id}-{payload.idempotency_key}",
        f"Property rent {kind} for invoice {data.get('invoice_number')}", lines, invoice.branch_id,
    )
    event = {
        "entry_type": kind, "amount": str(amount), "effective_date": payload.effective_date.isoformat(),
        "description": payload.description.strip(), "idempotency_key": payload.idempotency_key,
        "provider_reference": payload.provider_reference.strip(), "journal_id": journal.id,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "account_ids": sorted(ids),
    }
    entries.append(event)
    data.update(entries=entries, balance_due=str(due), deposit_balance=str(deposit),
                status="paid" if due == 0 else ("part_paid" if due < _money(data["amount"]) else "issued"))
    invoice.data = data
    invoice.updated_at = datetime.now(timezone.utc)
    _audit(db, membership, user, f"property.rent.{kind}", invoice,
           f"amount={amount};journal_id={journal.id};idempotency_key={payload.idempotency_key}")
    db.commit()
    return {"status": "posted", "invoice_id": invoice.id, **event,
            "balance_due": str(due), "deposit_balance": str(deposit)}


def _reconcile_rent_invoice(db, membership, invoice):
    data = invoice.data or {}
    issues = []
    amount = _money(data.get("amount", "0"))
    due = Decimal("0.00")
    deposit = Decimal("0.00")
    journal_ids = set()
    invoice_journal = db.query(AccountingJournal).filter_by(
        id=data.get("journal_id"), organization_id=membership.organization_id).first()
    if (not invoice_journal or invoice_journal.status != "posted"
            or invoice_journal.reference != f"PROPERTY-RENT-{data.get('invoice_number')}"
            or invoice_journal.branch_id != invoice.branch_id
            or invoice_journal.entry_date.date().isoformat() != data.get("issue_date")):
        issues.append("rent_invoice_journal_link_invalid")
    else:
        jl = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id, journal_id=invoice_journal.id).all()
        if (len(jl) != 2 or sum((Decimal(x.debit) for x in jl), Decimal("0")) != amount
                or sum((Decimal(x.credit) for x in jl), Decimal("0")) != amount
                or {x.account_id for x in jl} != set(data.get("journal_account_ids") or [])
                or any(x.branch_id != invoice.branch_id for x in jl)):
            issues.append("rent_invoice_journal_lines_mismatch")
    for entry in data.get("entries") or []:
        key, journal_id = entry.get("idempotency_key"), entry.get("journal_id")
        value = _money(entry.get("amount", "0"))
        if not key or not journal_id or journal_id in journal_ids:
            issues.append("duplicate_or_missing_entry_link")
            continue
        journal_ids.add(journal_id)
        journal = db.query(AccountingJournal).filter_by(
            id=journal_id, organization_id=membership.organization_id).first()
        if (not journal or journal.status != "posted"
                or journal.reference != f"PROPERTY-RENT-{invoice.id}-{key}"
                or journal.branch_id != invoice.branch_id
                or journal.entry_date.date().isoformat() != entry.get("effective_date")):
            issues.append("rent_entry_journal_link_invalid")
        else:
            lines = db.query(AccountingJournalLine).filter_by(
                organization_id=membership.organization_id, journal_id=journal.id).all()
            if (len(lines) != 2 or sum((Decimal(x.debit) for x in lines), Decimal("0")) != value
                    or sum((Decimal(x.credit) for x in lines), Decimal("0")) != value
                    or {x.account_id for x in lines} != set(entry.get("account_ids") or [])
                    or any(x.branch_id != invoice.branch_id for x in lines)):
                issues.append("rent_entry_journal_lines_mismatch")
        kind = entry.get("entry_type")
        if kind == "receipt":
            due -= value
        elif kind == "deposit":
            deposit += value
        elif kind == "deposit_application":
            due -= value
            deposit -= value
        elif kind == "deposit_refund":
            deposit -= value
        else:
            issues.append("unsupported_rent_entry_type")
    recomputed_due = amount + due
    if recomputed_due < 0 or _money(data.get("balance_due", "0")) != recomputed_due:
        issues.append("rent_arrears_balance_mismatch")
    if deposit < 0 or _money(data.get("deposit_balance", "0")) != deposit:
        issues.append("tenant_deposit_balance_mismatch")
    return {
        "invoice_id": invoice.id, "invoice_number": data.get("invoice_number"),
        "status": "reconciled" if not issues else "exception",
        "invoice_amount": str(amount), "balance_due": str(_money(data.get("balance_due", "0"))),
        "recomputed_arrears": str(recomputed_due), "deposit_balance": str(deposit),
        "entry_count": len(data.get("entries") or []), "issues": issues,
    }


@router.get("/rent-invoices/{invoice_id}/reconciliation")
def reconcile_rent_invoice(invoice_id: int, membership=Depends(active_membership),
                            db: Session = Depends(get_db)):
    require_permission(membership, "read")
    invoice = _record(db, membership, invoice_id, "rent_invoices")
    return _reconcile_rent_invoice(db, membership, invoice)


@router.get("/rent-arrears")
def property_rent_arrears(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    query = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="industry_operations",
        record_type="property.rent_invoices")
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return {"total_arrears": "0.00", "outstanding_balance": "0.00", "invoices": []}
        query = query.filter(Record.branch_id.in_(allowed))
    invoices = query.order_by(Record.id.asc()).all()
    today = date.today()
    overdue_total = Decimal("0.00")
    outstanding_total = Decimal("0.00")
    rows = []
    for invoice in invoices:
        data = invoice.data or {}
        balance = _money(data.get("balance_due", "0"))
        if balance <= 0:
            continue
        outstanding_total += balance
        try:
            due_date = date.fromisoformat(str(data.get("due_date")))
        except (TypeError, ValueError):
            due_date = None
        overdue = bool(due_date and due_date < today)
        if overdue:
            overdue_total += balance
        rows.append({"invoice_id": invoice.id, "invoice_number": data.get("invoice_number"),
                     "tenant_id": data.get("tenant_id"), "lease_id": data.get("lease_id"),
                     "due_date": data.get("due_date"), "days_overdue": (today - due_date).days if overdue else 0,
                     "is_overdue": overdue, "balance_due": str(balance),
                     "status": data.get("status"), "branch_id": invoice.branch_id})
    return {"total_arrears": str(overdue_total), "outstanding_balance": str(outstanding_total),
            "invoice_count": len(rows), "overdue_invoice_count": sum(1 for row in rows if row["is_overdue"]),
            "invoices": rows}
