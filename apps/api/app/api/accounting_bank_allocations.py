from decimal import Decimal
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import (
    AccountingBankMatchAllocation, AccountingBankStatement,
    AccountingBankStatementLine, AccountingJournal, AccountingJournalLine,
    AuditEvent, User,
)
from app.core.schemas import AccountingBankAllocationIn
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, branch_scope_ids, can_access_branch
from app.services.accounting_bank_allocations import validate_bank_allocation

router = APIRouter(prefix="/api/v1/accounting", tags=["accounting-bank-allocations"])


@router.post("/bank-statements/{statement_id}/allocations", status_code=201)
def allocate_bank_statement_line(
    statement_id: int,
    payload: AccountingBankAllocationIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Append an immutable partial/split allocation with replay and capacity protection."""
    require_permission(membership, "manage")
    organization_id = membership.organization_id

    replay = db.query(AccountingBankMatchAllocation).filter_by(
        organization_id=organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if replay:
        same_request = (
            replay.statement_id == statement_id
            and replay.statement_line_id == payload.statement_line_id
            and replay.journal_line_id == payload.journal_line_id
            and Decimal(replay.amount) == payload.amount
        )
        if same_request:
            return {
                "id": replay.id, "status": "already_applied",
                "statement_line_id": replay.statement_line_id,
                "journal_line_id": replay.journal_line_id,
                "allocated_amount": str(replay.amount),
            }
        raise HTTPException(409, "Bank allocation idempotency key was already used")

    statement = db.query(AccountingBankStatement).filter_by(
        id=statement_id, organization_id=organization_id, status="draft"
    ).with_for_update().first()
    if not statement:
        raise HTTPException(404, "Draft bank statement not found")
    allowed = branch_scope_ids(membership)
    if statement.branch_id is None and allowed is not None:
        raise HTTPException(404, "Draft bank statement not found")
    if statement.branch_id is not None and not can_access_branch(membership, statement.branch_id):
        raise HTTPException(404, "Draft bank statement not found")

    line = db.query(AccountingBankStatementLine).filter_by(
        id=payload.statement_line_id, statement_id=statement.id,
        organization_id=organization_id,
    ).with_for_update().first()
    if not line:
        raise HTTPException(404, "Statement line not found")

    journal_line, journal = db.query(AccountingJournalLine, AccountingJournal).join(
        AccountingJournal, AccountingJournal.id == AccountingJournalLine.journal_id
    ).filter(
        AccountingJournalLine.id == payload.journal_line_id,
        AccountingJournalLine.organization_id == organization_id,
        AccountingJournalLine.account_id == statement.bank_account_id,
        AccountingJournal.organization_id == organization_id,
        AccountingJournal.status == "posted",
        AccountingJournal.entry_date >= statement.start_date,
        AccountingJournal.entry_date <= statement.end_date,
    ).with_for_update().first() or (None, None)
    if not journal_line:
        raise HTTPException(404, "Matching posted bank ledger line not found in this statement period")
    if statement.branch_id is not None and journal_line.branch_id != statement.branch_id:
        raise HTTPException(422, "Journal line belongs to a different branch")
    if not can_access_branch(membership, journal_line.branch_id):
        raise HTTPException(404, "Matching journal line not found")

    statement_allocated = Decimal(str(db.query(
        func.coalesce(func.sum(AccountingBankMatchAllocation.amount), 0)
    ).filter_by(
        organization_id=organization_id, statement_line_id=line.id
    ).scalar() or 0))
    journal_allocated = Decimal(str(db.query(
        func.coalesce(func.sum(AccountingBankMatchAllocation.amount), 0)
    ).filter_by(
        organization_id=organization_id, journal_line_id=journal_line.id
    ).scalar() or 0))
    # Legacy exact matches are backfilled by migration 0148; fail closed if a
    # legacy pointer has no allocation evidence rather than double-allocate it.
    if line.matched_journal_line_id and statement_allocated == 0:
        raise HTTPException(409, "Legacy exact match has no allocation evidence")
    if journal_allocated == 0:
        legacy = db.query(AccountingBankStatementLine).filter_by(
            organization_id=organization_id, matched_journal_line_id=journal_line.id
        ).first()
        if legacy:
            raise HTTPException(409, "Legacy exact match has no allocation evidence")

    movement = Decimal(journal_line.debit) - Decimal(journal_line.credit)
    try:
        validate_bank_allocation(
            amount=payload.amount, statement_amount=line.amount,
            statement_allocated=statement_allocated,
            journal_movement=movement, journal_allocated=journal_allocated,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    allocation = AccountingBankMatchAllocation(
        organization_id=organization_id, statement_id=statement.id,
        statement_line_id=line.id, journal_line_id=journal_line.id,
        branch_id=journal_line.branch_id, amount=payload.amount,
        idempotency_key=payload.idempotency_key, allocated_by=user.id,
        allocated_at=datetime.now(timezone.utc),
    )
    db.add(allocation)
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=organization_id,
        action="accounting.bank_statement.allocation_created",
        resource_type="bank_statement_line", resource_id=str(line.id),
        detail=f"journal_line_id={journal_line.id};amount={payload.amount};key={payload.idempotency_key}",
    ))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Bank allocation was applied concurrently or its key was reused") from exc
    db.refresh(allocation)
    return {
        "id": allocation.id, "status": "allocated",
        "statement_line_id": line.id, "journal_line_id": journal_line.id,
        "allocated_amount": str(allocation.amount),
    }


@router.get("/bank-statements/{statement_id}/allocations")
def list_bank_statement_allocations(
    statement_id: int,
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    require_permission(membership, "read")
    statement = db.query(AccountingBankStatement).filter_by(
        id=statement_id, organization_id=membership.organization_id
    ).first()
    if not statement:
        raise HTTPException(404, "Bank statement not found")
    allowed = branch_scope_ids(membership)
    if (statement.branch_id is None and allowed is not None) or (
        statement.branch_id is not None and not can_access_branch(membership, statement.branch_id)
    ):
        raise HTTPException(404, "Bank statement not found")
    rows = db.query(AccountingBankMatchAllocation).filter_by(
        organization_id=membership.organization_id, statement_id=statement.id
    ).order_by(AccountingBankMatchAllocation.id).all()
    return [{
        "id": row.id, "statement_line_id": row.statement_line_id,
        "journal_line_id": row.journal_line_id, "branch_id": row.branch_id,
        "amount": str(row.amount), "allocated_at": row.allocated_at.isoformat(),
    } for row in rows]
