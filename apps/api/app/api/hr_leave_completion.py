"""Configurable, tenant-scoped leave entitlement policy and immutable balance ledger."""
from calendar import monthrange
import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.authorization import branch_scope_ids, can_access_branch
from app.core.hr_payroll_models import HREmployee, HRLeaveRequest, PayrollRun, PayrollPayslip, PayrollAdjustment, PayrollPaymentBatchItem, PayrollBankStatementLine, PayrollAccountingMapping
from app.core.hr_leave_models import HRLeavePolicy, HRLeaveLedgerEntry
from app.core.models import AuditEvent, User, Organization, AccountingJournal, AccountingJournalLine
from app.core.hr_workforce_models import HRWorkforceRecord
from app.core.security import current_user
from app.core.tenancy import active_membership

router = APIRouter(prefix="/api/v1/hr/leave", tags=["HR Leave Entitlements"])
CENT = Decimal("0.01")
LEAVE_TYPES = {"annual", "sick", "maternity", "paternity", "compassionate", "unpaid", "other"}


def _role(membership, roles):
    if (membership.role or "").lower() not in roles:
        raise HTTPException(403, "Your role is not authorized for this leave operation")


def _scope(query, model, membership):
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return query.filter(model.branch_id == "__no_access__")
        query = query.filter(model.branch_id.in_(allowed))
    return query


def _scope_policies(query, membership):
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return query.filter(HRLeavePolicy.branch_id == "__no_access__")
        query = query.filter(or_(HRLeavePolicy.branch_id.is_(None), HRLeavePolicy.branch_id.in_(allowed)))
    return query


class LeavePolicyIn(BaseModel):
    branch_id: str | None = None
    leave_type: str = Field(pattern="^(annual|sick|maternity|paternity|compassionate|unpaid|other)$")
    annual_entitlement_days: Decimal = Field(gt=0, le=366, max_digits=8, decimal_places=2)
    carry_forward_limit_days: Decimal = Field(default=Decimal("0"), ge=0, le=366, max_digits=8, decimal_places=2)
    maximum_balance_days: Decimal | None = Field(default=None, gt=0, le=1000, max_digits=8, decimal_places=2)
    allow_negative_balance: bool = False
    effective_from: date
    effective_to: date | None = None
    proration_basis: str = Field(default="calendar_days", pattern="^(calendar_days|full_months)$")

    @model_validator(mode="after")
    def valid_dates(self):
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("Policy end date must not precede its effective date")
        return self


class LeaveAccrualIn(BaseModel):
    period_start: date
    period_end: date
    idempotency_key: str = Field(min_length=8, max_length=120)

    @model_validator(mode="after")
    def valid_period(self):
        if self.period_end < self.period_start or (self.period_end - self.period_start).days > 366:
            raise ValueError("Leave accrual period must be ordered and no longer than one year")
        return self


def _full_months_between(start: date, end: date) -> int:
    """Count only complete calendar months wholly contained in the eligible period."""
    cursor = date(start.year + (start.month // 12), (start.month % 12) + 1, 1) if start.day != 1 else date(start.year, start.month, 1)
    months = 0
    while cursor <= end:
        last_day = monthrange(cursor.year, cursor.month)[1]
        if date(cursor.year, cursor.month, last_day) <= end:
            months += 1
        cursor = date(cursor.year + (cursor.month // 12), (cursor.month % 12) + 1, 1)
    return months


def _prorated_entitlement(annual_days: Decimal, start: date, end: date) -> Decimal:
    """Accrue an annual entitlement over exact calendar days, respecting leap years."""
    total = Decimal("0")
    cursor = start
    while cursor <= end:
        segment_end = min(end, date(cursor.year, 12, 31))
        leap_year = cursor.year % 4 == 0 and (cursor.year % 100 != 0 or cursor.year % 400 == 0)
        denominator = Decimal("366" if leap_year else "365")
        total += annual_days * Decimal((segment_end - cursor).days + 1) / denominator
        cursor = segment_end + timedelta(days=1)
    return total.quantize(CENT, rounding=ROUND_HALF_UP)


def _balance(db, organization_id, employee_id, leave_type, as_of=None):
    query = db.query(func.coalesce(func.sum(HRLeaveLedgerEntry.days_delta), 0)).filter_by(
        organization_id=organization_id, employee_id=employee_id, leave_type=leave_type
    )
    if as_of is not None:
        query = query.filter(HRLeaveLedgerEntry.effective_date <= as_of)
    return Decimal(str(query.scalar() or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def _audit(db, user, org_id, action, resource_id, detail):
    db.add(AuditEvent(actor_user_id=user.id, organization_id=org_id, action=action,
                      resource_type="hr_leave_ledger", resource_id=str(resource_id), detail=detail[:500]))


@router.post("/policies")
def create_leave_policy(payload: LeavePolicyIn, membership=Depends(active_membership),
                        user: User=Depends(current_user), db: Session=Depends(get_db)):
    _role(membership, {"org_admin", "hr_admin", "hr_manager"})
    if not can_access_branch(membership, payload.branch_id):
        raise HTTPException(404, "Branch not found")
    if payload.branch_id is None and branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Only an organization-wide administrator may create a shared leave policy")
    if payload.branch_id and not db.query(HREmployee).filter_by(
        organization_id=membership.organization_id, branch_id=payload.branch_id
    ).first():
        # A branch policy may be configured before the first employee is hired;
        # branch existence is verified by can_access_branch and FK at persistence.
        pass
    row = HRLeavePolicy(
        organization_id=membership.organization_id, branch_id=payload.branch_id,
        leave_type=payload.leave_type, annual_entitlement_days=payload.annual_entitlement_days,
        carry_forward_limit_days=payload.carry_forward_limit_days,
        maximum_balance_days=payload.maximum_balance_days,
        allow_negative_balance=payload.allow_negative_balance, effective_from=payload.effective_from,
        effective_to=payload.effective_to, proration_basis=payload.proration_basis,
        status="draft", created_by=user.id,
    )
    db.add(row)
    db.commit()
    return {"id": row.id, "status": row.status, "leave_type": row.leave_type}


@router.post("/policies/{policy_id}/submit")
def submit_leave_policy(policy_id: int, membership=Depends(active_membership),
                        user: User=Depends(current_user), db: Session=Depends(get_db)):
    _role(membership, {"org_admin", "hr_admin", "hr_manager"})
    row = db.query(HRLeavePolicy).filter_by(id=policy_id, organization_id=membership.organization_id).with_for_update().first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Leave policy not found")
    if row.branch_id is None and branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Only an organization-wide administrator may submit a shared leave policy")
    if row.status != "draft":
        raise HTTPException(409, "Only draft leave policies can be submitted")
    row.status, row.submitted_by = "submitted", user.id
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
                      action="hr.leave_policy.submitted", resource_type="hr_leave_policy",
                      resource_id=str(row.id), detail=row.leave_type))
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/policies/{policy_id}/approve")
def approve_leave_policy(policy_id: int, membership=Depends(active_membership),
                         user: User=Depends(current_user), db: Session=Depends(get_db)):
    _role(membership, {"org_admin", "hr_admin"})
    # Keep the global lock order organization -> policy -> employee. Payroll
    # run creation already locks the organization before employee snapshots.
    db.query(Organization.id).filter_by(id=membership.organization_id).with_for_update().first()
    row = db.query(HRLeavePolicy).filter_by(id=policy_id, organization_id=membership.organization_id).with_for_update().first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Leave policy not found")
    if row.branch_id is None and branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Only an organization-wide administrator may approve a shared leave policy")
    if row.status != "submitted":
        raise HTTPException(409, "Only submitted leave policies can be approved")
    if row.submitted_by == user.id or row.created_by == user.id:
        raise HTTPException(409, "A different authorized user must approve this leave policy")
    overlap = db.query(HRLeavePolicy).filter(
        HRLeavePolicy.organization_id == membership.organization_id,
        HRLeavePolicy.leave_type == row.leave_type,
        HRLeavePolicy.status == "approved",
        HRLeavePolicy.id != row.id,
        HRLeavePolicy.branch_id == row.branch_id,
        HRLeavePolicy.effective_from <= (row.effective_to or date.max),
        (HRLeavePolicy.effective_to.is_(None) | (HRLeavePolicy.effective_to >= row.effective_from)),
    ).first()
    if overlap:
        raise HTTPException(409, "An approved policy already overlaps this effective period")
    row.status, row.approved_by, row.approved_at = "approved", user.id, datetime.now(timezone.utc)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
                      action="hr.leave_policy.approved", resource_type="hr_leave_policy",
                      resource_id=str(row.id), detail=row.leave_type))
    db.commit()
    return {"id": row.id, "status": row.status, "approved_by": row.approved_by}


@router.get("/policies")
def list_leave_policies(membership=Depends(active_membership), db: Session=Depends(get_db)):
    _role(membership, {"org_admin", "branch_admin", "manager", "hr_admin", "hr_manager", "payroll_manager", "payroll_approver"})
    rows = _scope_policies(db.query(HRLeavePolicy).filter_by(organization_id=membership.organization_id), membership).order_by(
        HRLeavePolicy.effective_from.desc(), HRLeavePolicy.id.desc()).limit(500).all()
    return [{"id": x.id, "branch_id": x.branch_id, "leave_type": x.leave_type,
             "annual_entitlement_days": str(x.annual_entitlement_days),
             "carry_forward_limit_days": str(x.carry_forward_limit_days),
             "maximum_balance_days": str(x.maximum_balance_days) if x.maximum_balance_days is not None else None,
             "allow_negative_balance": x.allow_negative_balance,
             "effective_from": x.effective_from.isoformat(), "effective_to": x.effective_to.isoformat() if x.effective_to else None,
             "proration_basis": x.proration_basis, "status": x.status} for x in rows]


@router.post("/accruals")
def post_leave_accruals(payload: LeaveAccrualIn, membership=Depends(active_membership),
                        user: User=Depends(current_user), db: Session=Depends(get_db)):
    _role(membership, {"org_admin", "hr_admin", "hr_manager"})
    policies = _scope_policies(db.query(HRLeavePolicy).filter(
        HRLeavePolicy.organization_id == membership.organization_id,
        HRLeavePolicy.status == "approved",
        HRLeavePolicy.effective_from <= payload.period_end,
        (HRLeavePolicy.effective_to.is_(None) | (HRLeavePolicy.effective_to >= payload.period_start)),
    ), membership).order_by(
        HRLeavePolicy.branch_id, HRLeavePolicy.leave_type,
        HRLeavePolicy.effective_from, HRLeavePolicy.id,
    ).all()
    if not policies:
        raise HTTPException(409, "No approved leave policies cover the accrual period")
    created = []
    for policy in policies:
        employee_query = db.query(HREmployee).filter(
            HREmployee.organization_id == membership.organization_id,
            HREmployee.employment_status.in_({"active", "on_probation", "on_leave"}),
            HREmployee.hire_date <= datetime.combine(payload.period_end, datetime.max.time(), tzinfo=timezone.utc),
        )
        if policy.branch_id is not None:
            employee_query = employee_query.filter(HREmployee.branch_id == policy.branch_id)
        employees = _scope(employee_query, HREmployee, membership).order_by(
            HREmployee.employee_number, HREmployee.id
        ).with_for_update().limit(5001).all()
        if len(employees) > 5000:
            raise HTTPException(409, "Leave accrual exceeds the 5,000 employee safety limit; split the accrual by branch")
        for employee in employees:
            if policy.branch_id is None and db.query(HRLeavePolicy).filter(
                HRLeavePolicy.organization_id == membership.organization_id,
                HRLeavePolicy.branch_id == employee.branch_id,
                HRLeavePolicy.leave_type == policy.leave_type,
                HRLeavePolicy.status == "approved",
                HRLeavePolicy.effective_from <= payload.period_end,
                (HRLeavePolicy.effective_to.is_(None) | (HRLeavePolicy.effective_to >= payload.period_start)),
            ).first():
                continue
            start = max(payload.period_start, policy.effective_from, employee.hire_date.date())
            end = min(payload.period_end, policy.effective_to or payload.period_end)
            if end < start:
                continue
            if policy.proration_basis == "full_months":
                months = _full_months_between(start, end)
                accrual = (policy.annual_entitlement_days / Decimal("12") * Decimal(months)).quantize(CENT, rounding=ROUND_HALF_UP)
            else:
                accrual = _prorated_entitlement(Decimal(str(policy.annual_entitlement_days)), start, end)
            if accrual <= 0:
                continue
            material = f"{payload.idempotency_key}:{policy.id}:{employee.id}"
            key = "leave-accrual:" + hashlib.sha256(material.encode("utf-8")).hexdigest()
            existing = db.query(HRLeaveLedgerEntry).filter_by(
                organization_id=membership.organization_id, idempotency_key=key
            ).first()
            if existing:
                continue
            current = _balance(db, membership.organization_id, employee.id, policy.leave_type, payload.period_end)
            if policy.maximum_balance_days is not None:
                accrual = min(accrual, max(Decimal("0"), policy.maximum_balance_days - current))
            if accrual <= 0:
                continue
            row = HRLeaveLedgerEntry(
                organization_id=membership.organization_id, branch_id=employee.branch_id,
                employee_id=employee.id, policy_id=policy.id, leave_type=policy.leave_type,
                entry_type="accrual", days_delta=accrual, effective_date=payload.period_end,
                source_type="accrual_period", source_id=f"{policy.id}:{employee.id}:{payload.period_start}:{payload.period_end}",
                idempotency_key=key, created_by=user.id, reason="Approved policy accrual",
            )
            db.add(row)
            created.append(row)
    try:
        db.flush()
        _audit(db, user, membership.organization_id, "hr.leave_accrual.posted", payload.idempotency_key,
               f"Created {len(created)} employee leave accrual entries")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Concurrent leave accrual already posted; retry to read the committed result")
    return {"created_entries": len(created), "period_start": payload.period_start.isoformat(),
            "period_end": payload.period_end.isoformat(), "idempotency_key": payload.idempotency_key}





class LeaveRolloverIn(BaseModel):
    year_end: date
    idempotency_key: str = Field(min_length=8, max_length=120)

    @model_validator(mode="after")
    def require_year_end(self):
        if self.year_end.month != 12 or self.year_end.day != 31:
            raise ValueError("Leave rollover must be performed at a calendar year end")
        return self


class LeaveOffboardingSettlementIn(BaseModel):
    employee_id: int = Field(gt=0)
    leave_type: str = Field(pattern="^(annual|sick|maternity|paternity|compassionate|other)$")
    final_payroll_run_id: int = Field(gt=0)
    payroll_adjustment_id: int = Field(gt=0)
    reason: str = Field(min_length=8, max_length=500)


class LeaveReversalIn(BaseModel):
    reason: str = Field(min_length=8, max_length=500)


@router.post("/requests/{request_id}/consume")
def consume_approved_leave(request_id: int, membership=Depends(active_membership),
                           user: User=Depends(current_user), db: Session=Depends(get_db)):
    _role(membership, {"org_admin", "hr_admin", "hr_manager"})
    candidate = db.query(HRLeaveRequest).filter_by(
        id=request_id, organization_id=membership.organization_id
    ).first()
    if not candidate or not can_access_branch(membership, candidate.branch_id):
        raise HTTPException(404, "Leave request not found")
    employee = db.query(HREmployee).filter_by(
        id=candidate.employee_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not employee or employee.branch_id != candidate.branch_id:
        raise HTTPException(409, "Leave employee and request branch no longer match")
    request = db.query(HRLeaveRequest).filter_by(
        id=request_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not request or request.employee_id != employee.id or request.branch_id != employee.branch_id:
        raise HTTPException(409, "Leave request employee or branch changed during ledger posting")
    if request.status != "approved":
        raise HTTPException(409, "Only approved leave can be posted to the entitlement ledger")
    source_id = str(request.id)
    existing = db.query(HRLeaveLedgerEntry).filter_by(
        organization_id=membership.organization_id, source_type="leave_request", source_id=source_id
    ).first()
    if existing:
        return {"id": existing.id, "status": "already_posted", "balance_days": str(_balance(
            db, membership.organization_id, request.employee_id, request.leave_type))}
    policy = db.query(HRLeavePolicy).filter(
        HRLeavePolicy.organization_id == membership.organization_id,
        HRLeavePolicy.leave_type == request.leave_type,
        HRLeavePolicy.status == "approved",
        HRLeavePolicy.effective_from <= request.start_date.date(),
        (HRLeavePolicy.effective_to.is_(None) | (HRLeavePolicy.effective_to >= request.end_date.date())),
        or_(HRLeavePolicy.branch_id == employee.branch_id, HRLeavePolicy.branch_id.is_(None)),
    ).order_by(HRLeavePolicy.branch_id.is_(None).asc(), HRLeavePolicy.effective_from.desc()).with_for_update().first()
    if not policy:
        raise HTTPException(409, "No approved leave policy covers this request")
    balance = _balance(db, membership.organization_id, employee.id, request.leave_type)
    days = Decimal(str(request.days)).quantize(CENT, rounding=ROUND_HALF_UP)
    if not policy.allow_negative_balance and balance < days:
        raise HTTPException(409, "Insufficient accrued leave balance")
    row = HRLeaveLedgerEntry(
        organization_id=membership.organization_id, branch_id=employee.branch_id,
        employee_id=employee.id, policy_id=policy.id, leave_type=request.leave_type,
        entry_type="leave_debit", days_delta=-days, effective_date=request.start_date.date(),
        source_type="leave_request", source_id=source_id,
        idempotency_key=f"leave-request:{request.id}", created_by=user.id,
        reason="Approved leave consumption",
    )
    db.add(row)
    try:
        db.flush()
        _audit(db, user, membership.organization_id, "hr.leave_request.consumed", request.id,
               f"Consumed {days} {request.leave_type} leave days")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Leave consumption was posted concurrently; refresh the balance")
    return {"id": row.id, "status": "posted", "days_debited": str(days),
            "balance_days": str(_balance(db, membership.organization_id, employee.id, request.leave_type))}


@router.post("/ledger/{entry_id}/reverse")
def reverse_leave_ledger_entry(entry_id: int, payload: LeaveReversalIn,
                               membership=Depends(active_membership), user: User=Depends(current_user),
                               db: Session=Depends(get_db)):
    _role(membership, {"org_admin", "hr_admin"})
    source = db.query(HRLeaveLedgerEntry).filter_by(
        id=entry_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not source or not can_access_branch(membership, source.branch_id):
        raise HTTPException(404, "Leave ledger entry not found")
    if source.created_by == user.id:
        raise HTTPException(409, "A different authorized user must approve the ledger reversal")
    employee = db.query(HREmployee).filter_by(
        id=source.employee_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not employee or employee.branch_id != source.branch_id:
        raise HTTPException(409, "Leave ledger employee or branch no longer matches")
    if source.entry_type == "reversal":
        raise HTTPException(409, "A reversal entry cannot itself be reversed")
    prior = db.query(HRLeaveLedgerEntry).filter_by(
        organization_id=membership.organization_id, reverses_entry_id=source.id
    ).first()
    if prior:
        raise HTTPException(409, "This leave ledger entry has already been reversed")
    reversal = HRLeaveLedgerEntry(
        organization_id=source.organization_id, branch_id=source.branch_id,
        employee_id=source.employee_id, policy_id=source.policy_id, leave_type=source.leave_type,
        entry_type="reversal", days_delta=-Decimal(str(source.days_delta)),
        effective_date=max(date.today(), source.effective_date), source_type="reversal", source_id=str(source.id),
        idempotency_key=f"leave-reversal:{source.id}", reverses_entry_id=source.id,
        reason=payload.reason, created_by=user.id,
    )
    db.add(reversal)
    try:
        db.flush()
        _audit(db, user, membership.organization_id, "hr.leave_ledger.reversed", source.id, payload.reason)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Leave ledger entry was reversed concurrently")
    return {"id": reversal.id, "reverses_entry_id": source.id, "status": "reversed"}




@router.post("/rollovers")
def post_leave_carry_forward_rollover(payload: LeaveRolloverIn,
                                      membership=Depends(active_membership),
                                      user: User=Depends(current_user), db: Session=Depends(get_db)):
    _role(membership, {"org_admin", "hr_admin", "hr_manager"})
    db.query(Organization.id).filter_by(id=membership.organization_id).with_for_update().first()
    policies = _scope_policies(db.query(HRLeavePolicy).filter(
        HRLeavePolicy.organization_id == membership.organization_id,
        HRLeavePolicy.status == "approved",
        HRLeavePolicy.effective_from <= payload.year_end,
        or_(HRLeavePolicy.effective_to.is_(None), HRLeavePolicy.effective_to >= payload.year_end),
    ), membership).with_for_update().all()
    if not policies:
        raise HTTPException(409, "No approved leave policies cover the year-end rollover date")
    created, expired_days = 0, ZERO
    for policy in policies:
        if user.id in {policy.created_by, policy.approved_by}:
            raise HTTPException(409, "Leave rollover must be posted by an independent HR administrator")
        employees_query = db.query(HREmployee).filter(
            HREmployee.organization_id == membership.organization_id,
            HREmployee.employment_status.in_({"active", "on_probation", "on_leave", "resigned", "terminated", "retired"}),
            HREmployee.hire_date <= datetime.combine(payload.year_end, datetime.max.time(), tzinfo=timezone.utc),
        )
        if policy.branch_id is not None:
            employees_query = employees_query.filter(HREmployee.branch_id == policy.branch_id)
        employees = _scope(employees_query, HREmployee, membership).with_for_update().limit(5001).all()
        if len(employees) > 5000:
            raise HTTPException(409, "Leave rollover exceeds the 5,000 employee safety limit; split by branch")
        for employee in employees:
            if policy.branch_id is None and employee.branch_id is not None:
                branch_override = db.query(HRLeavePolicy.id).filter(
                    HRLeavePolicy.organization_id == membership.organization_id,
                    HRLeavePolicy.branch_id == employee.branch_id,
                    HRLeavePolicy.leave_type == policy.leave_type,
                    HRLeavePolicy.status == "approved",
                    HRLeavePolicy.effective_from <= payload.year_end,
                    or_(HRLeavePolicy.effective_to.is_(None), HRLeavePolicy.effective_to >= payload.year_end),
                ).first()
                if branch_override:
                    continue
            balance = _balance(db, membership.organization_id, employee.id, policy.leave_type, payload.year_end)
            carry_limit = Decimal(str(policy.carry_forward_limit_days))
            excess = max(Decimal("0"), balance - carry_limit)
            if excess <= 0:
                continue
            source_id = f"{policy.id}:{employee.id}:{payload.year_end.isoformat()}"
            key_material = f"{payload.idempotency_key}:{source_id}"
            entry = HRLeaveLedgerEntry(
                organization_id=membership.organization_id, branch_id=employee.branch_id,
                employee_id=employee.id, policy_id=policy.id, leave_type=policy.leave_type,
                entry_type="carry_forward", days_delta=-excess, effective_date=payload.year_end,
                source_type="carry_forward_expiry", source_id=source_id,
                idempotency_key="leave-rollover:" + hashlib.sha256(key_material.encode("utf-8")).hexdigest(),
                created_by=user.id, reason=f"Year-end carry-forward cap {carry_limit} days",
            )
            db.add(entry)
            created += 1
            expired_days += excess
    try:
        db.flush()
        _audit(db, user, membership.organization_id, "hr.leave_carry_forward.posted",
               payload.year_end.isoformat(), f"Created {created} expiry entries; expired {expired_days} days")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Leave rollover was posted concurrently; refresh balances before retrying")
    return {"created_entries": created, "expired_days": str(expired_days),
            "year_end": payload.year_end.isoformat(), "idempotency_key": payload.idempotency_key}


@router.post("/offboarding-settlements")
def settle_offboarding_leave_balance(payload: LeaveOffboardingSettlementIn,
                                     membership=Depends(active_membership),
                                     user: User=Depends(current_user), db: Session=Depends(get_db)):
    _role(membership, {"org_admin", "hr_admin", "payroll_manager"})
    employee = db.query(HREmployee).filter_by(
        id=payload.employee_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not employee or not can_access_branch(membership, employee.branch_id):
        raise HTTPException(404, "Employee not found")
    offboarding = db.query(HRWorkforceRecord).filter(
        HRWorkforceRecord.organization_id == membership.organization_id,
        HRWorkforceRecord.employee_id == employee.id,
        HRWorkforceRecord.record_type == "offboarding",
        HRWorkforceRecord.status == "approved",
    ).order_by(HRWorkforceRecord.id.desc()).with_for_update().first()
    if not offboarding or offboarding.branch_id != employee.branch_id:
        raise HTTPException(409, "An approved offboarding request for this employee branch is required")
    final_date = date.fromisoformat((offboarding.payload or {})["final_working_date"])
    run = db.query(PayrollRun).filter_by(
        id=payload.final_payroll_run_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not run or run.status != "paid" or run.period_start.date() > final_date or run.period_end.date() < final_date:
        raise HTTPException(409, "A paid final payroll run covering the final working date is required")
    if run.branch_id != employee.branch_id:
        raise HTTPException(409, "Final payroll run must match the employee branch")
    if user.id in {offboarding.created_by, offboarding.updated_by, run.created_by, run.submitted_by, run.approved_by, run.paid_by}:
        raise HTTPException(409, "Leave settlement requires an independent authorized reviewer")
    slip = db.query(PayrollPayslip).filter_by(
        organization_id=membership.organization_id, payroll_run_id=run.id, employee_id=employee.id
    ).first()
    if not slip:
        raise HTTPException(409, "Final payroll run has no payslip for this employee")
    adjustment = db.query(PayrollAdjustment).filter_by(
        id=payload.payroll_adjustment_id, organization_id=membership.organization_id,
        employee_id=employee.id, payroll_run_id=run.id, status="applied",
        adjustment_type="earning",
    ).first()
    expected_label = f"Leave encashment: {payload.leave_type}"
    if not adjustment or (adjustment.description or "").strip().casefold() != expected_label.casefold():
        raise HTTPException(409, "An approved and applied final-pay earning explicitly labelled for this leave type is required")
    if user.id in {adjustment.submitted_by, adjustment.decided_by}:
        raise HTTPException(409, "The leave settlement reviewer must be independent of the payroll adjustment maker and approver")
    snapshot_adjustments = (slip.snapshot or {}).get("one_off_adjustments") or []
    if not any(
        int(item.get("id", 0)) == adjustment.id and item.get("type") == "earning"
        and Decimal(str(item.get("amount", "0"))) == Decimal(str(adjustment.amount))
        for item in snapshot_adjustments if isinstance(item, dict)
    ):
        raise HTTPException(409, "The leave encashment adjustment is not present in the immutable payslip snapshot")
    payment = db.query(PayrollPaymentBatchItem).filter_by(
        organization_id=membership.organization_id, payroll_run_id=run.id, status="paid"
    ).first()
    payment_statement_line = db.query(PayrollBankStatementLine).filter_by(
        organization_id=membership.organization_id, batch_item_id=payment.id, status="matched"
    ).first() if payment else None
    payment_journal = db.query(AccountingJournal).filter_by(
        id=payment.settlement_journal_id, organization_id=membership.organization_id, status="posted"
    ).first() if payment and payment.settlement_journal_id else None
    payroll_mapping = db.query(PayrollAccountingMapping).filter_by(
        organization_id=membership.organization_id
    ).first()
    payment_journal_lines = db.query(AccountingJournalLine).filter_by(
        organization_id=membership.organization_id, journal_id=payment_journal.id
    ).all() if payment_journal else []
    payment_journal_evidence = bool(
        payment and payment_journal and payroll_mapping
        and payment_journal.reference == f"PAYROLL-BATCH-{payment.batch_id}-RUN-{run.id}"
        and payment_journal.branch_id == run.branch_id
        and any(x.account_id == payroll_mapping.net_payable_account_id
                and Decimal(str(x.debit)) == Decimal(str(payment.amount)) for x in payment_journal_lines)
        and any(x.account_id == payroll_mapping.bank_account_id
                and Decimal(str(x.credit)) == Decimal(str(payment.amount)) for x in payment_journal_lines)
    )
    if (not payment or not payment.paid_at or not payment.payment_reference
            or Decimal(str(payment.amount)) != Decimal(str(slip.net_pay))
            or not payment_statement_line or not payment_statement_line.matched_by
            or not payment_statement_line.matched_at
            or payment_statement_line.reference != payment.payment_reference
            or Decimal(str(payment_statement_line.amount)) != Decimal(str(payment.amount))
            or payment_statement_line.currency != payment.currency
            or not payroll_mapping or payment_statement_line.bank_account_id != payroll_mapping.bank_account_id
            or not payment_journal_evidence):
        raise HTTPException(409, "Final payroll must be exactly matched to its payslip, bank statement line, mapped accounts and posted settlement journal")
    source_id = f"{employee.id}:{payload.leave_type}:{run.id}:{adjustment.id}"
    existing = db.query(HRLeaveLedgerEntry).filter_by(
        organization_id=membership.organization_id, source_type="offboarding_settlement",
        source_id=source_id,
    ).first()
    if existing:
        return {"id": existing.id, "status": "already_settled", "days_settled": str(-existing.days_delta)}
    balance = _balance(db, membership.organization_id, employee.id, payload.leave_type, final_date)
    if balance <= 0:
        raise HTTPException(409, "There is no positive leave balance to encash")
    policy_row = db.query(HRLeaveLedgerEntry.policy_id).filter_by(
        organization_id=membership.organization_id, employee_id=employee.id,
        leave_type=payload.leave_type,
    ).order_by(HRLeaveLedgerEntry.effective_date.desc(), HRLeaveLedgerEntry.id.desc()).first()
    if not policy_row:
        raise HTTPException(409, "Leave balance has no policy-ledger provenance")
    settlement = HRLeaveLedgerEntry(
        organization_id=membership.organization_id, branch_id=employee.branch_id,
        employee_id=employee.id, policy_id=policy_row[0],
        leave_type=payload.leave_type, entry_type="adjustment", days_delta=-balance,
        effective_date=final_date, source_type="offboarding_settlement", source_id=source_id,
        idempotency_key="offboarding-leave:" + hashlib.sha256(source_id.encode("utf-8")).hexdigest(),
        created_by=user.id, reason=payload.reason,
    )
    db.add(settlement)
    try:
        db.flush()
        _audit(db, user, membership.organization_id, "hr.leave.offboarding_settled", settlement.id,
               f"employee={employee.id};leave_type={payload.leave_type};days={balance};payroll_run={run.id}")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Offboarding leave settlement was posted concurrently")
    return {"id": settlement.id, "status": "settled", "days_settled": str(balance),
            "final_payroll_run_id": run.id, "payroll_adjustment_id": adjustment.id}


@router.get("/balances")
def leave_balances(employee_id: int | None = None, membership=Depends(active_membership), db: Session=Depends(get_db)):
    _role(membership, {"org_admin", "branch_admin", "manager", "hr_admin", "hr_manager", "payroll_manager", "payroll_approver"})
    query = db.query(HRLeaveLedgerEntry.employee_id, HRLeaveLedgerEntry.leave_type,
                     func.sum(HRLeaveLedgerEntry.days_delta).label("balance")).filter(
        HRLeaveLedgerEntry.organization_id == membership.organization_id
    ).group_by(HRLeaveLedgerEntry.employee_id, HRLeaveLedgerEntry.leave_type)
    query = _scope(query, HRLeaveLedgerEntry, membership)
    if employee_id:
        query = query.filter(HRLeaveLedgerEntry.employee_id == employee_id)
    rows = query.limit(5000).all()
    return [{"employee_id": x.employee_id, "leave_type": x.leave_type, "balance_days": str(x.balance or 0)} for x in rows]
