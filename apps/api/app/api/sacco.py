"""SACCO member onboarding, protected KYC review and savings/share ledger."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.authorization import branch_scope_ids, can_access_branch
from app.core.database import get_db
from app.core.models import AuditEvent, Branch, Membership, Organization, User
from app.core.sacco_models import SaccoFinancialTransaction, SaccoLedgerEntry, SaccoMember
from app.core.sacco_schemas import (
    SaccoFinancialTransactionIn, SaccoKycReviewIn, SaccoMemberCreateIn,
    SaccoWithdrawalDecisionIn,
)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.services.sacco_membership import (
    KYCConfigurationError, decrypt_kyc_payload, encrypt_kyc_payload,
    identity_fingerprint, request_fingerprint, transaction_fingerprint,
)

router = APIRouter(prefix="/api/v1/sacco", tags=["sacco-membership-and-ledger"])
KYC_ACCESS_WINDOW = timedelta(minutes=30)
SACCO_ROLE_PERMISSIONS = {
    "org_admin": {"read", "create", "update", "review", "deposit", "withdraw", "share_contribute", "approve_withdrawal"},
    "sacco_manager": {"read", "create", "update", "review", "deposit", "withdraw", "share_contribute", "approve_withdrawal"},
    "sacco_officer": {"read", "create"},
    "sacco_kyc_approver": {"read", "review"},
    "sacco_treasurer": {"read", "create", "deposit", "withdraw", "share_contribute"},
    "sacco_auditor": {"read"},
}


def _require_sacco_permission(membership: Membership, action: str) -> None:
    role = (membership.role or "").strip().lower()
    if action not in SACCO_ROLE_PERMISSIONS.get(role, set()):
        raise HTTPException(403, "Insufficient SACCO permissions")


def _require_kyc_approver(membership: Membership) -> None:
    _require_sacco_permission(membership, "review")


def _validate_branch(db: Session, membership: Membership, branch_id: str | None) -> None:
    allowed = branch_scope_ids(membership)
    if branch_id is None:
        if allowed is not None:
            raise HTTPException(403, "Select an authorized branch for this membership")
        return
    branch = db.query(Branch).filter_by(id=branch_id, organization_id=membership.organization_id, is_active=True).first()
    if not branch or not can_access_branch(membership, branch_id):
        raise HTTPException(404, "Branch not found")


def _member_query(db: Session, membership: Membership):
    query = db.query(SaccoMember).filter(SaccoMember.organization_id == membership.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            query = query.filter(SaccoMember.id == -1)
        else:
            query = query.filter(SaccoMember.branch_id.in_(allowed))
    return query


def _member_for_membership(
    db: Session, membership: Membership, member_id: int, *, for_update: bool = False
) -> SaccoMember:
    query = _member_query(db, membership).filter(SaccoMember.id == member_id)
    if for_update:
        query = query.with_for_update()
    row = query.first()
    if not row:
        raise HTTPException(404, "SACCO member not found")
    return row


def _member_out(row: SaccoMember, *, replayed: bool = False) -> dict:
    return {
        "id": row.id, "organization_id": row.organization_id, "branch_id": row.branch_id,
        "member_number": row.member_number, "full_name": row.full_name, "email": row.email,
        "phone": row.phone, "status": row.status, "review_note": row.review_note,
        "reviewed_by": row.reviewed_by, "reviewed_at": row.reviewed_at,
        "created_by": row.created_by, "created_at": row.created_at, "replayed": replayed,
    }


def _audit(db: Session, user: User, membership: Membership, action: str, member_id: int, detail: str = "") -> None:
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action=action, resource_type="sacco_member", resource_id=str(member_id), detail=detail[:500],
    ))


def _audit_financial(
    db: Session, user: User, membership: Membership, action: str,
    transaction_id: int, detail: str = "",
) -> None:
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action=action, resource_type="sacco_financial_transaction",
        resource_id=str(transaction_id), detail=detail[:500],
    ))


def _financial_out(row: SaccoFinancialTransaction, *, replayed: bool = False) -> dict:
    return {
        "id": row.id, "organization_id": row.organization_id, "member_id": row.member_id,
        "branch_id": row.branch_id, "account_type": row.account_type,
        "transaction_type": row.transaction_type, "amount": format(row.amount, ".2f"),
        "currency": row.currency, "reference": row.reference, "status": row.status,
        "created_by": row.created_by, "decided_by": row.decided_by,
        "decided_at": row.decided_at, "decision_note": row.decision_note,
        "created_at": row.created_at, "replayed": replayed,
    }


def _ledger_balance(db: Session, organization_id: int, member_id: int, account_type: str) -> Decimal:
    total = db.query(func.coalesce(func.sum(SaccoLedgerEntry.signed_amount), 0)).filter(
        SaccoLedgerEntry.organization_id == organization_id,
        SaccoLedgerEntry.member_id == member_id,
        SaccoLedgerEntry.account_type == account_type,
    ).scalar()
    return Decimal(str(total or "0")).quantize(Decimal("0.01"))


@router.post("/members", status_code=201)
def create_member(
    payload: SaccoMemberCreateIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_sacco_permission(membership, "create")
    _validate_branch(db, membership, payload.branch_id)
    safe_payload = payload.model_dump(mode="json", exclude={"idempotency_key"})
    try:
        identity_hash = identity_fingerprint(payload.national_id)
        request_hash = request_fingerprint(safe_payload)
        ciphertext = encrypt_kyc_payload({
            "national_id": payload.national_id,
            "date_of_birth": payload.date_of_birth.isoformat(),
            "postal_address": payload.postal_address,
        })
    except KYCConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc

    existing_key = db.query(SaccoMember).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if existing_key:
        if existing_key.request_fingerprint != request_hash:
            raise HTTPException(409, "Idempotency key was already used for a different member request")
        return _member_out(existing_key, replayed=True)

    duplicate_number = db.query(SaccoMember).filter_by(
        organization_id=membership.organization_id, member_number=payload.member_number
    ).first()
    if duplicate_number:
        raise HTTPException(409, "Member number already exists in this organization")
    duplicate_identity = db.query(SaccoMember).filter_by(
        organization_id=membership.organization_id, identity_fingerprint=identity_hash
    ).first()
    if duplicate_identity:
        raise HTTPException(409, "A member with this identity number already exists in this organization")

    row = SaccoMember(
        organization_id=membership.organization_id, branch_id=payload.branch_id,
        member_number=payload.member_number, full_name=payload.full_name,
        email=str(payload.email).lower() if payload.email else None, phone=payload.phone,
        identity_fingerprint=identity_hash, identity_ciphertext=ciphertext,
        status="pending_kyc", created_by=user.id, idempotency_key=payload.idempotency_key,
        request_fingerprint=request_hash,
    )
    db.add(row)
    try:
        db.flush()
        _audit(db, user, membership, "sacco.member.created", row.id,
               f"member_number={row.member_number};branch_id={row.branch_id or ''};status=pending_kyc")
        db.commit()
        db.refresh(row)
        return _member_out(row)
    except IntegrityError:
        db.rollback()
        replay = db.query(SaccoMember).filter_by(
            organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
        ).first()
        if replay and replay.request_fingerprint == request_hash:
            return _member_out(replay, replayed=True)
        raise HTTPException(409, "Member number, identity or idempotency key conflicts with an existing member")


@router.get("/members")
def list_members(
    status: str | None = Query(default=None, pattern=r"^(pending_kyc|active|rejected|suspended|exited)$"),
    branch_id: str | None = Query(default=None, min_length=1, max_length=36),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_sacco_permission(membership, "read")
    query = _member_query(db, membership)
    if branch_id:
        _validate_branch(db, membership, branch_id)
        query = query.filter(SaccoMember.branch_id == branch_id)
    if status:
        query = query.filter(SaccoMember.status == status)
    total = query.count()
    rows = query.order_by(SaccoMember.created_at.desc(), SaccoMember.id.desc()).offset(offset).limit(limit).all()
    return {"items": [_member_out(row) for row in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/members/{member_id}")
def get_member(
    member_id: int,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_sacco_permission(membership, "read")
    return _member_out(_member_for_membership(db, membership, member_id))


@router.get("/members/{member_id}/kyc-details")
def get_member_kyc_details(
    member_id: int,
    reason: str = Query(min_length=10, max_length=300),
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_kyc_approver(membership)
    row = _member_for_membership(db, membership, member_id)
    try:
        details = decrypt_kyc_payload(row.identity_ciphertext)
    except KYCConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    _audit(db, user, membership, "sacco.member.kyc_details_accessed", row.id, f"reason={reason.strip()}")
    db.commit()
    return {"member_id": row.id, **details}


@router.post("/members/{member_id}/kyc-review")
def review_member_kyc(
    member_id: int,
    payload: SaccoKycReviewIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_kyc_approver(membership)
    row = _member_for_membership(db, membership, member_id, for_update=True)
    if row.status != "pending_kyc":
        raise HTTPException(409, "Only members awaiting KYC review can be decided")
    if row.created_by == user.id:
        raise HTTPException(403, "The member creator cannot approve or reject their own KYC submission")
    cutoff = datetime.now(timezone.utc) - KYC_ACCESS_WINDOW
    accessed = db.query(AuditEvent).filter(
        AuditEvent.organization_id == membership.organization_id,
        AuditEvent.actor_user_id == user.id,
        AuditEvent.action == "sacco.member.kyc_details_accessed",
        AuditEvent.resource_type == "sacco_member",
        AuditEvent.resource_id == str(row.id),
        AuditEvent.created_at >= cutoff,
    ).first()
    if not accessed:
        raise HTTPException(409, "Open and review the protected KYC details before recording a decision")
    row.status = "active" if payload.decision == "verify" else "rejected"
    row.review_note = payload.note
    row.reviewed_by = user.id
    row.reviewed_at = datetime.now(timezone.utc)
    _audit(db, user, membership, "sacco.member.kyc_reviewed", row.id,
           f"decision={payload.decision};status={row.status}")
    db.commit()
    db.refresh(row)
    return _member_out(row)


@router.post("/members/{member_id}/transactions", status_code=201)
def create_member_transaction(
    member_id: int,
    payload: SaccoFinancialTransactionIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    action = {
        "deposit": "deposit",
        "withdrawal": "withdraw",
        "share_contribution": "share_contribute",
    }[payload.transaction_type]
    _require_sacco_permission(membership, action)
    member = _member_for_membership(db, membership, member_id, for_update=True)
    fingerprint = transaction_fingerprint({
        "member_id": member.id,
        "account_type": payload.account_type,
        "transaction_type": payload.transaction_type,
        "amount": format(payload.amount, ".2f"),
        "reference": payload.reference,
    })
    existing = db.query(SaccoFinancialTransaction).filter_by(
        organization_id=membership.organization_id,
        idempotency_key=payload.idempotency_key,
    ).first()
    if existing:
        if existing.request_fingerprint != fingerprint:
            raise HTTPException(409, "Idempotency key was already used for a different financial transaction")
        return _financial_out(existing, replayed=True)
    if member.status != "active":
        raise HTTPException(409, "Financial transactions require an active, KYC-verified member")
    organization = db.get(Organization, membership.organization_id)
    if not organization:
        raise HTTPException(404, "Organization not found")

    status = "pending_approval" if payload.transaction_type == "withdrawal" else "posted"
    row = SaccoFinancialTransaction(
        organization_id=membership.organization_id, member_id=member.id,
        branch_id=member.branch_id, account_type=payload.account_type,
        transaction_type=payload.transaction_type, amount=payload.amount,
        currency=organization.currency, reference=payload.reference, status=status,
        idempotency_key=payload.idempotency_key, request_fingerprint=fingerprint,
        created_by=user.id,
    )
    db.add(row)
    try:
        db.flush()
        if status == "posted":
            db.add(SaccoLedgerEntry(
                organization_id=membership.organization_id, member_id=member.id,
                transaction_id=row.id, branch_id=member.branch_id,
                account_type=payload.account_type, signed_amount=payload.amount,
                currency=organization.currency, reference=payload.reference,
                created_by=user.id,
            ))
            _audit_financial(
                db, user, membership, "sacco.transaction.posted", row.id,
                f"type={payload.transaction_type};account={payload.account_type};amount={payload.amount:.2f};currency={organization.currency}",
            )
        else:
            _audit_financial(
                db, user, membership, "sacco.withdrawal.requested", row.id,
                f"amount={payload.amount:.2f};currency={organization.currency}",
            )
        db.commit()
        db.refresh(row)
        return _financial_out(row)
    except IntegrityError:
        db.rollback()
        replay = db.query(SaccoFinancialTransaction).filter_by(
            organization_id=membership.organization_id,
            idempotency_key=payload.idempotency_key,
        ).first()
        if replay and replay.request_fingerprint == fingerprint:
            return _financial_out(replay, replayed=True)
        raise HTTPException(409, "Financial idempotency key conflicts with an existing transaction")


@router.get("/members/{member_id}/transactions")
def list_member_transactions(
    member_id: int,
    account_type: str | None = Query(default=None, pattern=r"^(savings|shares)$"),
    status: str | None = Query(default=None, pattern=r"^(pending_approval|posted|rejected)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_sacco_permission(membership, "read")
    member = _member_for_membership(db, membership, member_id)
    query = db.query(SaccoFinancialTransaction).filter_by(
        organization_id=membership.organization_id, member_id=member.id,
    )
    if account_type:
        query = query.filter(SaccoFinancialTransaction.account_type == account_type)
    if status:
        query = query.filter(SaccoFinancialTransaction.status == status)
    total = query.count()
    rows = query.order_by(
        SaccoFinancialTransaction.created_at.desc(), SaccoFinancialTransaction.id.desc()
    ).offset(offset).limit(limit).all()
    return {"items": [_financial_out(row) for row in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/members/{member_id}/balances")
def member_balances(
    member_id: int,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_sacco_permission(membership, "read")
    member = _member_for_membership(db, membership, member_id)
    organization = db.get(Organization, membership.organization_id)
    if not organization:
        raise HTTPException(404, "Organization not found")
    return {
        "member_id": member.id, "member_number": member.member_number,
        "currency": organization.currency,
        "savings_balance": format(_ledger_balance(db, membership.organization_id, member.id, "savings"), ".2f"),
        "share_balance": format(_ledger_balance(db, membership.organization_id, member.id, "shares"), ".2f"),
    }


@router.get("/members/{member_id}/statement")
def get_member_statement(
    member_id: int,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Return a tenant/branch-scoped, immutable-ledger member statement."""
    _require_sacco_permission(membership, "read")
    member = _member_for_membership(db, membership, member_id)
    if from_date and to_date and from_date > to_date:
        raise HTTPException(422, "Statement start date must not be after its end date")

    start_at = datetime.combine(from_date, time.min, tzinfo=timezone.utc) if from_date else None
    end_exclusive = (
        datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
        if to_date else None
    )
    base = db.query(SaccoLedgerEntry).filter(
        SaccoLedgerEntry.organization_id == membership.organization_id,
        SaccoLedgerEntry.member_id == member.id,
    )
    opening = {"savings": Decimal("0.00"), "shares": Decimal("0.00")}
    if start_at:
        opening_totals = base.with_entities(
            SaccoLedgerEntry.account_type,
            func.coalesce(func.sum(SaccoLedgerEntry.signed_amount), 0),
        ).filter(SaccoLedgerEntry.created_at < start_at).group_by(
            SaccoLedgerEntry.account_type
        ).all()
        for account_type, amount in opening_totals:
            opening[account_type] = Decimal(str(amount or "0")).quantize(Decimal("0.01"))

    entries_query = base
    period_totals_query = base
    if start_at:
        entries_query = entries_query.filter(SaccoLedgerEntry.created_at >= start_at)
        period_totals_query = period_totals_query.filter(SaccoLedgerEntry.created_at >= start_at)
    if end_exclusive:
        entries_query = entries_query.filter(SaccoLedgerEntry.created_at < end_exclusive)
        period_totals_query = period_totals_query.filter(SaccoLedgerEntry.created_at < end_exclusive)
    period_totals = period_totals_query.with_entities(
        SaccoLedgerEntry.account_type,
        func.coalesce(func.sum(SaccoLedgerEntry.signed_amount), 0),
    ).group_by(SaccoLedgerEntry.account_type).all()
    closing = dict(opening)
    for account_type, amount in period_totals:
        closing[account_type] += Decimal(str(amount or "0")).quantize(Decimal("0.01"))

    entries = entries_query.order_by(
        SaccoLedgerEntry.created_at.asc(), SaccoLedgerEntry.id.asc()
    ).limit(5001).all()
    truncated = len(entries) > 5000
    entries = entries[:5000]
    transaction_ids = [entry.transaction_id for entry in entries]
    transactions = {
        row.id: row for row in db.query(SaccoFinancialTransaction).filter(
            SaccoFinancialTransaction.organization_id == membership.organization_id,
            SaccoFinancialTransaction.id.in_(transaction_ids or [-1]),
        ).all()
    }
    activity = []
    for entry in entries:
        transaction = transactions.get(entry.transaction_id)
        activity.append({
            "ledger_entry_id": entry.id,
            "transaction_id": entry.transaction_id,
            "date": entry.created_at.isoformat(),
            "account_type": entry.account_type,
            "transaction_type": transaction.transaction_type if transaction else "adjustment",
            "description": transaction.reference if transaction and transaction.reference else entry.reference,
            "reference": entry.reference,
            "debit": format(max(-entry.signed_amount, Decimal("0.00")), ".2f"),
            "credit": format(max(entry.signed_amount, Decimal("0.00")), ".2f"),
            "signed_amount": format(entry.signed_amount, ".2f"),
            "currency": entry.currency,
        })
    organization = db.get(Organization, membership.organization_id)
    if not organization:
        raise HTTPException(404, "Organization not found")
    return {
        "member": {
            "id": member.id, "member_number": member.member_number,
            "full_name": member.full_name, "branch_id": member.branch_id,
        },
        "currency": organization.currency,
        "period": {
            "from": from_date.isoformat() if from_date else None,
            "to": to_date.isoformat() if to_date else None,
        },
        "opening_balances": {key: format(value, ".2f") for key, value in opening.items()},
        "closing_balances": {key: format(value, ".2f") for key, value in closing.items()},
        "entries": activity,
        "entry_count": len(activity),
        "truncated": truncated,
        "source": "append_only_member_ledger",
    }


@router.post("/transactions/{transaction_id}/decision")
def decide_member_withdrawal(
    transaction_id: int,
    payload: SaccoWithdrawalDecisionIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_sacco_permission(membership, "approve_withdrawal")
    row = db.query(SaccoFinancialTransaction).filter_by(
        id=transaction_id, organization_id=membership.organization_id,
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "SACCO financial transaction not found")
    member = _member_for_membership(db, membership, row.member_id, for_update=True)
    if row.transaction_type != "withdrawal" or row.account_type != "savings":
        raise HTTPException(409, "Only savings withdrawal requests require this decision")
    if row.status != "pending_approval":
        raise HTTPException(409, "Only pending withdrawal requests can be decided")
    if row.created_by == user.id:
        raise HTTPException(403, "The withdrawal requester cannot approve or reject their own request")

    if payload.decision == "approve":
        balance = _ledger_balance(db, membership.organization_id, member.id, "savings")
        if row.amount > balance:
            raise HTTPException(409, "Insufficient available savings balance for this withdrawal")
        db.add(SaccoLedgerEntry(
            organization_id=membership.organization_id, member_id=member.id,
            transaction_id=row.id, branch_id=member.branch_id,
            account_type="savings", signed_amount=-row.amount,
            currency=row.currency, reference=row.reference, created_by=user.id,
        ))
        row.status = "posted"
        action = "sacco.withdrawal.approved"
    else:
        row.status = "rejected"
        action = "sacco.withdrawal.rejected"
    row.decided_by = user.id
    row.decided_at = datetime.now(timezone.utc)
    row.decision_note = payload.note
    _audit_financial(
        db, user, membership, action, row.id,
        f"decision={payload.decision};amount={row.amount:.2f};currency={row.currency}",
    )
    db.commit()
    db.refresh(row)
    return _financial_out(row)
