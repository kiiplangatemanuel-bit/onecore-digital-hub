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
    payment_method: str = Field(default="cash", pattern=r"^(cash|card|bank_transfer|mpesa)$")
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
        if payload.payment_method in {"card", "bank_transfer", "mpesa"} and not payload.provider_reference.strip():
            raise HTTPException(422, "Card, bank-transfer and M-Pesa payments require a provider reference")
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
        **({"receivable_account_id": payload.receivable_account_id}
           if payload.entry_type in {"charge", "apply_deposit", "payment"} else {}),
        **({"payment_account_id": payload.payment_account_id}
           if payload.entry_type == "payment" else {}),
        **({"guest_deposit_liability_account_id": payload.guest_deposit_liability_account_id}
           if payload.entry_type in {"deposit", "apply_deposit", "refund_deposit"} else {}),
        **({"cash_account_id": payload.cash_account_id}
           if payload.entry_type in {"deposit", "refund_deposit"} else {}),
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


@router.get("/folios/{folio_id}/reconciliation")
def reconcile_hotel_folio(folio_id: int, membership=Depends(active_membership),
                          db: Session = Depends(get_db)):
    """Compare folio balances and every recorded journal against the shared GL."""
    require_permission(membership, "read")
    folio = _folio_record(db, membership, folio_id)
    data = folio.data or {}
    entries = list(data.get("entries") or [])
    missing_mapping = []
    journal_errors = []
    receivable_net = Decimal("0.00")
    deposit_net = Decimal("0.00")
    checked_journals = 0
    for event in entries:
        journal_id = event.get("journal_id")
        if not journal_id:
            journal_errors.append({"entry_key": event.get("idempotency_key"), "reason": "missing_journal"})
            continue
        journal = db.query(AccountingJournal).filter_by(
            id=journal_id, organization_id=membership.organization_id,
            branch_id=folio.branch_id, status="posted",
        ).first()
        if not journal:
            journal_errors.append({"journal_id": journal_id, "reason": "missing_unposted_or_wrong_branch"})
            continue
        lines = db.query(AccountingJournalLine).filter_by(
            journal_id=journal.id, organization_id=membership.organization_id,
            branch_id=folio.branch_id,
        ).all()
        debit = sum((Decimal(str(line.debit or 0)) for line in lines), Decimal("0.00"))
        credit = sum((Decimal(str(line.credit or 0)) for line in lines), Decimal("0.00"))
        if debit != credit:
            journal_errors.append({"journal_id": journal.id, "reason": "unbalanced", "debit": str(debit), "credit": str(credit)})
        checked_journals += 1
        entry_type = event.get("entry_type")
        receivable_id = event.get("receivable_account_id")
        liability_id = event.get("guest_deposit_liability_account_id")
        if entry_type in {"charge", "payment", "apply_deposit"}:
            if not receivable_id:
                missing_mapping.append({"entry_key": event.get("idempotency_key"), "account": "receivable"})
            else:
                receivable_net += sum(
                    (Decimal(str(line.debit or 0)) - Decimal(str(line.credit or 0))
                     for line in lines if line.account_id == int(receivable_id)),
                    Decimal("0.00"),
                )
        if entry_type in {"deposit", "apply_deposit", "refund_deposit"}:
            if not liability_id:
                missing_mapping.append({"entry_key": event.get("idempotency_key"), "account": "guest_deposit_liability"})
            else:
                deposit_net += sum(
                    (Decimal(str(line.credit or 0)) - Decimal(str(line.debit or 0))
                     for line in lines if line.account_id == int(liability_id)),
                    Decimal("0.00"),
                )
    expected_due = _money(data.get("balance_due", "0"))
    expected_deposit = _money(data.get("deposit_balance", "0"))
    due_matches = not any(x["account"] == "receivable" for x in missing_mapping) and receivable_net == expected_due
    deposit_matches = not any(x["account"] == "guest_deposit_liability" for x in missing_mapping) and deposit_net == expected_deposit
    status = "reconciled" if not journal_errors and not missing_mapping and due_matches and deposit_matches else "exception"
    return {
        "folio_id": folio.id, "branch_id": folio.branch_id, "status": status,
        "folio_balance_due": str(expected_due), "gl_receivable_balance": str(receivable_net),
        "receivable_matches": due_matches, "folio_deposit_balance": str(expected_deposit),
        "gl_guest_deposit_liability": str(deposit_net), "deposit_matches": deposit_matches,
        "journal_count": checked_journals, "journal_errors": journal_errors,
        "missing_historical_account_mappings": missing_mapping,
    }
