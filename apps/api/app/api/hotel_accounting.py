"""Hotel folio subledger entries with balanced, idempotent GL journals."""
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AccountingAccount, AccountingJournal, AccountingJournalLine, AuditEvent, Record, User
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch
from app.api.industry_workflows import _assert_industry_branch
from app.api.industry_workflows import _validate_initial_linked_relationship
from app.api.routes import _accounting_get_accounts, _accounting_make_journal

router = APIRouter(prefix="/api/v1/hotel", tags=["hotel folio accounting"])
CENT = Decimal("0.01")


def _money(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


class FolioEntryIn(BaseModel):
    entry_type: str = Field(pattern=r"^(charge|deposit|apply_deposit|refund_deposit|payment)$")
    amount: Decimal = Field(gt=0, le=Decimal("9999999999999999"), multiple_of=Decimal("0.01"))
    description: str = Field(min_length=2, max_length=240)
    effective_date: date
    idempotency_key: str = Field(min_length=8, max_length=100)
    # charge: receivable + revenue; deposit: cash + guest-deposit liability;
    # apply_deposit: guest-deposit liability + receivable control.
    receivable_account_id: int | None = Field(default=None, gt=0)
    revenue_account_id: int | None = Field(default=None, gt=0)
    cash_account_id: int | None = Field(default=None, gt=0)
    payment_account_id: int | None = Field(default=None, gt=0)
    guest_deposit_liability_account_id: int | None = Field(default=None, gt=0)
    payment_method: str = Field(default="cash", pattern=r"^(cash|card|bank_transfer)$")
    provider_reference: str = Field(default="", max_length=120)


def _folio_record(db, membership, folio_id):
    folio = db.query(Record).filter_by(
        id=folio_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type="hotel.folios",
    ).with_for_update().first()
    if not folio or (folio.branch_id and not can_access_branch(membership, folio.branch_id)):
        raise HTTPException(404, "Hotel folio not found")
    _assert_industry_branch(membership, folio.branch_id)
    _validate_initial_linked_relationship(db, membership, folio, "hotel", "folios")
    return folio


def _post_folio_entry(db, membership, user, folio, payload):
    """Append a single immutable folio event and its balanced GL journal atomically."""
    data = dict(folio.data or {})
    if data.get("status") not in {"open", "part_paid"} and not (
        data.get("status") == "settled" and payload.entry_type == "refund_deposit"
    ):
        raise HTTPException(409, "This hotel folio cannot accept the requested accounting entry")
    entries = list(data.get("entries") or [])
    prior = next((item for item in entries if item.get("idempotency_key") == payload.idempotency_key), None)
    if prior:
        comparable = (prior.get("entry_type") == payload.entry_type
                      and _money(prior.get("amount")) == _money(payload.amount)
                      and prior.get("description") == payload.description.strip()
                      and prior.get("payment_method", "cash") == payload.payment_method
                      and prior.get("provider_reference", "") == payload.provider_reference.strip())
        if not comparable:
            raise HTTPException(409, "Folio idempotency key was already used for a different entry")
        return {"status": "already_applied", **prior}

    amount = _money(payload.amount)
    if payload.entry_type == "payment":
        if payload.payment_method in {"card", "bank_transfer"} and not payload.provider_reference.strip():
            raise HTTPException(422, "Card and bank-transfer payments require a provider or bank reference")
        if payload.provider_reference.strip():
            folios = db.query(Record).filter_by(
                organization_id=membership.organization_id, module_key="industry_operations",
                record_type="hotel.folios",
            ).with_for_update().all()
            duplicate_reference = any(
                entry.get("entry_type") == "payment"
                and entry.get("provider_reference") == payload.provider_reference.strip()
                for other in folios for entry in ((other.data or {}).get("entries") or [])
            )
            if duplicate_reference:
                raise HTTPException(409, "Guest payment reference has already been recorded on a hotel folio")
    balance_due = _money(data.get("balance_due", "0"))
    deposit_balance = _money(data.get("deposit_balance", "0"))
    account_ids = set()
    if payload.entry_type == "charge":
        if not payload.receivable_account_id or not payload.revenue_account_id:
            raise HTTPException(422, "A charge requires receivable and revenue accounts")
        account_ids.update((payload.receivable_account_id, payload.revenue_account_id))
        lines = None
    elif payload.entry_type == "deposit":
        if not payload.cash_account_id or not payload.guest_deposit_liability_account_id:
            raise HTTPException(422, "A deposit requires cash and guest-deposit liability accounts")
        account_ids.update((payload.cash_account_id, payload.guest_deposit_liability_account_id))
        lines = None
    elif payload.entry_type == "apply_deposit":
        if not payload.receivable_account_id or not payload.guest_deposit_liability_account_id:
            raise HTTPException(422, "Deposit application requires receivable and guest-deposit liability accounts")
        if amount > deposit_balance:
            raise HTTPException(422, "Deposit application exceeds the unapplied guest deposit balance")
        if amount > balance_due:
            raise HTTPException(422, "Deposit application exceeds the outstanding folio balance")
        account_ids.update((payload.receivable_account_id, payload.guest_deposit_liability_account_id))
        lines = None
    elif payload.entry_type == "refund_deposit":
        if not payload.cash_account_id or not payload.guest_deposit_liability_account_id:
            raise HTTPException(422, "Deposit refund requires cash and guest-deposit liability accounts")
        if amount > deposit_balance:
            raise HTTPException(422, "Deposit refund exceeds the unapplied guest deposit balance")
        account_ids.update((payload.cash_account_id, payload.guest_deposit_liability_account_id))
        lines = None
    else:
        if not payload.payment_account_id:
            raise HTTPException(422, "Guest payment requires a cash or bank account")
        if amount > balance_due:
            raise HTTPException(422, "Guest payment exceeds the outstanding folio balance")
        account_ids.update((payload.payment_account_id, payload.receivable_account_id))
        if not payload.receivable_account_id:
            raise HTTPException(422, "Guest payment requires the folio receivable control account")
        lines = None

    accounts = _accounting_get_accounts(db, membership.organization_id, account_ids)
    expected = {
        "charge": {payload.receivable_account_id: "asset", payload.revenue_account_id: "revenue"},
        "deposit": {payload.cash_account_id: "asset", payload.guest_deposit_liability_account_id: "liability"},
        "apply_deposit": {payload.receivable_account_id: "asset", payload.guest_deposit_liability_account_id: "liability"},
        "refund_deposit": {payload.cash_account_id: "asset", payload.guest_deposit_liability_account_id: "liability"},
        "payment": {payload.payment_account_id: "asset", payload.receivable_account_id: "asset"},
    }[payload.entry_type]
    for account_id, account_type in expected.items():
        if accounts[account_id].account_type != account_type:
            raise HTTPException(422, f"Account {account_id} must be an active {account_type} account")
    if len(account_ids) != 2:
        raise HTTPException(422, "Folio journal accounts must be distinct")

    if payload.entry_type == "charge":
        lines = [
            {"account_id": payload.receivable_account_id, "description": "Hotel folio receivable: " + payload.description.strip(), "debit": amount, "credit": Decimal("0")},
            {"account_id": payload.revenue_account_id, "description": "Hotel folio charge: " + payload.description.strip(), "debit": Decimal("0"), "credit": amount},
        ]
        balance_due += amount
    elif payload.entry_type == "deposit":
        lines = [
            {"account_id": payload.cash_account_id, "description": "Guest deposit received: " + payload.description.strip(), "debit": amount, "credit": Decimal("0")},
            {"account_id": payload.guest_deposit_liability_account_id, "description": "Guest deposit liability: " + payload.description.strip(), "debit": Decimal("0"), "credit": amount},
        ]
        deposit_balance += amount
    elif payload.entry_type == "apply_deposit":
        lines = [
            {"account_id": payload.guest_deposit_liability_account_id, "description": "Apply guest deposit: " + payload.description.strip(), "debit": amount, "credit": Decimal("0")},
            {"account_id": payload.receivable_account_id, "description": "Settle hotel folio receivable: " + payload.description.strip(), "debit": Decimal("0"), "credit": amount},
        ]
        deposit_balance -= amount
        balance_due -= amount
    elif payload.entry_type == "refund_deposit":
        lines = [
            {"account_id": payload.guest_deposit_liability_account_id, "description": "Refund guest deposit: " + payload.description.strip(), "debit": amount, "credit": Decimal("0")},
            {"account_id": payload.cash_account_id, "description": "Guest deposit refund paid: " + payload.description.strip(), "debit": Decimal("0"), "credit": amount},
        ]
        deposit_balance -= amount
    else:
        lines = [
            {"account_id": payload.payment_account_id, "description": "Guest payment (" + payload.payment_method + "): " + payload.description.strip(), "debit": amount, "credit": Decimal("0")},
            {"account_id": payload.receivable_account_id, "description": "Settle hotel folio receivable: " + payload.description.strip(), "debit": Decimal("0"), "credit": amount},
        ]
        balance_due -= amount

    journal = _accounting_make_journal(
        db, membership, user, payload.effective_date,
        f"HF-{folio.id}-{payload.idempotency_key[:80]}",
        f"Hotel folio {folio.id}: {payload.entry_type}",
        lines, folio.branch_id,
    )
    db.flush()
    event = {
        "entry_type": payload.entry_type,
        "amount": str(amount),
        "description": payload.description.strip(),
        "effective_date": payload.effective_date.isoformat(),
        "idempotency_key": payload.idempotency_key,
        "journal_id": journal.id,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        **({"payment_method": payload.payment_method, "provider_reference": payload.provider_reference.strip()}
           if payload.entry_type == "payment" else {}),
    }
    entries.append(event)
    data.update(entries=entries, balance_due=str(balance_due), deposit_balance=str(deposit_balance))
    if payload.entry_type in {"apply_deposit", "payment"}:
        data["status"] = "settled" if balance_due == 0 else "part_paid"
    folio.data = data
    folio.updated_at = datetime.now(timezone.utc)
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action=f"hotel.folio.{payload.entry_type}", resource_type="hotel.folio",
        resource_id=str(folio.id),
        detail=f"amount={amount};journal_id={journal.id};idempotency_key={payload.idempotency_key}",
    ))
    return {"status": "posted", **event, "balance_due": str(balance_due), "deposit_balance": str(deposit_balance)}


@router.get("/folios/{folio_id}/statement")
def get_hotel_folio_statement(folio_id: int, membership=Depends(active_membership),
                              db: Session = Depends(get_db)):
    require_permission(membership, "read")
    folio = _folio_record(db, membership, folio_id)
    data = folio.data or {}
    return {
        "folio_id": folio.id,
        "branch_id": folio.branch_id,
        "guest_id": data.get("guest_id"),
        "reservation_id": data.get("reservation_id"),
        "room_id": data.get("room_id"),
        "entries": data.get("entries", []),
        "balance_due": str(_money(data.get("balance_due", "0"))),
        "deposit_balance": str(_money(data.get("deposit_balance", "0"))),
    }


def _reconcile_hotel_folio(db, membership, folio):
    """Recompute folio balances and verify every immutable source-to-posted-journal link."""
    data = folio.data or {}
    entries = data.get("entries") or []
    issues = []
    seen_keys = set()
    seen_journals = set()
    expected_due = Decimal("0.00")
    expected_deposit = Decimal("0.00")
    expected_posted_total = Decimal("0.00")
    for index, entry in enumerate(entries):
        key = str(entry.get("idempotency_key") or "")
        journal_id = entry.get("journal_id")
        try:
            amount = _money(entry.get("amount"))
        except Exception:
            issues.append({"entry": index, "reason": "invalid_amount"})
            continue
        if amount <= 0:
            issues.append({"entry": index, "reason": "non_positive_amount"})
        if entry.get("entry_type") not in {"charge", "deposit", "apply_deposit", "refund_deposit", "payment"}:
            issues.append({"entry": index, "reason": "unsupported_entry_type"})
        if not key or key in seen_keys:
            issues.append({"entry": index, "reason": "missing_or_duplicate_idempotency_key"})
        seen_keys.add(key)
        if not journal_id or journal_id in seen_journals:
            issues.append({"entry": index, "reason": "missing_or_duplicate_journal_link"})
            continue
        seen_journals.add(journal_id)
        journal = db.query(AccountingJournal).filter_by(
            id=journal_id, organization_id=membership.organization_id,
        ).first()
        expected_date = entry.get("effective_date")
        if (not journal or journal.status != "posted"
                or journal.branch_id != folio.branch_id
                or journal.reference != f"HF-{folio.id}-{key[:80]}"
                or (expected_date and journal.entry_date.date().isoformat() != expected_date)):
            issues.append({"entry": index, "reason": "source_journal_link_invalid"})
        else:
            lines = db.query(AccountingJournalLine).filter_by(
                journal_id=journal.id, organization_id=membership.organization_id,
            ).all()
            debit = sum((Decimal(line.debit) for line in lines), Decimal("0.00"))
            credit = sum((Decimal(line.credit) for line in lines), Decimal("0.00"))
            line_branches_match = all(line.branch_id == folio.branch_id for line in lines)
            distinct_accounts = len({line.account_id for line in lines}) == len(lines)
            valid_sides = all(
                (Decimal(line.debit) > 0) != (Decimal(line.credit) > 0)
                for line in lines
            )
            if (len(lines) != 2 or debit != amount or credit != amount
                    or not line_branches_match or not distinct_accounts or not valid_sides):
                issues.append({"entry": index, "reason": "journal_amount_or_balance_mismatch"})
        kind = entry.get("entry_type")
        if kind == "charge":
            expected_due += amount
        elif kind in {"apply_deposit", "payment"}:
            expected_due -= amount
        if kind == "deposit":
            expected_deposit += amount
        elif kind in {"apply_deposit", "refund_deposit"}:
            expected_deposit -= amount
        expected_posted_total += amount
    stored_due = _money(data.get("balance_due", "0"))
    stored_deposit = _money(data.get("deposit_balance", "0"))
    if stored_due != expected_due:
        issues.append({"reason": "folio_receivable_balance_mismatch"})
    if stored_deposit != expected_deposit:
        issues.append({"reason": "guest_deposit_balance_mismatch"})
    return {
        "folio_id": folio.id,
        "status": "reconciled" if not issues else "exception",
        "entry_count": len(entries),
        "verified_journal_count": len(seen_journals) - sum(
            1 for issue in issues if issue.get("reason") in {
                "source_journal_link_invalid", "journal_amount_or_balance_mismatch",
            }
        ),
        "expected_posted_total": str(expected_posted_total),
        "stored_balance_due": str(stored_due),
        "recomputed_balance_due": str(expected_due),
        "stored_deposit_balance": str(stored_deposit),
        "recomputed_deposit_balance": str(expected_deposit),
        "issues": issues,
    }


@router.get("/folios/{folio_id}/reconciliation")
def reconcile_hotel_folio(folio_id: int, membership=Depends(active_membership),
                           db: Session=Depends(get_db)):
    require_permission(membership, "read")
    folio = _folio_record(db, membership, folio_id)
    return _reconcile_hotel_folio(db, membership, folio)


@router.post("/folios/{folio_id}/entries", status_code=201)
def post_hotel_folio_entry(folio_id: int, payload: FolioEntryIn,
                           membership=Depends(active_membership), user: User = Depends(current_user),
                           db: Session = Depends(get_db)):
    require_permission(membership, "create")
    folio = _folio_record(db, membership, folio_id)
    try:
        result = _post_folio_entry(db, membership, user, folio, payload)
        db.commit()
        return {"folio_id": folio.id, **result}
    except Exception:
        db.rollback()
        raise
