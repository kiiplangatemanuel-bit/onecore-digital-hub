"""HR and payroll APIs with tenant isolation, branch checks and maker-checker approvals.

Statutory rates are never bundled as defaults. A rule set must cite current official
KRA, NSSF and SHA source evidence. Multi-member organizations require a different
authorized approver; only a verified sole active organization administrator may
self-approve when no second member exists.
"""
from calendar import monthrange
import base64
import hashlib
import hmac
import uuid
from datetime import date, datetime, time, timezone
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import and_, or_, func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.authorization import require_permission, branch_scope_ids, can_access_branch
from app.core.config import settings
from app.core.database import get_db
from app.core.hr_payroll_models import HREmployee, HRLeaveRequest, HRAttendanceRecord, PayrollRuleSet, PayrollRun, PayrollPayslip, PayrollAccountingMapping, PayrollAccountingLink, PayrollPaymentBatch, PayrollPaymentBatchItem, PayrollBankStatementLine, PayrollAdjustment
from app.core.hr_leave_models import HRLeavePolicy, HRLeaveLedgerEntry
from app.core.identity_models import IdentityEmailDelivery
from app.services.identity_email import queue_payroll_payslip_email, payroll_payslip_event_key
from app.core.models import AuditEvent, Branch, Organization, User, Membership, Record, AccountingAccount, AccountingJournal, AccountingJournalLine, AccountingFiscalPeriod, AccountingBankStatement, AccountingBankStatementLine
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.services.accounting import validate_journal_lines

router = APIRouter(prefix="/api/v1", tags=["HR and Payroll"])
CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def dec(value):
    return Decimal(str(value or 0))


def rounded(value):
    return dec(value).quantize(CENT, rounding=ROUND_HALF_UP)


def audit(db, user, org_id, action, kind, row_id, detail=""):
    db.add(AuditEvent(actor_user_id=user.id, organization_id=org_id, action=action,
                      resource_type=kind, resource_id=str(row_id), detail=detail))


def scoped(query, model, membership):
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return query.filter(model.id == -1)
        query = query.filter(model.branch_id.in_(allowed))
    return query


def require_hr_read(membership):
    allowed={"org_admin","branch_admin","manager","accountant","hr_admin","hr_manager","payroll_manager","payroll_approver","payroll_payment","payroll_accounting"}
    if (membership.role or "").lower() not in allowed:
        raise HTTPException(403,"HR and payroll data requires an authorized HR, finance or organization role")


def require_hr_write(membership):
    allowed={"org_admin","branch_admin","hr_admin","hr_manager"}
    if (membership.role or "").lower() not in allowed:
        raise HTTPException(403,"Employee and leave administration requires an authorized HR role")


def assert_approval_actor(membership, user_id, creator_id, submitter_id, resource):
    """Enforce maker-checker for every role, including organization administrators."""
    if user_id in {creator_id, submitter_id}:
        raise HTTPException(409, f"A different authorized user must approve this {resource}")


def require_payroll_action(membership, action):
    allowed={
        "prepare":{"org_admin","hr_admin","hr_manager","payroll_manager"},
        "approve":{"org_admin","payroll_approver"},
        "pay":{"org_admin","payroll_payment"},
        "accounting":{"org_admin","payroll_accounting"},
    }
    if (membership.role or "").lower() not in allowed[action]:
        raise HTTPException(403,"Your role is not authorized for this payroll action")


def require_payroll_reconciliation_branch_scope(membership):
    """Bank statement lines have no branch key, so only org-wide members may reconcile them."""
    if branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Payroll bank statement reconciliation requires organization-wide branch access")


def branch_or_404(db, membership, branch_id):
    if not can_access_branch(membership, branch_id):
        raise HTTPException(404, "Branch not found")
    if branch_id is not None and not db.query(Branch).filter_by(
        id=branch_id, organization_id=membership.organization_id, is_active=True
    ).first():
        raise HTTPException(404, "Branch not found")


def is_single_member_organization(db, membership):
    """Return true only when this organization has exactly one active member."""
    active_member_count = (
        db.query(func.count(func.distinct(Membership.user_id)))
        .filter(
            Membership.organization_id == membership.organization_id,
            Membership.is_active.is_(True),
        )
        .scalar()
    )
    return active_member_count == 1


class EmployeeIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    branch_id: str | None = None
    employee_number: str = Field(min_length=1, max_length=60)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: str = Field(default="", max_length=320)
    phone: str = Field(default="", max_length=32)
    department: str = Field(default="", max_length=120)
    department_record_id: int | None = Field(default=None, gt=0)
    job_title: str = Field(default="", max_length=120)
    manager_employee_id: int | None = Field(default=None, gt=0)
    employment_type: str = Field(default="permanent", pattern="^(permanent|contract|casual|intern)$")
    employment_status: str = Field(default="draft", pattern="^(draft|pending_approval)$")
    hire_date: date
    base_salary: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    currency: str = Field(default="KES", pattern="^[A-Z]{3}$")
    recurring_allowances: dict[str, Decimal] = Field(default_factory=dict)
    recurring_benefits: dict[str, Decimal] = Field(default_factory=dict)
    pension_contribution: Decimal = Field(default=ZERO, ge=0, max_digits=18, decimal_places=2)
    scheduled_minutes_per_day: int = Field(default=480, ge=60, le=1440)
    scheduled_workdays_per_month: Decimal | None = Field(default=None, ge=1, le=31, max_digits=5, decimal_places=2)
    overtime_multiplier: Decimal | None = Field(default=None, ge=1, le=5, max_digits=5, decimal_places=2)

    @field_validator("recurring_allowances", "recurring_benefits")
    @classmethod
    def valid_components(cls, values):
        if len(values) > 30 or any(not k.strip() or len(k) > 80 or not dec(v).is_finite() or dec(v) < 0 or dec(v).quantize(CENT) != dec(v) for k, v in values.items()):
            raise ValueError("Pay components must have named, finite, non-negative amounts with at most two decimal places")
        return values


class EmployeeUpdateIn(BaseModel):
    """Partial employee identity/contact profile update, not a compensation or contract amendment."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    branch_id: str | None = None
    employee_number: str | None = Field(default=None, min_length=1, max_length=60)
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=32)
    department: str | None = Field(default=None, max_length=120)
    department_record_id: int | None = Field(default=None, gt=0)
    job_title: str | None = Field(default=None, max_length=120)
    manager_employee_id: int | None = Field(default=None, gt=0)
    scheduled_minutes_per_day: int | None = Field(default=None, ge=60, le=1440)
    scheduled_workdays_per_month: Decimal | None = Field(default=None, ge=1, le=31, max_digits=5, decimal_places=2)

    @model_validator(mode="after")
    def reject_null_non_nullable_fields(self):
        nullable_fields = {"branch_id", "scheduled_workdays_per_month", "manager_employee_id", "department_record_id"}
        for field_name in self.model_fields_set:
            if getattr(self, field_name) is None and field_name not in nullable_fields:
                raise ValueError(f"{field_name} cannot be null")
        return self


class LeaveIn(BaseModel):
    leave_type: str = Field(pattern="^(annual|sick|maternity|paternity|compassionate|unpaid|other)$")
    start_date: date
    end_date: date
    days: Decimal = Field(gt=0, le=366, max_digits=7, decimal_places=2)
    reason: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def valid_range(self):
        if self.end_date < self.start_date:
            raise ValueError("Leave end date must not precede start date")
        if self.days > Decimal((self.end_date - self.start_date).days + 1):
            raise ValueError("Leave days cannot exceed the calendar days in the requested range")
        return self


class LeaveDecisionIn(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: str = Field(default="", max_length=500)


class RuleSetIn(BaseModel):
    effective_from: date
    effective_to: date | None = None
    currency: str = Field(default="KES", pattern="^[A-Z]{3}$")
    paye_bands: list[dict] = Field(min_length=1, max_length=20)
    personal_relief: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    pension_tax_deductible_limit: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    nssf_tiers: list[dict] = Field(min_length=1, max_length=10)
    shif_rate: Decimal = Field(ge=0, le=1, decimal_places=6)
    shif_minimum: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    housing_levy_employee_rate: Decimal = Field(ge=0, le=1, decimal_places=6)
    housing_levy_employer_rate: Decimal = Field(ge=0, le=1, decimal_places=6)
    source_evidence: list[dict] = Field(min_length=3, max_length=20)
    insurance_relief_rate: Decimal = Field(gt=0, le=1, decimal_places=6)
    insurance_relief_monthly_limit: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    mortgage_interest_monthly_limit: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    post_retirement_medical_monthly_limit: Decimal = Field(gt=0, max_digits=18, decimal_places=2)

    @model_validator(mode="after")
    def validate_rule_structure(self):
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("Effective end must not precede effective start")
        previous = Decimal("0")
        for index, band in enumerate(self.paye_bands):
            if not {"lower_bound", "upper_bound", "rate"}.issubset(band):
                raise ValueError("Each PAYE band requires lower_bound, upper_bound and rate")
            lower = dec(band.get("lower_bound"))
            upper = None if band.get("upper_bound") is None else dec(band["upper_bound"])
            rate = dec(band.get("rate"))
            if lower != previous or rate < 0 or rate > 1 or (upper is not None and upper <= lower):
                raise ValueError("PAYE bands must be contiguous, increasing and have rates between 0 and 1")
            if upper is None and index != len(self.paye_bands) - 1:
                raise ValueError("Only the final PAYE band may be open-ended")
            if upper is not None:
                previous = upper
        if self.paye_bands[-1].get("upper_bound") is not None:
            raise ValueError("The final PAYE band must be open-ended")
        previous = Decimal("0")
        for tier in self.nssf_tiers:
            if not {"lower_bound", "upper_bound", "employee_rate", "employer_rate"}.issubset(tier):
                raise ValueError("Each NSSF tier requires lower_bound, upper_bound, employee_rate and employer_rate")
            lower, upper = dec(tier.get("lower_bound")), dec(tier.get("upper_bound"))
            if lower != previous or upper <= lower:
                raise ValueError("NSSF tiers must be contiguous and increasing")
            for key in ("employee_rate", "employer_rate"):
                if dec(tier.get(key)) < 0 or dec(tier.get(key)) > 1:
                    raise ValueError("NSSF contribution rates must be between 0 and 1")
            previous = upper
        authorities = set()
        for item in self.source_evidence:
            authority = str(item.get("authority", "")).upper()
            url = str(item.get("url", ""))
            parsed = urlparse(url)
            host = (parsed.hostname or "").lower()
            allowed = {"KRA": ("kra.go.ke",), "NSSF": ("nssf.or.ke", "mygov.go.ke"), "SHA": ("sha.go.ke", "new.kenyalaw.org")}
            if authority not in allowed or parsed.scheme != "https" or not any(host == d or host.endswith("." + d) for d in allowed.get(authority, ())):
                raise ValueError("Evidence must link to official HTTPS KRA, NSSF or SHA sources")
            if not item.get("title") or not item.get("effective_date") or not item.get("checked_on"):
                raise ValueError("Each statutory source needs title, effective_date and checked_on")
            try:
                date.fromisoformat(str(item["effective_date"]))
                date.fromisoformat(str(item["checked_on"]))
            except ValueError:
                raise ValueError("Statutory evidence dates must use YYYY-MM-DD")
            authorities.add(authority)
        if not {"KRA", "NSSF", "SHA"}.issubset(authorities):
            raise ValueError("Current official KRA, NSSF and SHA evidence is required")
        return self


class PayrollRunIn(BaseModel):
    branch_id: str | None = None
    period_start: date
    period_end: date
    employee_ids: list[int] = Field(default_factory=list, max_length=2000)
    all_eligible: bool = False
    idempotency_key: str = Field(min_length=8, max_length=100)

    @model_validator(mode="after")
    def valid_period(self):
        if self.period_end < self.period_start:
            raise ValueError("Payroll period end must not precede start")
        if self.period_start.day != 1 or self.period_end != date(self.period_start.year, self.period_start.month, monthrange(self.period_start.year, self.period_start.month)[1]):
            raise ValueError("Monthly payroll periods must cover one complete calendar month")
        if len(self.employee_ids) != len(set(self.employee_ids)):
            raise ValueError("Employee IDs must be unique")
        if self.all_eligible and self.employee_ids:
            raise ValueError("Choose all eligible employees or a specific employee list, not both")
        if not self.all_eligible and not self.employee_ids:
            raise ValueError("Select employees or enable all_eligible")
        return self


class PayslipEmailRetryIn(BaseModel):
    payslip_id: int = Field(gt=0)


class PaidIn(BaseModel):
    payment_reference: str = Field(min_length=3, max_length=120)


class PayrollAdjustmentIn(BaseModel):
    adjustment_type: str = Field(pattern="^(earning|deduction)$")
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    effective_date: date
    description: str = Field(min_length=2, max_length=160)
    reason: str = Field(min_length=3, max_length=500)
    idempotency_key: str = Field(min_length=8, max_length=100)


class PayrollAdjustmentDecisionIn(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: str = Field(default="", max_length=500)


def payroll_adjustment_out(row):
    return {
        "id": row.id, "employee_id": row.employee_id, "branch_id": row.branch_id,
        "adjustment_type": row.adjustment_type, "amount": str(row.amount),
        "effective_date": row.effective_date.isoformat(), "description": row.description,
        "reason": row.reason, "status": row.status, "submitted_by": row.submitted_by,
        "decided_by": row.decided_by, "decided_at": row.decided_at.isoformat() if row.decided_at else None,
        "payroll_run_id": row.payroll_run_id, "created_at": row.created_at.isoformat(),
    }


def can_view_employee_compensation(membership) -> bool:
    return (membership.role or "").lower() in {
        "org_admin", "hr_admin", "hr_manager",
        "payroll_manager", "payroll_approver", "payroll_payment", "payroll_accounting",
    }


def employee_out(x, include_compensation=False):
    data = {
        "id": x.id, "termination_date": x.termination_date.date().isoformat() if x.termination_date else None,
        "planned_termination_date": x.planned_termination_date.date().isoformat() if x.planned_termination_date else None,
        "planned_termination_status": x.planned_termination_status, "branch_id": x.branch_id,
        "employee_number": x.employee_number, "first_name": x.first_name, "last_name": x.last_name,
        "email": x.email, "phone": x.phone, "department": x.department,
        "department_record_id": x.department_record_id, "job_title": x.job_title,
        "manager_employee_id": x.manager_employee_id, "employment_type": x.employment_type,
        "employment_status": x.employment_status, "hire_date": x.hire_date.date().isoformat(),
        "currency": x.currency, "scheduled_minutes_per_day": x.scheduled_minutes_per_day,
        "scheduled_workdays_per_month": str(x.scheduled_workdays_per_month) if x.scheduled_workdays_per_month is not None else None,
    }
    if include_compensation:
        data.update({
            "base_salary": str(x.base_salary), "recurring_allowances": x.recurring_allowances,
            "recurring_benefits": x.recurring_benefits, "pension_contribution": str(x.pension_contribution),
            "overtime_multiplier": str(x.overtime_multiplier) if x.overtime_multiplier is not None else None,
        })
    return data


def _assert_complete_statutory_rules(rules, source_evidence=None):
    required = (
        "shif_minimum", "insurance_relief_rate", "insurance_relief_monthly_limit",
        "mortgage_interest_monthly_limit", "post_retirement_medical_monthly_limit",
    )
    missing = [key for key in required if key not in (rules or {}) or dec((rules or {}).get(key, ZERO)) <= ZERO]
    evidence = source_evidence if source_evidence is not None else (rules or {}).get("source_evidence", [])
    authorities = {item.get("authority") for item in evidence if isinstance(item, dict)}
    missing_authorities = {"KRA", "NSSF", "SHA"} - authorities
    if missing or missing_authorities:
        details = []
        if missing:
            details.append("statutory configuration: " + ", ".join(missing))
        if missing_authorities:
            details.append("official source evidence: " + ", ".join(sorted(missing_authorities)))
        raise HTTPException(409, "Approved payroll rule set is incomplete for current statutory calculations (" + "; ".join(details) + "). Create and approve a new effective-dated rule-set version.")


def _progressive_tax(taxable, bands):
    tax = ZERO
    for band in bands:
        lower = dec(band["lower_bound"])
        upper = None if band.get("upper_bound") is None else dec(band["upper_bound"])
        taxable_in_band = max(ZERO, taxable - lower)
        if upper is not None:
            taxable_in_band = min(taxable_in_band, upper - lower)
        tax += taxable_in_band * dec(band["rate"])
    return rounded(tax)


def _tiered_contribution(gross, tiers, rate_key):
    total = ZERO
    for tier in tiers:
        lower, upper = dec(tier["lower_bound"]), dec(tier["upper_bound"])
        pensionable = max(ZERO, min(gross, upper) - lower)
        total += pensionable * dec(tier[rate_key])
    return rounded(total)


def _calculate(employee, rules, period_start, period_end, overtime_minutes=0, unpaid_leave_days=ZERO,
               one_off_earnings=ZERO, one_off_deductions=ZERO, one_off_items=None):
    total_days = (period_end - period_start).days + 1
    hired = employee.hire_date.date() if isinstance(employee.hire_date, datetime) else employee.hire_date
    effective_termination = employee.termination_date or employee.planned_termination_date
    terminated = effective_termination.date() if isinstance(effective_termination, datetime) else effective_termination
    eligible_start = max(period_start, hired)
    eligible_end = min(period_end, terminated or period_end)
    eligible_days = max(0, (eligible_end - eligible_start).days + 1)
    if eligible_days == 0:
        raise HTTPException(422, f"Employee {employee.employee_number} was not employed during this payroll period")
    factor = Decimal(eligible_days) / Decimal(total_days)
    allowances = {k: rounded(dec(v) * factor) for k, v in (employee.recurring_allowances or {}).items()}
    benefits = {k: rounded(dec(v) * factor) for k, v in (employee.recurring_benefits or {}).items()}
    prorated_salary = rounded(dec(employee.base_salary) * factor)
    unpaid_leave_days = dec(unpaid_leave_days)
    if unpaid_leave_days > Decimal(eligible_days):
        raise HTTPException(422, f"Unpaid leave exceeds eligible payroll days for employee {employee.employee_number}")
    unpaid_leave_deduction = rounded(dec(employee.base_salary) * unpaid_leave_days / Decimal(total_days))
    overtime_earnings = ZERO
    if overtime_minutes:
        if employee.overtime_multiplier is None:
            raise HTTPException(409, f"Configure an approved overtime multiplier for employee {employee.employee_number}")
        scheduled_workdays = dec(employee.scheduled_workdays_per_month or ZERO)
        if scheduled_workdays <= ZERO:
            raise HTTPException(409, f"Configure contractual scheduled workdays per month for employee {employee.employee_number}")
        monthly_work_minutes = scheduled_workdays * Decimal(employee.scheduled_minutes_per_day or 480)
        minute_rate = dec(employee.base_salary) / monthly_work_minutes
        overtime_earnings = rounded(minute_rate * Decimal(overtime_minutes) * dec(employee.overtime_multiplier))
    one_off_earnings = rounded(one_off_earnings)
    one_off_deductions = rounded(one_off_deductions)
    gross = rounded(prorated_salary - unpaid_leave_deduction + overtime_earnings + one_off_earnings + sum(allowances.values(), ZERO) + sum(benefits.values(), ZERO))
    pension = rounded(dec(employee.pension_contribution) * factor)
    nssf_employee = _tiered_contribution(gross, rules["nssf_tiers"], "employee_rate")
    nssf_employer = _tiered_contribution(gross, rules["nssf_tiers"], "employer_rate")
    shif_rate_amount = rounded(gross * dec(rules["shif_rate"]))
    shif = max(dec(rules.get("shif_minimum", "300.00")) if gross > ZERO else ZERO, shif_rate_amount)
    shif = rounded(shif)
    # KRA defines AHL gross monthly salary as basic salary plus regular cash
    # allowances. Exclude non-cash benefits, overtime and irregular one-off pay.
    housing_levy_base = rounded(prorated_salary - unpaid_leave_deduction + sum(allowances.values(), ZERO))
    housing_employee = rounded(housing_levy_base * dec(rules["housing_levy_employee_rate"]))
    housing_employer = rounded(housing_levy_base * dec(rules["housing_levy_employer_rate"]))
    # KRA allowable employment-income deductions and tax reliefs are
    # controlled by the effective-dated approved rule set, never hardcoded.
    # Employee declarations are separately evidence-backed in tax_profile.
    tax_profile = employee.tax_profile or {}
    deductible_pension = min(nssf_employee + pension, dec(rules["pension_tax_deductible_limit"]))
    mortgage_interest = min(
        dec(tax_profile.get("monthly_mortgage_interest", ZERO)),
        dec(rules.get("mortgage_interest_monthly_limit", ZERO)),
    )
    post_retirement_medical = min(
        dec(tax_profile.get("monthly_post_retirement_medical_fund", ZERO)),
        dec(rules.get("post_retirement_medical_monthly_limit", ZERO)),
    )
    non_taxable_names = set(tax_profile.get("non_taxable_for_paye_components") or [])
    non_taxable_earnings = rounded(
        sum((amount for name, amount in allowances.items() if name in non_taxable_names), ZERO)
        + sum((amount for name, amount in benefits.items() if name in non_taxable_names), ZERO)
    )
    taxable_earnings = max(ZERO, gross - non_taxable_earnings)
    taxable = max(ZERO, taxable_earnings - shif - housing_employee - deductible_pension
                  - mortgage_interest - post_retirement_medical)
    resident = tax_profile.get("tax_residency", "resident") == "resident"
    personal_relief = dec(rules["personal_relief"]) if resident else ZERO
    insurance_relief = ZERO
    if resident:
        insurance_relief = min(
            dec(tax_profile.get("monthly_insurance_premiums", ZERO))
            * dec(rules.get("insurance_relief_rate", ZERO)),
            dec(rules.get("insurance_relief_monthly_limit", ZERO)),
        )
    paye_before_reliefs = rounded(_progressive_tax(taxable, rules["paye_bands"]))
    paye = rounded(max(ZERO, paye_before_reliefs - personal_relief - insurance_relief))
    deductions = rounded(paye + nssf_employee + shif + housing_employee + pension + one_off_deductions)
    net = rounded(gross - deductions)
    if net < 0:
        raise HTTPException(422, f"Payroll deductions exceed gross pay for employee {employee.employee_number}")
    return {"employee_id": employee.id, "employee_number": employee.employee_number,
            "employee_name": (employee.first_name + " " + employee.last_name).strip(),
            "gross_pay": str(gross), "housing_levy_base": str(housing_levy_base), "taxable_earnings": str(taxable_earnings),
            "non_taxable_earnings": str(non_taxable_earnings), "taxable_pay": str(taxable), "paye": str(paye),
            "overtime_minutes": int(overtime_minutes), "overtime_earnings": str(overtime_earnings),
            "one_off_earnings": str(one_off_earnings), "one_off_deductions": str(one_off_deductions),
            "one_off_adjustments": one_off_items or [],
            "unpaid_leave_days": str(unpaid_leave_days), "unpaid_leave_deduction": str(unpaid_leave_deduction),
            "proration_days": eligible_days, "period_days": total_days, "proration_factor": str(factor), "base_salary_prorated": str(prorated_salary),
            "nssf_employee": str(nssf_employee), "nssf_employer": str(nssf_employer),
            "shif_employee": str(shif), "housing_levy_employee": str(housing_employee),
            "housing_levy_employer": str(housing_employer), "pension_employee": str(pension),
            "mortgage_interest_deduction": str(mortgage_interest),
            "post_retirement_medical_deduction": str(post_retirement_medical),
            "personal_relief": str(personal_relief), "insurance_relief": str(rounded(insurance_relief)),
            "paye_before_reliefs": str(paye_before_reliefs),
            "total_deductions": str(deductions), "net_pay": str(net),
            "allowances": {k: str(v) for k, v in allowances.items()},
            "benefits": {k: str(v) for k, v in benefits.items()},
            "rule_set_id": None}


@router.get("/hr/employees")
def list_employees(membership=Depends(active_membership), db: Session=Depends(get_db),
                   limit: int=Query(100, ge=1, le=500),
                   manager_eligible: bool=Query(False)):
    require_permission(membership, "read")
    require_hr_read(membership)
    q = db.query(HREmployee).filter_by(organization_id=membership.organization_id)
    q = scoped(q, HREmployee, membership)
    if manager_eligible:
        q = q.filter(HREmployee.employment_status.in_(("active", "on_probation")))
    return [employee_out(x, include_compensation=can_view_employee_compensation(membership)) for x in q.order_by(HREmployee.employee_number).limit(limit).all()]


def _validate_employee_department(db, organization_id: int, branch_id: str | None,
                                   department_record_id: int | None):
    if department_record_id is None:
        return None
    row = db.query(Record).filter_by(
        id=department_record_id, organization_id=organization_id,
        module_key="hr", record_type="department",
    ).first()
    if not row or not (row.data or {}).get("is_active", True):
        raise HTTPException(422, "Department must be an active department in the same organization")
    if row.branch_id not in {None, branch_id}:
        raise HTTPException(422, "Department must be organization-wide or assigned to the employee branch")
    return row


def _validate_employee_manager(db, organization_id: int, branch_id: str | None,
                                manager_employee_id: int | None, employee_id: int | None = None):
    if manager_employee_id is None:
        return
    if employee_id is not None and manager_employee_id == employee_id:
        raise HTTPException(422, "An employee cannot be their own reporting manager")
    manager = db.query(HREmployee).filter_by(
        id=manager_employee_id, organization_id=organization_id,
    ).first()
    if not manager or manager.employment_status not in {"active", "on_probation"}:
        raise HTTPException(422, "Reporting manager must be an active employee in the same organization")
    if manager.branch_id not in {None, branch_id}:
        raise HTTPException(422, "Reporting manager must belong to the same branch or an organization-wide branch")
    seen = {employee_id} if employee_id is not None else set()
    cursor = manager
    while cursor:
        if cursor.id in seen:
            raise HTTPException(409, "Reporting manager assignment would create an organizational cycle")
        if cursor.branch_id not in {None, branch_id} or cursor.employment_status not in {"active", "on_probation"}:
            raise HTTPException(409, "Every reporting manager in the chain must be active and within the employee branch or organization-wide scope")
        seen.add(cursor.id)
        if not cursor.manager_employee_id:
            break
        cursor = db.query(HREmployee).filter_by(
            id=cursor.manager_employee_id, organization_id=organization_id,
        ).first()
        if cursor is None:
            raise HTTPException(409, "Reporting manager chain must remain within the same organization")


@router.post("/hr/employees", status_code=201)
def create_employee(payload: EmployeeIn, membership=Depends(active_membership),
                    user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_hr_write(membership)
    if not can_view_employee_compensation(membership):
        raise HTTPException(403, "Creating an employee with compensation requires an authorized HR role")
    branch_or_404(db, membership, payload.branch_id)
    _validate_employee_manager(db, membership.organization_id, payload.branch_id, payload.manager_employee_id)
    department_record = _validate_employee_department(db, membership.organization_id, payload.branch_id, payload.department_record_id)
    row = HREmployee(organization_id=membership.organization_id, branch_id=payload.branch_id,
        employee_number=payload.employee_number, first_name=payload.first_name, last_name=payload.last_name,
        email=payload.email, phone=payload.phone, department=(department_record.data or {}).get("name", payload.department) if department_record else payload.department,
        department_record_id=payload.department_record_id, job_title=payload.job_title,
        manager_employee_id=payload.manager_employee_id,
        employment_type=payload.employment_type, employment_status=payload.employment_status,
        hire_date=datetime.combine(payload.hire_date, time.min, tzinfo=timezone.utc),
        base_salary=payload.base_salary, currency=payload.currency,
        recurring_allowances={k: str(v) for k,v in payload.recurring_allowances.items()},
        recurring_benefits={k: str(v) for k,v in payload.recurring_benefits.items()},
        pension_contribution=payload.pension_contribution, scheduled_minutes_per_day=payload.scheduled_minutes_per_day,
        scheduled_workdays_per_month=payload.scheduled_workdays_per_month,
        overtime_multiplier=payload.overtime_multiplier, created_by=user.id)
    db.add(row)
    try:
        db.flush()
        audit(db, user, membership.organization_id, "hr.employee.created", "hr_employee", row.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Employee number already exists in this organization")
    db.refresh(row)
    return employee_out(row, include_compensation=can_view_employee_compensation(membership))


@router.patch("/hr/employees/{employee_id}")
def update_employee(employee_id: int, payload: EmployeeUpdateIn,
                    membership=Depends(active_membership), user: User=Depends(current_user),
                    db: Session=Depends(get_db)):
    require_hr_write(membership)
    row = db.query(HREmployee).filter_by(
        id=employee_id, organization_id=membership.organization_id,
    ).with_for_update().first()
    if row is None or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Employee not found")
    if row.employment_status in FINAL_EMPLOYMENT_STATUSES:
        raise HTTPException(409, "Finalized employee records cannot be changed; preserve history and use a controlled correction workflow")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "Provide at least one employee field to update")
    if "email" in changes:
        if (membership.role or "").lower() not in {"org_admin", "hr_admin"}:
            raise HTTPException(403, "Only an organization or HR administrator can change an employee sign-in email")
        email = (changes["email"] or "").strip()
        if email:
            duplicate_email = db.query(HREmployee).filter(
                HREmployee.organization_id == membership.organization_id,
                HREmployee.id != row.id,
                func.lower(HREmployee.email) == email.lower(),
            ).first()
            if duplicate_email:
                raise HTTPException(409, "Another employee profile already uses this email address")
        changes["email"] = email
    if "branch_id" in changes:
        target_branch = changes["branch_id"]
        if target_branch is None and row.branch_id is not None:
            raise HTTPException(422, "An assigned employee cannot be moved to an unscoped branch")
        allowed = branch_scope_ids(membership)
        if allowed is not None and (target_branch is None or str(target_branch) not in allowed):
            raise HTTPException(404, "Branch not found")
        branch_or_404(db, membership, target_branch)
    if "department" in changes and row.department_record_id and "department_record_id" not in changes:
        raise HTTPException(422, "Choose an organization department record when changing a linked employee department")
    if "manager_employee_id" in changes or "branch_id" in changes:
        _validate_employee_manager(
            db, membership.organization_id, changes.get("branch_id", row.branch_id),
            changes.get("manager_employee_id", row.manager_employee_id), row.id,
        )
    if "department_record_id" in changes or "branch_id" in changes:
        department_record = _validate_employee_department(
            db, membership.organization_id, changes.get("branch_id", row.branch_id),
            changes.get("department_record_id", row.department_record_id),
        )
        if "department_record_id" in changes:
            changes["department"] = (department_record.data or {}).get("name", "") if department_record else ""
    for key, value in changes.items():
        setattr(row, key, value)
    try:
        audit(db, user, membership.organization_id, "hr.employee.profile_updated", "hr_employee",
              row.id, "changed_fields=" + ",".join(sorted(changes.keys())))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Employee number already exists in this organization")
    db.refresh(row)
    return employee_out(row, include_compensation=can_view_employee_compensation(membership))


class EmployeeTaxProfileIn(BaseModel):
    tax_residency: str = Field(default="resident", pattern="^(resident|non_resident)$")
    monthly_insurance_premiums: Decimal = Field(default=ZERO, ge=0, max_digits=18, decimal_places=2)
    monthly_mortgage_interest: Decimal = Field(default=ZERO, ge=0, max_digits=18, decimal_places=2)
    monthly_post_retirement_medical_fund: Decimal = Field(default=ZERO, ge=0, max_digits=18, decimal_places=2)
    insurance_evidence_reference: str = Field(default="", max_length=500)
    mortgage_evidence_reference: str = Field(default="", max_length=500)
    post_retirement_medical_evidence_reference: str = Field(default="", max_length=500)
    non_taxable_for_paye_components: list[str] = Field(default_factory=list, max_length=30)
    paye_exemption_evidence_reference: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def require_evidence_for_claimed_reliefs(self):
        if self.monthly_insurance_premiums > ZERO and not self.insurance_evidence_reference.strip():
            raise ValueError("Insurance premium relief requires a supporting evidence reference")
        if self.monthly_mortgage_interest > ZERO and not self.mortgage_evidence_reference.strip():
            raise ValueError("Mortgage interest deduction requires a supporting evidence reference")
        if self.monthly_post_retirement_medical_fund > ZERO and not self.post_retirement_medical_evidence_reference.strip():
            raise ValueError("Post-retirement medical fund deduction requires a supporting evidence reference")
        if len(set(self.non_taxable_for_paye_components)) != len(self.non_taxable_for_paye_components):
            raise ValueError("PAYE-exempt component names must be unique")
        if any(not name.strip() or len(name) > 80 for name in self.non_taxable_for_paye_components):
            raise ValueError("PAYE-exempt component names must be non-empty and at most 80 characters")
        if self.non_taxable_for_paye_components and not self.paye_exemption_evidence_reference.strip():
            raise ValueError("PAYE-exempt earnings require an approved exemption evidence reference")
        return self


@router.get("/hr/employees/{employee_id}/tax-profile")
def get_employee_tax_profile(employee_id: int, membership=Depends(active_membership),
                             db: Session=Depends(get_db)):
    require_permission(membership, "read")
    if (membership.role or "").lower() not in {"org_admin", "hr_admin", "hr_manager", "payroll_manager", "payroll_approver", "payroll_accounting"}:
        raise HTTPException(403, "Employee tax profiles require authorized HR or payroll access")
    row = db.query(HREmployee).filter_by(
        id=employee_id, organization_id=membership.organization_id
    ).first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Employee not found")
    return row.tax_profile or {"tax_residency": "resident"}


@router.put("/hr/employees/{employee_id}/tax-profile")
def put_employee_tax_profile(employee_id: int, payload: EmployeeTaxProfileIn,
                             membership=Depends(active_membership), user: User=Depends(current_user),
                             db: Session=Depends(get_db)):
    require_permission(membership, "update")
    if (membership.role or "").lower() not in {"org_admin", "hr_admin", "hr_manager", "payroll_manager"}:
        raise HTTPException(403, "Only authorized HR or payroll managers may update employee tax profiles")
    row = db.query(HREmployee).filter_by(
        id=employee_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Employee not found")
    known_components = set((row.recurring_allowances or {}).keys()) | set((row.recurring_benefits or {}).keys())
    unknown_components = set(payload.non_taxable_for_paye_components) - known_components
    if unknown_components:
        raise HTTPException(422, "PAYE-exempt component names must match configured employee allowances or benefits")
    row.tax_profile = payload.model_dump(mode="json")
    audit(db, user, membership.organization_id, "hr.employee.tax_profile_updated",
          "hr_employee", row.id, "Tax residency and evidenced deduction declarations updated")
    db.commit()
    db.refresh(row)
    return {"employee_id": row.id, **(row.tax_profile or {})}


class EmploymentChangeIn(BaseModel):
    status: str = Field(pattern="^(draft|pending_approval|active|on_probation|on_leave|suspended|archived)$")
    termination_date: date | None = None
    reason: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def final_dates_are_offboarding_only(self):
        if self.termination_date is not None:
            raise ValueError("Final employment dates and resignation/termination/retirement status are controlled by approved offboarding")
        return self


FINAL_EMPLOYMENT_STATUSES = {"resigned", "terminated", "retired", "archived"}
EMPLOYMENT_TRANSITIONS = {
    "draft": {"pending_approval"},
    "pending_approval": {"draft", "active"},
    "active": {"on_probation", "on_leave", "suspended"},
    "on_probation": {"active", "on_leave", "suspended"},
    "on_leave": {"active", "suspended"},
    "suspended": {"active"},
    "resigned": {"archived"},
    "terminated": {"archived"},
    "retired": {"archived"},
    "pending_onboarding": set(),
    "archived": set(),
}


@router.post("/hr/employees/{employee_id}/employment-status")
def change_employment_status(employee_id: int, payload: EmploymentChangeIn,
                             membership=Depends(active_membership), user: User=Depends(current_user),
                             db: Session=Depends(get_db)):
    require_hr_write(membership)
    row=db.query(HREmployee).filter_by(
        id=employee_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row or not can_access_branch(membership,row.branch_id):
        raise HTTPException(404, "Employee not found")
    current = row.employment_status or "active"
    if payload.status == current:
        raise HTTPException(409, "Employee already has the requested employment status")
    if payload.status not in EMPLOYMENT_TRANSITIONS.get(current, set()):
        raise HTTPException(409, f"Employment status transition from {current} to {payload.status} is not permitted")
    if current == "pending_approval" and payload.status == "active" and row.created_by == user.id:
        raise HTTPException(403, "The employee record creator cannot approve their own activation")
    if payload.status == "archived" and current not in {"resigned", "terminated", "retired"}:
        raise HTTPException(409, "Only an employee finalized through approved offboarding can be archived")
    if payload.status != "archived":
        row.termination_date=None
    row.employment_status=payload.status
    audit(db,user,membership.organization_id,"hr.employee.status_changed","hr_employee",row.id,
          f"{current}->{payload.status};{payload.reason}")
    db.commit()
    db.refresh(row)
    return employee_out(row, include_compensation=can_view_employee_compensation(membership))


@router.post("/hr/employees/{employee_id}/leave", status_code=201)
def request_leave(employee_id: int, payload: LeaveIn, membership=Depends(active_membership),
                  user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_hr_write(membership)
    employee = db.query(HREmployee).filter_by(id=employee_id, organization_id=membership.organization_id).first()
    if not employee or not can_access_branch(membership, employee.branch_id):
        raise HTTPException(404, "Employee not found")
    start_dt=datetime.combine(payload.start_date,time.min,tzinfo=timezone.utc)
    end_dt=datetime.combine(payload.end_date,time.max,tzinfo=timezone.utc)
    overlap=db.query(HRLeaveRequest).filter(HRLeaveRequest.organization_id==membership.organization_id,
        HRLeaveRequest.employee_id==employee.id,HRLeaveRequest.status.in_(("pending","approved")),
        HRLeaveRequest.start_date<=end_dt,HRLeaveRequest.end_date>=start_dt).first()
    if overlap: raise HTTPException(409,"This leave request overlaps an existing pending or approved request")
    row = HRLeaveRequest(organization_id=membership.organization_id, branch_id=employee.branch_id,
        employee_id=employee.id, leave_type=payload.leave_type,
        start_date=start_dt,
        end_date=end_dt,
        days=payload.days, reason=payload.reason, requested_by=user.id)
    db.add(row); db.flush()
    audit(db, user, membership.organization_id, "hr.leave.requested", "hr_leave_request", row.id)
    db.commit(); db.refresh(row)
    return {"id": row.id, "employee_id": row.employee_id, "leave_type": row.leave_type,
            "start_date": payload.start_date.isoformat(), "end_date": payload.end_date.isoformat(),
            "days": str(row.days), "status": row.status}


@router.get("/hr/leave-requests")
def list_leave_requests(status: str | None=None, membership=Depends(active_membership), db: Session=Depends(get_db)):
    require_permission(membership, "read")
    require_hr_read(membership)
    q = db.query(HRLeaveRequest).filter_by(organization_id=membership.organization_id)
    q = scoped(q, HRLeaveRequest, membership)
    if status:
        if status not in {"pending", "approved", "rejected"}: raise HTTPException(422, "Invalid leave status")
        q = q.filter(HRLeaveRequest.status == status)
    return [{"id":x.id,"employee_id":x.employee_id,"leave_type":x.leave_type,
        "start_date":x.start_date.date().isoformat(),"end_date":x.end_date.date().isoformat(),
        "days":str(x.days),"reason":x.reason,"status":x.status,"decision_note":x.decision_note}
        for x in q.order_by(HRLeaveRequest.created_at.desc()).limit(500).all()]


@router.post("/hr/leave-requests/{request_id}/decision")
def decide_leave(request_id: int, payload: LeaveDecisionIn, membership=Depends(active_membership),
                 user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_hr_write(membership)
    candidate = db.query(HRLeaveRequest).filter_by(
        id=request_id, organization_id=membership.organization_id
    ).first()
    if not candidate or not can_access_branch(membership, candidate.branch_id):
        raise HTTPException(404, "Leave request not found")
    # Payroll snapshot, leave accrual and leave approval all lock employee
    # before dependent rows to keep one global lock order and avoid deadlocks.
    employee = db.query(HREmployee).filter_by(
        id=candidate.employee_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not employee or employee.branch_id != candidate.branch_id:
        raise HTTPException(409, "Leave employee branch no longer matches the request")
    row = db.query(HRLeaveRequest).filter_by(
        id=request_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row or row.employee_id != employee.id or row.branch_id != employee.branch_id:
        raise HTTPException(409, "Leave request employee or branch changed during approval")
    if row.status != "pending": raise HTTPException(409, "Leave request has already been decided")
    if payload.decision=="approved" and db.query(HRLeaveRequest).filter(HRLeaveRequest.organization_id==membership.organization_id,
        HRLeaveRequest.employee_id==row.employee_id,HRLeaveRequest.id!=row.id,HRLeaveRequest.status=="approved",
        HRLeaveRequest.start_date<=row.end_date,HRLeaveRequest.end_date>=row.start_date).first():
        raise HTTPException(409,"Another approved leave request overlaps this period")
    if row.requested_by == user.id: raise HTTPException(409, "A requester cannot approve their own leave request")
    if payload.decision == "approved" and row.leave_type != "unpaid":
        policy = db.query(HRLeavePolicy).filter(
            HRLeavePolicy.organization_id == membership.organization_id,
            HRLeavePolicy.leave_type == row.leave_type,
            HRLeavePolicy.status == "approved",
            HRLeavePolicy.effective_from <= row.start_date.date(),
            or_(HRLeavePolicy.effective_to.is_(None), HRLeavePolicy.effective_to >= row.end_date.date()),
            or_(HRLeavePolicy.branch_id == employee.branch_id, HRLeavePolicy.branch_id.is_(None)),
        ).order_by(HRLeavePolicy.branch_id.is_(None).asc(), HRLeavePolicy.effective_from.desc()).with_for_update().first()
        if not policy:
            raise HTTPException(409, "An approved effective leave policy is required before paid leave can be approved")
        balance = dec(db.query(func.coalesce(func.sum(HRLeaveLedgerEntry.days_delta), 0)).filter(
            HRLeaveLedgerEntry.organization_id == membership.organization_id,
            HRLeaveLedgerEntry.employee_id == employee.id,
            HRLeaveLedgerEntry.leave_type == row.leave_type,
            HRLeaveLedgerEntry.effective_date <= row.start_date.date(),
        ).scalar() or 0)
        if not policy.allow_negative_balance and balance < dec(row.days):
            raise HTTPException(409, "Insufficient accrued leave balance for this approval")
        db.add(HRLeaveLedgerEntry(
            organization_id=membership.organization_id, branch_id=employee.branch_id,
            employee_id=employee.id, policy_id=policy.id, leave_type=row.leave_type,
            entry_type="leave_debit", days_delta=-dec(row.days),
            effective_date=row.start_date.date(), source_type="leave_request",
            source_id=str(row.id), idempotency_key=f"leave-request:{row.id}",
            created_by=user.id, reason="Approved paid leave consumption",
        ))
    row.status=payload.decision; row.decision_note=payload.note; row.decided_by=user.id; row.decided_at=datetime.now(timezone.utc)
    audit(db,user,membership.organization_id,"hr.leave."+payload.decision,"hr_leave_request",row.id,payload.note)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Leave approval or entitlement consumption was posted concurrently")
    return {"id":row.id,"status":row.status,"decided_by":row.decided_by}


@router.get("/payroll/rule-sets")
def list_rule_sets(membership=Depends(active_membership), db: Session=Depends(get_db)):
    require_permission(membership, "read")
    require_hr_read(membership)
    rows=db.query(PayrollRuleSet).filter_by(organization_id=membership.organization_id).order_by(PayrollRuleSet.version.desc()).all()
    return [{"id":x.id,"version":x.version,"effective_from":x.effective_from.date().isoformat(),
        "effective_to":x.effective_to.date().isoformat() if x.effective_to else None,
        "currency":x.currency,"status":x.status,"source_evidence":x.source_evidence,
        "approved_by":x.approved_by,"approved_at":x.approved_at.isoformat() if x.approved_at else None} for x in rows]


@router.post("/payroll/rule-sets", status_code=201)
def create_rule_set(payload: RuleSetIn, membership=Depends(active_membership),
                    user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_payroll_action(membership,"prepare")
    db.query(Organization.id).filter_by(id=membership.organization_id).with_for_update().first()
    version=(db.query(PayrollRuleSet.version).filter_by(organization_id=membership.organization_id)
             .order_by(PayrollRuleSet.version.desc()).first())
    rules={"paye_bands":[{k:str(v) if v is not None else None for k,v in b.items()} for b in payload.paye_bands],
        "personal_relief":str(payload.personal_relief),"pension_tax_deductible_limit":str(payload.pension_tax_deductible_limit),
        "nssf_tiers":[{k:str(v) for k,v in t.items()} for t in payload.nssf_tiers],
        "shif_rate":str(payload.shif_rate),"shif_minimum":str(payload.shif_minimum),"housing_levy_employee_rate":str(payload.housing_levy_employee_rate),
        "housing_levy_employer_rate":str(payload.housing_levy_employer_rate),
        "insurance_relief_rate":str(payload.insurance_relief_rate),
        "insurance_relief_monthly_limit":str(payload.insurance_relief_monthly_limit),
        "mortgage_interest_monthly_limit":str(payload.mortgage_interest_monthly_limit),
        "post_retirement_medical_monthly_limit":str(payload.post_retirement_medical_monthly_limit)}
    row=PayrollRuleSet(organization_id=membership.organization_id,version=(version[0] if version else 0)+1,
        effective_from=datetime.combine(payload.effective_from,time.min,tzinfo=timezone.utc),
        effective_to=datetime.combine(payload.effective_to,time.max,tzinfo=timezone.utc) if payload.effective_to else None,
        currency=payload.currency,rules=rules,source_evidence=payload.source_evidence,status="draft",created_by=user.id)
    db.add(row); db.flush(); audit(db,user,membership.organization_id,"payroll.rules.created","payroll_rule_set",row.id)
    db.commit(); db.refresh(row)
    return {"id":row.id,"version":row.version,"status":row.status}


@router.post("/payroll/rule-sets/{rule_set_id}/submit")
def submit_rule_set(rule_set_id:int,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_payroll_action(membership,"prepare")
    row=db.query(PayrollRuleSet).filter_by(id=rule_set_id,organization_id=membership.organization_id).first()
    if not row: raise HTTPException(404,"Payroll rule set not found")
    if row.status!="draft": raise HTTPException(409,"Only draft rule sets can be submitted")
    row.status="pending_approval"; row.submitted_by=user.id
    audit(db,user,membership.organization_id,"payroll.rules.submitted","payroll_rule_set",row.id)
    db.commit()
    return {"id":row.id,"status":row.status}


@router.post("/payroll/rule-sets/{rule_set_id}/approve")
def approve_rule_set(rule_set_id:int,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_payroll_action(membership,"approve")
    db.query(Organization.id).filter_by(id=membership.organization_id).with_for_update().first()
    row=db.query(PayrollRuleSet).filter_by(id=rule_set_id,organization_id=membership.organization_id).with_for_update().first()
    if not row: raise HTTPException(404,"Payroll rule set not found")
    if row.status!="pending_approval": raise HTTPException(409,"Rule set is not awaiting approval")
    assert_approval_actor(membership, user.id, row.created_by, row.submitted_by, "rule set")
    row_end = row.effective_to or datetime.max.replace(tzinfo=timezone.utc)
    if db.query(PayrollRuleSet).filter(PayrollRuleSet.organization_id==membership.organization_id,
        PayrollRuleSet.status=="active", PayrollRuleSet.effective_from<=row_end,
        or_(PayrollRuleSet.effective_to.is_(None), PayrollRuleSet.effective_to>=row.effective_from)).first():
        raise HTTPException(409,"An active statutory rule set already overlaps this effective date")
    row.status="active"; row.approved_by=user.id; row.approved_at=datetime.now(timezone.utc)
    audit(db,user,membership.organization_id,"payroll.rules.activated","payroll_rule_set",row.id,
          "Activation requires independent review of official source evidence")
    db.commit()
    return {"id":row.id,"version":row.version,"status":row.status,"approved_at":row.approved_at.isoformat()}


def _run_out(row):
    return {"id":row.id,"branch_id":row.branch_id,"rule_set_id":row.rule_set_id,
        "period_start":row.period_start.date().isoformat(),"period_end":row.period_end.date().isoformat(),
        "status":row.status,"currency":row.currency,"employee_count":row.employee_count,
        "gross_total":str(row.gross_total),"deductions_total":str(row.deductions_total),
        "net_total":str(row.net_total),"employer_cost_total":str(row.employer_cost_total),
        "payment_reference":row.payment_reference}


@router.get("/payroll/runs")
def list_payroll_runs(membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    require_hr_read(membership)
    q=db.query(PayrollRun).filter_by(organization_id=membership.organization_id)
    q=scoped(q,PayrollRun,membership)
    rows=q.order_by(PayrollRun.id.desc()).limit(200).all()
    links=db.query(PayrollAccountingLink).filter(
        PayrollAccountingLink.organization_id==membership.organization_id,
        PayrollAccountingLink.payroll_run_id.in_([x.id for x in rows] or [-1])
    ).all()
    by_run={x.payroll_run_id:x for x in links}
    result=[]
    for row in rows:
        item=_run_out(row); link=by_run.get(row.id)
        item.update({"accounting_journal_id":link.journal_id if link else None,
                     "settlement_journal_id":link.settlement_journal_id if link else None,
                     "reversal_journal_id":link.reversal_journal_id if link else None})
        result.append(item)
    return result


def _assert_employee_payroll_readiness(db, organization_id: int, employee):
    """Gate payroll for employees whose OneCore onboarding workflow is present."""
    from app.core.hr_workforce_models import HRWorkforceRecord, HREmployeeOnboardingDocument, HROnboardingTask
    if employee.employment_status not in {"active", "on_probation", "on_leave"}:
        return
    onboarding = db.query(HRWorkforceRecord).filter_by(
        organization_id=organization_id, employee_id=employee.id, record_type="onboarding"
    ).first()
    # Existing legacy employees without an onboarding workflow retain their
    # established payroll path; every employee onboarded through this workflow
    # must satisfy the complete readiness contract.
    if not onboarding:
        return
    state = onboarding.payload or {}
    required_types = {"national_id", "kra_pin_certificate", "sha_certificate", "nssf_certificate"}
    rows = db.query(HREmployeeOnboardingDocument).filter_by(
        organization_id=organization_id, employee_id=employee.id
    ).order_by(HREmployeeOnboardingDocument.created_at.desc(), HREmployeeOnboardingDocument.id.desc()).all()
    latest = {}
    for row in rows:
        latest.setdefault(row.document_type, row)
    missing_documents = sorted(kind for kind in required_types
                               if not latest.get(kind) or latest[kind].status != "approved")
    tasks = db.query(HROnboardingTask).filter_by(
        organization_id=organization_id, employee_id=employee.id, required=True
    ).all()
    blockers = []
    if not state.get("employee_profile_encrypted"):
        blockers.append("personal_profile")
    if missing_documents:
        blockers.append("approved_documents:" + ",".join(missing_documents))
    if state.get("bank_verification_status") != "verified":
        blockers.append("verified_bank_details")
    if not tasks or any(task.status != "completed" for task in tasks):
        blockers.append("required_onboarding_tasks")
    if blockers:
        raise HTTPException(409, {
            "message": "Payroll cannot be prepared until employee onboarding is payroll-ready",
            "employee_id": employee.id, "employee_number": employee.employee_number,
            "blockers": blockers,
        })


@router.post("/payroll/runs",status_code=201)
def create_payroll_run(payload:PayrollRunIn,membership=Depends(active_membership),
                       user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_payroll_action(membership,"prepare")
    db.query(Organization.id).filter_by(id=membership.organization_id).with_for_update().first()
    branch_or_404(db,membership,payload.branch_id)
    if payload.branch_id is None and branch_scope_ids(membership) is not None:
        raise HTTPException(422,"Select a branch for payroll when your membership has a restricted branch scope")
    existing=db.query(PayrollRun).filter_by(organization_id=membership.organization_id,
        idempotency_key=payload.idempotency_key).first()
    if existing:
        if existing.created_by!=user.id: raise HTTPException(409,"Idempotency key already belongs to another payroll request")
        existing_mode = (existing.calculation_snapshot or {}).get("selection_mode", "selected")
        same_request=(existing.branch_id==payload.branch_id and existing.period_start.date()==payload.period_start and
            existing.period_end.date()==payload.period_end and
            existing_mode == ("all_eligible" if payload.all_eligible else "selected") and
            (payload.all_eligible or sorted(x["employee_id"] for x in existing.calculation_snapshot.get("items",[]))==sorted(payload.employee_ids)))
        if not same_request: raise HTTPException(409,"Idempotency key was already used with a different payroll request")
        return _run_out(existing)
    duplicate_period=db.query(PayrollRun).filter_by(organization_id=membership.organization_id,
        branch_id=payload.branch_id,period_start=datetime.combine(payload.period_start,time.min,tzinfo=timezone.utc),
        period_end=datetime.combine(payload.period_end,time.max,tzinfo=timezone.utc)).filter(PayrollRun.status!="cancelled").first()
    if duplicate_period: raise HTTPException(409,"A payroll run already exists for this branch and monthly period")
    start=datetime.combine(payload.period_start,time.min,tzinfo=timezone.utc)
    end=datetime.combine(payload.period_end,time.max,tzinfo=timezone.utc)
    rules=db.query(PayrollRuleSet).filter(PayrollRuleSet.organization_id==membership.organization_id,
        PayrollRuleSet.status=="active",PayrollRuleSet.effective_from<=start,
        ((PayrollRuleSet.effective_to.is_(None))|(PayrollRuleSet.effective_to>=end))).order_by(PayrollRuleSet.version.desc()).first()
    if not rules: raise HTTPException(409,"No approved statutory rule set covers the complete payroll period")
    _assert_complete_statutory_rules(rules.rules or {}, rules.source_evidence or [])
    q=db.query(HREmployee).filter(HREmployee.organization_id==membership.organization_id,
        or_(
            and_(
                HREmployee.employment_status.in_(("active", "on_probation", "on_leave")),
                or_(
                    HREmployee.planned_termination_date.is_(None),
                    HREmployee.planned_termination_date >= start,
                ),
            ),
            and_(
                HREmployee.employment_status.in_(("resigned", "retired", "terminated")),
                HREmployee.termination_date >= start,
            ),
        ),
        HREmployee.hire_date<=end,HREmployee.currency==rules.currency)
    if payload.branch_id is not None:q=q.filter(HREmployee.branch_id==payload.branch_id)
    if not payload.all_eligible:
        q=q.filter(HREmployee.id.in_(payload.employee_ids))
    employees=q.order_by(HREmployee.employee_number).with_for_update().all()
    if not employees:
        raise HTTPException(409, "No eligible employees were found for this payroll period, branch and currency")
    if len(employees) > 2000:
        raise HTTPException(409, "This payroll exceeds the 2,000 employee batch limit; split it by branch")
    if not payload.all_eligible and len(employees)!=len(payload.employee_ids):
        raise HTTPException(404,"One or more active employees were not found in this tenant, branch or currency")
    if any(not can_access_branch(membership,x.branch_id) for x in employees): raise HTTPException(404,"Employee not found")
    for employee in employees:
        _assert_employee_payroll_readiness(db, membership.organization_id, employee)
    snapshots=[]
    adjustments_by_employee = {}
    for employee in employees:
        attendance_rows = db.query(HRAttendanceRecord).filter(
            HRAttendanceRecord.organization_id == membership.organization_id,
            HRAttendanceRecord.employee_id == employee.id,
            HRAttendanceRecord.status == "approved",
            HRAttendanceRecord.work_date >= start,
            HRAttendanceRecord.work_date <= end,
        ).order_by(HRAttendanceRecord.id).with_for_update().all()
        overtime_minutes = sum(x.overtime_minutes for x in attendance_rows)
        unpaid_rows = db.query(HRLeaveRequest).filter(
            HRLeaveRequest.organization_id == membership.organization_id,
            HRLeaveRequest.employee_id == employee.id,
            HRLeaveRequest.status == "approved",
            HRLeaveRequest.leave_type == "unpaid",
            HRLeaveRequest.start_date <= end,
            HRLeaveRequest.end_date >= start,
        ).order_by(HRLeaveRequest.id).with_for_update().all()
        unpaid_days = ZERO
        for leave in unpaid_rows:
            leave_start = leave.start_date.date()
            leave_end = leave.end_date.date()
            overlap_start = max(payload.period_start, leave_start)
            overlap_end = min(payload.period_end, leave_end)
            overlap_days = max(0, (overlap_end - overlap_start).days + 1)
            leave_calendar_days = (leave_end - leave_start).days + 1
            if overlap_days and leave_calendar_days:
                unpaid_days += dec(leave.days) * Decimal(overlap_days) / Decimal(leave_calendar_days)
        paid_leave_rows = db.query(HRLeaveRequest).filter(
            HRLeaveRequest.organization_id == membership.organization_id,
            HRLeaveRequest.employee_id == employee.id,
            HRLeaveRequest.status == "approved",
            HRLeaveRequest.leave_type != "unpaid",
            HRLeaveRequest.start_date <= end,
            HRLeaveRequest.end_date >= start,
        ).order_by(HRLeaveRequest.id).with_for_update().all()
        paid_leave_days = ZERO
        paid_leave_request_ids = []
        for leave in paid_leave_rows:
            leave_start, leave_end = leave.start_date.date(), leave.end_date.date()
            overlap_start, overlap_end = max(payload.period_start, leave_start), min(payload.period_end, leave_end)
            overlap_days = max(0, (overlap_end - overlap_start).days + 1)
            leave_calendar_days = (leave_end - leave_start).days + 1
            if not overlap_days or not leave_calendar_days:
                continue
            ledger_entry = db.query(HRLeaveLedgerEntry).filter_by(
                organization_id=membership.organization_id, source_type="leave_request",
                source_id=str(leave.id), employee_id=employee.id,
            ).first()
            if not ledger_entry:
                raise HTTPException(409, f"Approved paid leave request {leave.id} has no matching entitlement-ledger debit")
            paid_leave_days += dec(leave.days) * Decimal(overlap_days) / Decimal(leave_calendar_days)
            paid_leave_request_ids.append(leave.id)
        opening_leave_balances = {}
        closing_leave_balances = {}
        for leave_type in ("annual", "sick", "maternity", "paternity", "compassionate", "other"):
            opening = dec(db.query(func.coalesce(func.sum(HRLeaveLedgerEntry.days_delta), 0)).filter(
                HRLeaveLedgerEntry.organization_id == membership.organization_id,
                HRLeaveLedgerEntry.employee_id == employee.id,
                HRLeaveLedgerEntry.leave_type == leave_type,
                HRLeaveLedgerEntry.effective_date < payload.period_start,
            ).scalar() or 0)
            closing = dec(db.query(func.coalesce(func.sum(HRLeaveLedgerEntry.days_delta), 0)).filter(
                HRLeaveLedgerEntry.organization_id == membership.organization_id,
                HRLeaveLedgerEntry.employee_id == employee.id,
                HRLeaveLedgerEntry.leave_type == leave_type,
                HRLeaveLedgerEntry.effective_date <= payload.period_end,
            ).scalar() or 0)
            if opening or closing:
                opening_leave_balances[leave_type] = str(rounded(opening))
                closing_leave_balances[leave_type] = str(rounded(closing))
        adjustments = db.query(PayrollAdjustment).filter(
            PayrollAdjustment.organization_id == membership.organization_id,
            PayrollAdjustment.employee_id == employee.id,
            PayrollAdjustment.status == "approved",
            PayrollAdjustment.payroll_run_id.is_(None),
            PayrollAdjustment.effective_date >= payload.period_start,
            PayrollAdjustment.effective_date <= payload.period_end,
        ).order_by(PayrollAdjustment.id).with_for_update().all()
        adjustments_by_employee[employee.id] = adjustments
        one_off_earnings = sum((dec(x.amount) for x in adjustments if x.adjustment_type == "earning"), ZERO)
        one_off_deductions = sum((dec(x.amount) for x in adjustments if x.adjustment_type == "deduction"), ZERO)
        adjustment_snapshot = [{
            "id": x.id, "type": x.adjustment_type, "amount": str(x.amount),
            "effective_date": x.effective_date.isoformat(), "description": x.description,
            "reason": x.reason,
        } for x in adjustments]
        item = _calculate(employee, rules.rules, payload.period_start, payload.period_end,
                          overtime_minutes=overtime_minutes, unpaid_leave_days=unpaid_days,
                          one_off_earnings=one_off_earnings, one_off_deductions=one_off_deductions,
                          one_off_items=adjustment_snapshot)
        item["attendance_records_count"] = len(attendance_rows)
        item["paid_leave_days"] = str(rounded(paid_leave_days))
        item["paid_leave_request_ids"] = paid_leave_request_ids
        item["leave_balance_opening"] = opening_leave_balances
        item["leave_balance_closing"] = closing_leave_balances
        item["leave_balance_effective_date"] = payload.period_end.isoformat()
        item["rule_set_id"] = rules.id
        snapshots.append(item)
    gross=sum((dec(x["gross_pay"]) for x in snapshots),ZERO)
    deductions=sum((dec(x["total_deductions"]) for x in snapshots),ZERO)
    net=sum((dec(x["net_pay"]) for x in snapshots),ZERO)
    employer=sum((dec(x["gross_pay"])+dec(x["nssf_employer"])+dec(x["housing_levy_employer"]) for x in snapshots),ZERO)
    row=PayrollRun(organization_id=membership.organization_id,branch_id=payload.branch_id,rule_set_id=rules.id,
        period_start=start,period_end=end,status="draft",currency=rules.currency,employee_count=len(snapshots),
        gross_total=rounded(gross),deductions_total=rounded(deductions),net_total=rounded(net),
        employer_cost_total=rounded(employer),idempotency_key=payload.idempotency_key,
        calculation_snapshot={"rule_set_id":rules.id,"rule_version":rules.version,
                              "selection_mode":"all_eligible" if payload.all_eligible else "selected",
                              "items":snapshots},
        created_by=user.id)
    db.add(row)
    try:
        db.flush()
        for adjustment_rows in adjustments_by_employee.values():
            for adjustment in adjustment_rows:
                adjustment.status = "applied"
                adjustment.payroll_run_id = row.id
                audit(db, user, membership.organization_id, "payroll.adjustment.applied",
                      "payroll_adjustment", adjustment.id, f"Applied to payroll run {row.id}")
        for item in snapshots:
            db.add(PayrollPayslip(organization_id=membership.organization_id,payroll_run_id=row.id,
                employee_id=item["employee_id"],employee_number=item["employee_number"],employee_name=item["employee_name"],
                currency=rules.currency,gross_pay=dec(item["gross_pay"]),taxable_pay=dec(item["taxable_pay"]),
                paye=dec(item["paye"]),nssf_employee=dec(item["nssf_employee"]),shif_employee=dec(item["shif_employee"]),
                housing_levy_employee=dec(item["housing_levy_employee"]),pension_employee=dec(item["pension_employee"]),
                total_deductions=dec(item["total_deductions"]),net_pay=dec(item["net_pay"]),
                nssf_employer=dec(item["nssf_employer"]),housing_levy_employer=dec(item["housing_levy_employer"]),
                snapshot=item))
        audit(db,user,membership.organization_id,"payroll.run.calculated","payroll_run",row.id,
              f"Rule set version {rules.version}; immutable calculation snapshot created")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"Payroll idempotency conflict or duplicate employee payslip")
    db.refresh(row)
    return _run_out(row)


@router.post("/payroll/runs/{run_id}/submit")
def submit_payroll_run(run_id:int,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_payroll_action(membership,"prepare")
    row=db.query(PayrollRun).filter_by(id=run_id,organization_id=membership.organization_id).with_for_update().first()
    if not row or not can_access_branch(membership,row.branch_id): raise HTTPException(404,"Payroll run not found")
    if row.status!="draft": raise HTTPException(409,"Only draft payroll runs can be submitted")
    if row.created_by==user.id: pass
    row.status="pending_approval"; row.submitted_by=user.id
    audit(db,user,membership.organization_id,"payroll.run.submitted","payroll_run",row.id)
    db.commit()
    return _run_out(row)


@router.post("/payroll/runs/{run_id}/approve")
def approve_payroll_run(run_id:int,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_payroll_action(membership,"approve")
    row=db.query(PayrollRun).filter_by(id=run_id,organization_id=membership.organization_id).with_for_update().first()
    if not row or not can_access_branch(membership,row.branch_id): raise HTTPException(404,"Payroll run not found")
    if row.status!="pending_approval": raise HTTPException(409,"Payroll run is not awaiting approval")
    assert_approval_actor(membership, user.id, row.created_by, row.submitted_by, "payroll run")
    row.status="approved"; row.approved_by=user.id; row.approved_at=datetime.now(timezone.utc)
    audit(db,user,membership.organization_id,"payroll.run.approved","payroll_run",row.id,
          "Approved immutable payroll calculation snapshot")
    db.commit()
    return _run_out(row)


@router.post("/payroll/runs/{run_id}/mark-paid")
def mark_payroll_paid(run_id:int,payload:PaidIn,membership=Depends(active_membership),
                      user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_payroll_action(membership,"pay")
    row=db.query(PayrollRun).filter_by(
        id=run_id,organization_id=membership.organization_id
    ).first()
    if not row or not can_access_branch(membership,row.branch_id):
        raise HTTPException(404,"Payroll run not found")
    raise HTTPException(
        409,
        "A payment reference alone is not proof of settlement. Submit an approved payment batch and reconcile an imported bank statement before payroll can be marked paid.",
    )

@router.get("/payroll/runs/{run_id}/payslips")
def list_payslips(run_id:int,membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    require_hr_read(membership)
    run=db.query(PayrollRun).filter_by(id=run_id,organization_id=membership.organization_id).first()
    if not run or not can_access_branch(membership,run.branch_id): raise HTTPException(404,"Payroll run not found")
    rows=_payslips_for_authorized_branch_scope(db, membership, run).all()
    return [{"id":x.id,"employee_id":x.employee_id,"employee_number":x.employee_number,
        "employee_name":x.employee_name,"currency":x.currency,"gross_pay":str(x.gross_pay),
        "taxable_pay":str(x.taxable_pay),"paye":str(x.paye),"nssf_employee":str(x.nssf_employee),
        "shif_employee":str(x.shif_employee),"housing_levy_employee":str(x.housing_levy_employee),
        "pension_employee":str(x.pension_employee),"total_deductions":str(x.total_deductions),
        "net_pay":str(x.net_pay),"nssf_employer":str(x.nssf_employer),
        "housing_levy_employer":str(x.housing_levy_employer),"snapshot":x.snapshot} for x in rows]



def _payslips_for_authorized_branch_scope(db, membership, run):
    """Load payslips only for employees visible in the active payroll branch scope."""
    query = db.query(PayrollPayslip).join(
        HREmployee, HREmployee.id == PayrollPayslip.employee_id,
    ).filter(
        PayrollPayslip.organization_id == membership.organization_id,
        PayrollPayslip.payroll_run_id == run.id,
    )
    if run.branch_id is not None:
        # A branch payroll run contains only employees assigned to that branch.
        query = query.filter(HREmployee.branch_id == run.branch_id)
    else:
        # Organization-wide runs are narrowed to explicitly assigned branches.
        # An empty scope compiles to a false predicate; unassigned employees are
        # not silently included in a branch-scoped export.
        allowed = branch_scope_ids(membership)
        if allowed is not None:
            query = query.filter(HREmployee.branch_id.in_(allowed))
    return query.order_by(PayrollPayslip.employee_number)


@router.get("/payroll/runs/{run_id}/payslips.pdf")
def download_payroll_payslips_pdf(
    run_id: int,
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Return an authenticated, tenant/branch-scoped PDF of an approved payroll snapshot."""
    from io import BytesIO
    from xml.sax.saxutils import escape

    from fastapi import HTTPException
    from fastapi.responses import StreamingResponse
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    require_permission(membership, "read")
    require_hr_read(membership)
    run = db.query(PayrollRun).filter_by(id=run_id, organization_id=membership.organization_id).first()
    if not run or not can_access_branch(membership, run.branch_id):
        raise HTTPException(404, "Payroll run not found")
    if run.status not in {"approved", "paid"}:
        raise HTTPException(409, "Payslips can be downloaded only after payroll approval")
    slips = _payslips_for_authorized_branch_scope(db, membership, run).all()
    if not slips:
        raise HTTPException(404, "No payslips exist for this payroll run")

    org = db.query(Organization).filter_by(id=membership.organization_id).first()
    output = BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"Payroll payslips {run_id}", author=org.name if org else "Organisation",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "OneCorePayslipTitle", parent=styles["Title"], alignment=TA_CENTER,
        fontSize=16, leading=20, spaceAfter=5 * mm,
    )
    muted_style = ParagraphStyle(
        "OneCorePayslipMuted", parent=styles["Normal"],
        textColor=colors.HexColor("#555555"), fontSize=8, leading=10,
    )
    story = []
    period = f"{run.period_start.isoformat()} to {run.period_end.isoformat()}"
    for index, slip in enumerate(slips):
        if index:
            story.append(PageBreak())
        story.extend([
            Paragraph(escape(org.name if org else "Organisation"), title_style),
            Paragraph("CONFIDENTIAL — EMPLOYEE PAYSLIP", styles["Heading2"]),
            Paragraph(f"Pay period: {escape(period)}", muted_style),
            Spacer(1, 5 * mm),
        ])
        snapshot = slip.snapshot if isinstance(slip.snapshot, dict) else {}
        rows = [
            ["Employee number", str(slip.employee_number or "")],
            ["Employee name", str(slip.employee_name or "")],
            ["Currency", str(slip.currency or "")],
            ["Gross pay", str(slip.gross_pay)],
            ["Taxable pay", str(slip.taxable_pay)],
            ["PAYE", str(slip.paye)],
            ["Employee NSSF", str(slip.nssf_employee)],
            ["Employee SHIF", str(slip.shif_employee)],
            ["Employee Housing Levy", str(slip.housing_levy_employee)],
            ["Housing Levy assessment base", str(snapshot.get("housing_levy_base", "Not recorded"))],
            ["Employee pension", str(slip.pension_employee)],
            ["Total deductions", str(slip.total_deductions)],
            ["Net pay", str(slip.net_pay)],
            ["Employer NSSF", str(slip.nssf_employer)],
            ["Employer Housing Levy", str(slip.housing_levy_employer)],
        ]
        table = Table(
            [[Paragraph(escape(label), styles["BodyText"]),
              Paragraph(escape(value), styles["BodyText"])] for label, value in rows],
            colWidths=[68 * mm, 94 * mm],
        )
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ]))
        story.extend([table, Spacer(1, 5 * mm)])
        details = [
            [label, str(snapshot[key])] for label, key in (
                ("Overtime minutes", "overtime_minutes"),
                ("Overtime earnings", "overtime_earnings"),
                ("One-off earnings", "one_off_earnings"),
                ("One-off deductions", "one_off_deductions"),
            ) if key in snapshot
        ]
        if details:
            story.append(Paragraph("Calculation snapshot", styles["Heading3"]))
            detail_table = Table(details, colWidths=[68 * mm, 94 * mm])
            detail_table.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(detail_table)
        story.extend([
            Spacer(1, 8 * mm),
            Paragraph(
                "Generated from the approved payroll calculation snapshot. Keep this document confidential.",
                muted_style,
            ),
        ])

    from app.core.pdf_branding import organization_pdf_page
    page_brand = organization_pdf_page(db, membership.organization_id)
    document.build(story, onFirstPage=page_brand, onLaterPages=page_brand)
    output.seek(0)
    return StreamingResponse(
        output, media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="payslips-run-{run_id}.pdf"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _render_single_payslip_pdf(organization, run, slip, db=None) -> bytes:
    """Render one employee's PDF from the immutable approved payslip snapshot."""
    from io import BytesIO
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    output = BytesIO()
    styles = getSampleStyleSheet()
    title = ParagraphStyle("OneCoreEmployeePayslipTitle", parent=styles["Title"], fontSize=15, leading=18)
    muted = ParagraphStyle("OneCoreEmployeePayslipMuted", parent=styles["Normal"], textColor=colors.HexColor("#555555"), fontSize=8)
    document = SimpleDocTemplate(output, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm,
                                 topMargin=18*mm, bottomMargin=18*mm,
                                 title=f"Payslip {slip.employee_number}", author=organization.name if organization else "Organisation")
    snapshot = slip.snapshot if isinstance(slip.snapshot, dict) else {}
    rows = [
        ("Employee number", slip.employee_number), ("Employee name", slip.employee_name),
        ("Pay period", f"{run.period_start.date().isoformat()} to {run.period_end.date().isoformat()}"),
        ("Currency", slip.currency), ("Gross pay", slip.gross_pay), ("Taxable pay", slip.taxable_pay),
        ("PAYE", slip.paye), ("Employee NSSF", slip.nssf_employee), ("Employee SHIF", slip.shif_employee),
        ("Employee Housing Levy", slip.housing_levy_employee), ("Employee pension", slip.pension_employee),
        ("Total deductions", slip.total_deductions), ("Net pay", slip.net_pay),
        ("Employer NSSF", slip.nssf_employer), ("Employer Housing Levy", slip.housing_levy_employer),
    ]
    story = [
        Paragraph(escape(organization.name if organization else "Organisation"), title),
        Paragraph("CONFIDENTIAL — EMPLOYEE PAYSLIP", styles["Heading2"]),
        Paragraph("Generated from the approved payroll calculation snapshot", muted),
        Spacer(1, 6*mm),
    ]
    table = Table([[Paragraph(escape(str(label)), styles["BodyText"]),
                    Paragraph(escape(str(value if value is not None else "")), styles["BodyText"])]
                   for label, value in rows], colWidths=[68*mm, 94*mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (0,-1), colors.HexColor("#F1F5F9")),
        ("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("LEFTPADDING", (0,0), (-1,-1), 8), ("RIGHTPADDING", (0,0), (-1,-1), 8),
        ("TOPPADDING", (0,0), (-1,-1), 7), ("BOTTOMPADDING", (0,0), (-1,-1), 7),
    ]))
    story.extend([table, Spacer(1, 5*mm)])
    detail_rows = [
        (label, snapshot[key]) for label, key in (
            ("Overtime minutes", "overtime_minutes"), ("Overtime earnings", "overtime_earnings"),
            ("Unpaid leave days", "unpaid_leave_days"), ("Unpaid leave deduction", "unpaid_leave_deduction"),
            ("One-off earnings", "one_off_earnings"), ("One-off deductions", "one_off_deductions"),
        ) if key in snapshot
    ]
    if detail_rows:
        story.append(Paragraph("Calculation details", styles["Heading3"]))
        details = Table([[escape(str(k)), escape(str(v))] for k,v in detail_rows], colWidths=[68*mm,94*mm])
        details.setStyle(TableStyle([("GRID",(0,0),(-1,-1),0.4,colors.HexColor("#CBD5E1")),
                                     ("LEFTPADDING",(0,0),(-1,-1),8),("TOPPADDING",(0,0),(-1,-1),5),
                                     ("BOTTOMPADDING",(0,0),(-1,-1),5)]))
        story.append(details)
    from app.core.pdf_branding import organization_pdf_page
    page_brand = organization_pdf_page(db, organization.id) if db is not None and organization is not None else None
    if page_brand:
        document.build(story, onFirstPage=page_brand, onLaterPages=page_brand)
    else:
        document.build(story)
    return output.getvalue()


def _employee_payslip_email_preference(db, organization_id: int, employee, account):
    """Return only an explicit opt-in to the verified OneCore account email."""
    from app.core.hr_workforce_models import HRWorkforceRecord
    from app.api.hr_workforce import _decrypt_hr_onboarding_profile
    onboarding = db.query(HRWorkforceRecord).filter_by(
        organization_id=organization_id, employee_id=employee.id, record_type="onboarding"
    ).first()
    state = onboarding.payload or {} if onboarding else {}
    encrypted = state.get("bank_details_encrypted", "")
    if not encrypted:
        return False, ""
    details = _decrypt_hr_onboarding_profile(encrypted)
    recipient = str(details.get("payslip_email") or "").strip().lower()
    enabled = bool(details.get("payslip_email_enabled")) and recipient == (account.email or "").strip().lower()
    return enabled, recipient if enabled else ""


def _require_bank_confirmed_payroll_run(db, organization_id: int, run):
    """Require exact matched bank evidence and a posted settlement journal."""
    if run.status != "paid" or not run.paid_at:
        raise HTTPException(409, "Payslip email is held until payroll payment is confirmed")
    items = db.query(PayrollPaymentBatchItem).filter_by(organization_id=organization_id, payroll_run_id=run.id).all()
    if not items:
        raise HTTPException(409, "No payroll payment settlement evidence exists")
    for item in items:
        statement = db.query(PayrollBankStatementLine).filter_by(organization_id=organization_id, batch_item_id=item.id, status="matched").first()
        journal = db.query(AccountingJournal).filter_by(id=item.settlement_journal_id, organization_id=organization_id, status="posted").first() if item.settlement_journal_id else None
        lines = db.query(AccountingJournalLine).filter_by(organization_id=organization_id, journal_id=journal.id).all() if journal else []
        debit = rounded(sum((dec(line.debit) for line in lines), ZERO))
        credit = rounded(sum((dec(line.credit) for line in lines), ZERO))
        expected_reference = "PAYROLL-BATCH-" + str(item.batch_id) + "-RUN-" + str(run.id)
        if not (item.status == "paid" and item.paid_at and item.payment_reference
                and item.amount == run.net_total and item.currency == run.currency
                and item.branch_id == run.branch_id and statement and statement.matched_by and statement.matched_at
                and statement.reference == item.payment_reference and statement.amount == item.amount
                and statement.currency == item.currency and journal and journal.branch_id == run.branch_id
                and journal.reference == expected_reference and lines
                and all(line.branch_id == run.branch_id for line in lines)
                and debit == credit == rounded(item.amount)):
            raise HTTPException(409, "Payslip email requires exact matched bank evidence and a posted settlement journal")


def _employee_payslip_account(db, organization_id: int, slip):
    employee = db.query(HREmployee).filter_by(
        id=slip.employee_id, organization_id=organization_id
    ).first()
    if not employee or not (employee.email or "").strip():
        return None, "employee_email_missing"
    email = employee.email.strip().lower()
    account = db.query(User).filter(func.lower(User.email) == email, User.is_active.is_(True)).first()
    if not account:
        return None, "no_active_employee_account"
    employee_membership = db.query(Membership).filter_by(
        user_id=account.id, organization_id=organization_id, is_active=True
    ).first()
    if not employee_membership:
        return None, "no_active_organization_membership"
    preferences = employee_membership.notification_preferences or {}
    if preferences.get("email") is False:
        return None, "email_notifications_disabled"
    return (employee, account), None


@router.post("/payroll/runs/{run_id}/payslips/send")
def send_payroll_payslips(
    run_id: int,
    membership=Depends(active_membership),
    user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    """Queue encrypted payslips only after reconciled bank payment and employee opt-in."""
    require_payroll_action(membership, "prepare")
    run = db.query(PayrollRun).filter_by(id=run_id, organization_id=membership.organization_id).first()
    if not run or not can_access_branch(membership, run.branch_id):
        raise HTTPException(404, "Payroll run not found")
    _require_bank_confirmed_payroll_run(db, membership.organization_id, run)
    slips = _payslips_for_authorized_branch_scope(db, membership, run).all()
    if not slips:
        raise HTTPException(404, "No payslips exist for this payroll run")
    organization = db.query(Organization).filter_by(id=membership.organization_id).first()
    deliveries, skipped, queued, existing_count = [], [], 0, 0
    try:
        for slip in slips:
            linked, reason = _employee_payslip_account(db, membership.organization_id, slip)
            if reason:
                skipped.append({"payslip_id": slip.id, "employee_number": slip.employee_number, "reason": reason})
                continue
            employee, account = linked
            email_enabled, recipient = _employee_payslip_email_preference(db, membership.organization_id, employee, account)
            if not email_enabled:
                skipped.append({"payslip_id": slip.id, "employee_number": slip.employee_number, "reason": "employee_payslip_email_opt_in_missing"})
                continue
            event_key = payroll_payslip_event_key(membership.organization_id, run.id, slip.id, 0)
            existing = db.query(IdentityEmailDelivery).filter_by(
                user_id=account.id, purpose="payroll_payslip", event_key=event_key
            ).first()
            if existing:
                existing_count += 1
                existing_status = "accepted_by_provider" if existing.status == "delivered" else existing.status
                deliveries.append({"payslip_id": slip.id, "employee_name": slip.employee_name,
                                   "email": account.email, "status": existing_status, "delivery_id": existing.id})
                continue
            pdf = _render_single_payslip_pdf(organization, run, slip, db)
            delivery = queue_payroll_payslip_email(
                db, user_id=account.id, email=recipient, employee_name=slip.employee_name,
                organization_name=organization.name if organization else "your organisation",
                period_start=run.period_start.date().isoformat(), period_end=run.period_end.date().isoformat(),
                organization_id=membership.organization_id, run_id=run.id, payslip_id=slip.id,
                pdf_base64=base64.b64encode(pdf).decode("ascii"), attempt=0,
            )
            queued += 1
            deliveries.append({"payslip_id": slip.id, "employee_name": slip.employee_name,
                               "email": account.email, "status": "queued", "delivery_id": delivery.id})
        audit(db, user, membership.organization_id, "payroll.payslips.email_queued",
              "payroll_run", run.id,
              f"Queued {queued} payslip emails; {existing_count} already had an email event; {len(skipped)} skipped")
        db.commit()
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503, "Payslip email delivery is not configured. Check the transactional email provider and encryption settings.") from exc
    except Exception:
        db.rollback()
        raise
    return {"payroll_run_id": run.id, "total_payslips": len(slips), "queued": queued,
            "already_queued": existing_count, "skipped": skipped, "deliveries": deliveries,
            "delivery_note": "Queued emails are processed by the existing email worker. Provider acceptance is not proof of inbox delivery."}


@router.get("/payroll/runs/{run_id}/payslips/email-status")
def payroll_payslip_email_status(
    run_id: int, membership=Depends(active_membership), db: Session=Depends(get_db)
):
    require_permission(membership, "read")
    require_payroll_action(membership, "prepare")
    run = db.query(PayrollRun).filter_by(id=run_id, organization_id=membership.organization_id).first()
    if not run or not can_access_branch(membership, run.branch_id):
        raise HTTPException(404, "Payroll run not found")
    prefix = f"payroll_payslip:{run.id:016x}"
    rows = db.query(IdentityEmailDelivery).filter(
        IdentityEmailDelivery.purpose == "payroll_payslip",
        IdentityEmailDelivery.event_key.like(prefix + "%"),
    ).order_by(IdentityEmailDelivery.updated_at.desc(), IdentityEmailDelivery.id.desc()).all()
    latest = {}
    for row in rows:
        suffix = row.event_key.split(":", 1)[1]
        try:
            payslip_id = int(suffix[16:32], 16)
        except (ValueError, IndexError):
            continue
        latest.setdefault(payslip_id, row)
    slips = {x.id: x for x in _payslips_for_authorized_branch_scope(db, membership, run).all()}
    result = []
    for payslip_id, slip in slips.items():
        row = latest.get(payslip_id)
        if row:
            delivery_status = row.provider_delivery_status or ("accepted" if row.status == "delivered" else row.status)
            result.append({"payslip_id": payslip_id, "employee_name": slip.employee_name,
                           "employee_number": slip.employee_number, "status": delivery_status,
                           "attempts": row.attempts, "last_error": row.last_error,
                           "updated_at": row.updated_at.isoformat() if row.updated_at else None})
        else:
            _linked, reason = _employee_payslip_account(db, membership.organization_id, slip)
            result.append({"payslip_id": payslip_id, "employee_name": slip.employee_name,
                           "employee_number": slip.employee_number,
                           "status": reason or "not_sent", "attempts": 0, "last_error": ""})
    return {"payroll_run_id": run.id, "deliveries": result}


@router.post("/payroll/runs/{run_id}/payslips/retry-email")
def retry_payroll_payslip_email(
    run_id: int, payload: PayslipEmailRetryIn, membership=Depends(active_membership),
    user: User=Depends(current_user), db: Session=Depends(get_db),
):
    require_payroll_action(membership, "prepare")
    run = db.query(PayrollRun).filter_by(id=run_id, organization_id=membership.organization_id).first()
    if not run or not can_access_branch(membership, run.branch_id):
        raise HTTPException(404, "Payroll run not found")
    _require_bank_confirmed_payroll_run(db, membership.organization_id, run)
    slip = _payslips_for_authorized_branch_scope(db, membership, run).filter(
        PayrollPayslip.id == payload.payslip_id
    ).first()
    if not slip:
        raise HTTPException(404, "Payslip not found")
    linked, reason = _employee_payslip_account(db, membership.organization_id, slip)
    if reason:
        raise HTTPException(409, f"Payslip cannot be emailed: {reason}")
    employee, account = linked
    email_enabled, recipient = _employee_payslip_email_preference(db, membership.organization_id, employee, account)
    if not email_enabled:
        raise HTTPException(409, "Employee has not opted in to payslip email delivery")
    prefix = f"payroll_payslip:{run.id:016x}{slip.id:016x}"
    previous = db.query(IdentityEmailDelivery).filter(
        IdentityEmailDelivery.user_id == account.id,
        IdentityEmailDelivery.purpose == "payroll_payslip",
        IdentityEmailDelivery.event_key.like(prefix + "%"),
    ).order_by(IdentityEmailDelivery.updated_at.desc(), IdentityEmailDelivery.id.desc()).first()
    if not previous or previous.status != "failed":
        raise HTTPException(409, "Only a failed payslip email can be retried")
    attempt = db.query(IdentityEmailDelivery).filter(
        IdentityEmailDelivery.user_id == account.id,
        IdentityEmailDelivery.purpose == "payroll_payslip",
        IdentityEmailDelivery.event_key.like(prefix + "%"),
    ).count()
    organization = db.query(Organization).filter_by(id=membership.organization_id).first()
    try:
        pdf = _render_single_payslip_pdf(organization, run, slip)
        queued = queue_payroll_payslip_email(
            db, user_id=account.id, email=recipient, employee_name=slip.employee_name,
            organization_name=organization.name if organization else "your organisation",
            period_start=run.period_start.date().isoformat(), period_end=run.period_end.date().isoformat(),
            organization_id=membership.organization_id, run_id=run.id, payslip_id=slip.id,
            pdf_base64=base64.b64encode(pdf).decode("ascii"), attempt=attempt,
        )
        audit(db, user, membership.organization_id, "payroll.payslip.email_retried",
              "payroll_payslip", slip.id, f"Retry email event {queued.id}")
        db.commit()
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503, "Payslip email delivery is not configured") from exc
    return {"payslip_id": slip.id, "delivery_id": queued.id, "status": "queued"}


class PayrollAccountingMappingIn(BaseModel):
    salary_expense_account_id: int = Field(gt=0)
    employer_contribution_expense_account_id: int = Field(gt=0)
    net_payable_account_id: int = Field(gt=0)
    paye_payable_account_id: int = Field(gt=0)
    nssf_payable_account_id: int = Field(gt=0)
    shif_payable_account_id: int = Field(gt=0)
    housing_levy_payable_account_id: int = Field(gt=0)
    pension_payable_account_id: int = Field(gt=0)
    bank_account_id: int = Field(gt=0)
    other_deductions_payable_account_id: int | None = Field(default=None, gt=0)


class PayrollJournalReversalIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


def _payroll_mapping_out(row):
    return {name: getattr(row, name) for name in (
        "id", "salary_expense_account_id", "employer_contribution_expense_account_id",
        "net_payable_account_id", "paye_payable_account_id", "nssf_payable_account_id",
        "shif_payable_account_id", "housing_levy_payable_account_id", "pension_payable_account_id", "bank_account_id",
        "other_deductions_payable_account_id"
    )}


def _validate_payroll_mapping(db, organization_id, payload):
    expected = {
        "salary_expense_account_id": "expense",
        "employer_contribution_expense_account_id": "expense",
        "net_payable_account_id": "liability",
        "paye_payable_account_id": "liability",
        "nssf_payable_account_id": "liability",
        "shif_payable_account_id": "liability",
        "housing_levy_payable_account_id": "liability",
        "pension_payable_account_id": "liability",
        "bank_account_id": "asset",
        "other_deductions_payable_account_id": "liability",
    }
    ids = {getattr(payload, name) for name in expected if getattr(payload, name) is not None}
    accounts = db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == organization_id,
        AccountingAccount.is_active == True,
        AccountingAccount.id.in_(ids)
    ).all()
    by_id = {x.id: x for x in accounts}
    if set(by_id) != ids:
        raise HTTPException(404, "One or more mapped accounting accounts were not found in this organization")
    for field, account_type in expected.items():
        if getattr(payload, field) is not None and by_id[getattr(payload, field)].account_type != account_type:
            raise HTTPException(422, f"{field} must map to an active {account_type} account")
    return by_id


@router.get("/payroll/accounting-mapping")
def get_payroll_accounting_mapping(membership=Depends(active_membership), db: Session=Depends(get_db)):
    require_permission(membership, "read")
    require_hr_read(membership)
    row=db.query(PayrollAccountingMapping).filter_by(organization_id=membership.organization_id).first()
    return _payroll_mapping_out(row) if row else None


@router.put("/payroll/accounting-mapping")
def put_payroll_accounting_mapping(payload: PayrollAccountingMappingIn,
                                   membership=Depends(active_membership),
                                   user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_payroll_action(membership, "accounting")
    _validate_payroll_mapping(db, membership.organization_id, payload)
    row=db.query(PayrollAccountingMapping).filter_by(organization_id=membership.organization_id).with_for_update().first()
    values=payload.model_dump()
    if row:
        for key,value in values.items(): setattr(row,key,value)
        row.updated_by=user.id
    else:
        row=PayrollAccountingMapping(organization_id=membership.organization_id,**values,
                                     created_by=user.id,updated_by=user.id)
        db.add(row)
    db.flush()
    audit(db,user,membership.organization_id,"payroll.accounting_mapping.saved","payroll_accounting_mapping",row.id)
    db.commit(); db.refresh(row)
    return _payroll_mapping_out(row)


def _assert_accounting_date_open(db, organization_id, entry_date):
    start=datetime.combine(entry_date,time.min,tzinfo=timezone.utc)
    end=datetime.combine(entry_date,time.max,tzinfo=timezone.utc)
    closed=db.query(AccountingFiscalPeriod).filter(
        AccountingFiscalPeriod.organization_id==organization_id,
        AccountingFiscalPeriod.status=="closed",
        AccountingFiscalPeriod.start_date<=end,
        AccountingFiscalPeriod.end_date>=start
    ).first()
    if closed:
        raise HTTPException(409,"The payroll accounting date falls inside a closed fiscal period")


def _append_journal_line(lines, account_id, description, debit=ZERO, credit=ZERO, branch_id=None):
    debit,credit=rounded(debit),rounded(credit)
    if debit==ZERO and credit==ZERO:
        return
    lines.append({"account_id":account_id,"description":description,
                  "debit":debit,"credit":credit,"branch_id":branch_id})


@router.post("/payroll/runs/{run_id}/post-to-accounting", status_code=201)
def post_payroll_to_accounting(run_id:int,membership=Depends(active_membership),
                               user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_payroll_action(membership,"accounting")
    run=db.query(PayrollRun).filter_by(id=run_id,organization_id=membership.organization_id).with_for_update().first()
    if not run or not can_access_branch(membership,run.branch_id):
        raise HTTPException(404,"Payroll run not found")
    if user.id in {run.created_by,run.submitted_by,run.approved_by}:
        raise HTTPException(409,"Payroll preparer, submitter and approver cannot post its accounting journal")
    if run.status!="approved":
        raise HTTPException(409,"Only an approved, unpaid payroll run can be posted to accounting")
    existing=db.query(PayrollAccountingLink).filter_by(
        organization_id=membership.organization_id,payroll_run_id=run.id).first()
    if existing:
        if existing.reversal_journal_id:
            raise HTTPException(409,"The payroll journal was reversed and cannot be posted again")
        journal=db.query(AccountingJournal).filter_by(
            id=existing.journal_id,organization_id=membership.organization_id).first()
        if not journal:
            raise HTTPException(409,"Linked payroll accounting journal is unavailable")
        return {"payroll_run_id":run.id,"journal_id":existing.journal_id,
            "status":"pending_approval" if journal.status=="pending_approval" else journal.status}
    mapping=db.query(PayrollAccountingMapping).filter_by(organization_id=membership.organization_id).first()
    if not mapping:
        raise HTTPException(409,"Configure payroll accounting mappings before posting payroll")
    _validate_payroll_mapping(db,membership.organization_id,mapping)
    payslips=db.query(PayrollPayslip).filter_by(
        organization_id=membership.organization_id,payroll_run_id=run.id).all()
    if len(payslips)!=run.employee_count or not payslips:
        raise HTTPException(409,"Payroll payslip snapshots are incomplete")
    _assert_accounting_date_open(db,membership.organization_id,run.period_end.date())
    nssf_employee=sum((dec(x.nssf_employee) for x in payslips),ZERO)
    nssf_employer=sum((dec(x.nssf_employer) for x in payslips),ZERO)
    paye=sum((dec(x.paye) for x in payslips),ZERO)
    shif=sum((dec(x.shif_employee) for x in payslips),ZERO)
    housing_employee=sum((dec(x.housing_levy_employee) for x in payslips),ZERO)
    housing_employer=sum((dec(x.housing_levy_employer) for x in payslips),ZERO)
    pension=sum((dec(x.pension_employee) for x in payslips),ZERO)
    other_deductions=sum((dec((x.snapshot or {}).get("one_off_deductions", 0)) for x in payslips),ZERO)
    if other_deductions and not mapping.other_deductions_payable_account_id:
        raise HTTPException(409,"Map an other-deductions liability account before posting payroll with one-off deductions")
    employer_contributions=rounded(nssf_employer+housing_employer)
    lines=[]
    _append_journal_line(lines,mapping.salary_expense_account_id,"Payroll gross earnings",debit=run.gross_total,branch_id=run.branch_id)
    _append_journal_line(lines,mapping.employer_contribution_expense_account_id,"Employer statutory contributions",debit=employer_contributions,branch_id=run.branch_id)
    _append_journal_line(lines,mapping.net_payable_account_id,"Net payroll payable",credit=run.net_total,branch_id=run.branch_id)
    _append_journal_line(lines,mapping.paye_payable_account_id,"PAYE payable",credit=paye,branch_id=run.branch_id)
    _append_journal_line(lines,mapping.nssf_payable_account_id,"Employee and employer NSSF payable",credit=nssf_employee+nssf_employer,branch_id=run.branch_id)
    _append_journal_line(lines,mapping.shif_payable_account_id,"SHIF payable",credit=shif,branch_id=run.branch_id)
    _append_journal_line(lines,mapping.housing_levy_payable_account_id,"Employee and employer Housing Levy payable",credit=housing_employee+housing_employer,branch_id=run.branch_id)
    _append_journal_line(lines,mapping.pension_payable_account_id,"Employee pension payable",credit=pension,branch_id=run.branch_id)
    if other_deductions:
        _append_journal_line(lines,mapping.other_deductions_payable_account_id,"Other employee deductions payable",credit=other_deductions,branch_id=run.branch_id)
    validate_journal_lines([type("Line",(),x)() for x in lines])
    journal=AccountingJournal(organization_id=membership.organization_id,branch_id=run.branch_id,
        journal_number="JRN-"+uuid.uuid4().hex[:16].upper(),reference=f"PAYROLL-RUN-{run.id}",
        memo=f"Payroll accrual for {run.period_start.date().isoformat()} to {run.period_end.date().isoformat()}",
        status="pending_approval",entry_date=datetime.combine(run.period_end.date(),time.min,tzinfo=timezone.utc),
        created_by=user.id,posted_by=None,posted_at=None)
    db.add(journal); db.flush()
    for line in lines:
        db.add(AccountingJournalLine(organization_id=membership.organization_id,journal_id=journal.id,
            account_id=line["account_id"],branch_id=line["branch_id"],description=line["description"],
            debit=line["debit"],credit=line["credit"]))
    link=PayrollAccountingLink(organization_id=membership.organization_id,payroll_run_id=run.id,
        journal_id=journal.id,mapping_snapshot={name:getattr(mapping,name) for name in (
            "salary_expense_account_id","employer_contribution_expense_account_id","net_payable_account_id",
            "paye_payable_account_id","nssf_payable_account_id","shif_payable_account_id",
            "housing_levy_payable_account_id","pension_payable_account_id","bank_account_id",
            "other_deductions_payable_account_id")},
        created_by=user.id)
    db.add(link)
    audit(db,user,membership.organization_id,"payroll.run.accounting_journal_submitted","payroll_run",run.id,
          f"Accounting journal {journal.journal_number}")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"Payroll accounting journal was posted concurrently")
    return {"payroll_run_id":run.id,"journal_id":journal.id,"journal_number":journal.journal_number,
            "status":"pending_approval","debits":str(run.gross_total+employer_contributions),
            "credits":str(run.gross_total+employer_contributions)}

@router.post("/payroll/runs/{run_id}/reverse-accounting-journal")
def reverse_payroll_accounting_journal(run_id:int,payload:PayrollJournalReversalIn,
                                       membership=Depends(active_membership),
                                       user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_payroll_action(membership,"accounting")
    run=db.query(PayrollRun).filter_by(id=run_id,organization_id=membership.organization_id).with_for_update().first()
    if not run or not can_access_branch(membership,run.branch_id):
        raise HTTPException(404,"Payroll run not found")
    if run.status!="approved":
        raise HTTPException(409,"Only approved and unpaid payroll journals can be reversed")
    if db.query(PayrollPaymentBatchItem).filter_by(
        organization_id=membership.organization_id, payroll_run_id=run.id
    ).first():
        raise HTTPException(409,"Cancel the unprocessed payment batch before reversing its payroll journal")
    link=db.query(PayrollAccountingLink).filter_by(
        organization_id=membership.organization_id,payroll_run_id=run.id).with_for_update().first()
    if not link: raise HTTPException(404,"Payroll accounting journal not found")
    if link.reversal_journal_id: raise HTTPException(409,"Payroll accounting journal has already been reversed")
    original=db.query(AccountingJournal).filter_by(
        id=link.journal_id,organization_id=membership.organization_id,status="posted").first()
    if not original: raise HTTPException(409,"Original posted payroll journal is unavailable")
    original_lines=db.query(AccountingJournalLine).filter_by(
        organization_id=membership.organization_id,journal_id=original.id).all()
    if not original_lines: raise HTTPException(409,"Original payroll journal has no lines")
    reversal_date=datetime.now(timezone.utc).date()
    _assert_accounting_date_open(db,membership.organization_id,reversal_date)
    reversal_lines=[{"account_id":x.account_id,"description":"Reversal: "+x.description,
                     "debit":dec(x.credit),"credit":dec(x.debit),"branch_id":x.branch_id}
                    for x in original_lines]
    validate_journal_lines([type("Line",(),x)() for x in reversal_lines])
    journal=AccountingJournal(organization_id=membership.organization_id,branch_id=run.branch_id,
        journal_number="JRN-"+uuid.uuid4().hex[:16].upper(),reference=f"PAYROLL-REV-{run.id}",
        memo="Reversal of payroll journal for run "+str(run.id)+": "+payload.reason,
        status="posted",entry_date=datetime.combine(reversal_date,time.min,tzinfo=timezone.utc),
        created_by=user.id,posted_by=user.id,posted_at=datetime.now(timezone.utc))
    db.add(journal); db.flush()
    for line in reversal_lines:
        db.add(AccountingJournalLine(organization_id=membership.organization_id,journal_id=journal.id,
            account_id=line["account_id"],branch_id=line["branch_id"],description=line["description"],
            debit=line["debit"],credit=line["credit"]))
    link.reversal_journal_id=journal.id; link.reversed_by=user.id
    link.reversed_at=datetime.now(timezone.utc); link.reversal_reason=payload.reason
    released_adjustments = db.query(PayrollAdjustment).filter_by(
        organization_id=membership.organization_id, payroll_run_id=run.id, status="applied"
    ).all()
    for adjustment in released_adjustments:
        adjustment.status = "approved"
        adjustment.payroll_run_id = None
        audit(db, user, membership.organization_id, "payroll.adjustment.released",
              "payroll_adjustment", adjustment.id, f"Released from cancelled payroll run {run.id}")
    run.status="cancelled"
    audit(db,user,membership.organization_id,"payroll.run.accounting_journal_reversed","payroll_run",run.id,
          f"Reversal journal {journal.journal_number}: {payload.reason}")
    db.commit()
    return {"payroll_run_id":run.id,"original_journal_id":original.id,
            "reversal_journal_id":journal.id,"status":"reversed"}


class AttendanceIn(BaseModel):
    employee_id: int = Field(gt=0)
    work_date: date
    clock_in: datetime
    clock_out: datetime
    break_minutes: int = Field(default=0, ge=0, le=720)
    scheduled_minutes: int = Field(default=480, gt=0, le=1440)
    idempotency_key: str = Field(min_length=8, max_length=100)
    @model_validator(mode="after")
    def validate_shift(self):
        if self.clock_in.tzinfo is None or self.clock_out.tzinfo is None:
            raise ValueError("Clock timestamps must include an explicit timezone")
        if self.clock_out <= self.clock_in:
            raise ValueError("Clock-out must be after clock-in")
        if self.work_date != self.clock_in.date() or self.work_date != self.clock_out.date():
            raise ValueError("Attendance clock timestamps must fall on the work date")
        elapsed = int((self.clock_out - self.clock_in).total_seconds() // 60)
        if self.break_minutes >= elapsed:
            raise ValueError("Break duration must be shorter than the shift")
        return self


class AttendanceDecisionIn(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: str = Field(default="", max_length=500)


def _same_instant(left, right):
    # SQLite drops timezone metadata on DateTime round-trips; normalize both
    # values to UTC before comparing an idempotent retry.
    if left.tzinfo is None:
        left = left.replace(tzinfo=timezone.utc)
    if right.tzinfo is None:
        right = right.replace(tzinfo=timezone.utc)
    return left.astimezone(timezone.utc) == right.astimezone(timezone.utc)


def attendance_out(row):
    return {
        "id": row.id, "employee_id": row.employee_id, "branch_id": row.branch_id,
        "work_date": row.work_date.date().isoformat(),
        "clock_in": row.clock_in.isoformat(), "clock_out": row.clock_out.isoformat(),
        "break_minutes": row.break_minutes, "scheduled_minutes": row.scheduled_minutes,
        "worked_minutes": row.worked_minutes, "overtime_minutes": row.overtime_minutes,
        "status": row.status, "submitted_by": row.submitted_by,
        "approved_by": row.approved_by, "approved_at": row.approved_at.isoformat() if row.approved_at else None,
        "decision_note": row.decision_note,
    }


@router.get("/hr/attendance")
def list_attendance(start_date: date | None = None, end_date: date | None = None,
                    status: str | None = None, employee_id: int | None = None,
                    membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    require_hr_read(membership)
    if start_date and end_date and end_date < start_date:
        raise HTTPException(422, "End date cannot precede start date")
    if status and status not in {"pending_approval", "approved", "rejected"}:
        raise HTTPException(422, "Invalid attendance status")
    q = db.query(HRAttendanceRecord).filter_by(organization_id=membership.organization_id)
    q = scoped(q, HRAttendanceRecord, membership)
    if start_date:
        q = q.filter(HRAttendanceRecord.work_date >= datetime.combine(start_date, time.min, tzinfo=timezone.utc))
    if end_date:
        q = q.filter(HRAttendanceRecord.work_date <= datetime.combine(end_date, time.max, tzinfo=timezone.utc))
    if status:
        q = q.filter(HRAttendanceRecord.status == status)
    if employee_id:
        q = q.filter(HRAttendanceRecord.employee_id == employee_id)
    return [attendance_out(x) for x in q.order_by(HRAttendanceRecord.work_date.desc()).limit(500).all()]


@router.post("/hr/attendance", status_code=201)
def submit_attendance(payload: AttendanceIn, membership=Depends(active_membership),
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_hr_write(membership)
    employee = db.query(HREmployee).filter_by(
        id=payload.employee_id, organization_id=membership.organization_id, employment_status="active"
    ).first()
    if not employee or not can_access_branch(membership, employee.branch_id):
        raise HTTPException(404, "Active employee not found")
    if payload.work_date < employee.hire_date.date() or (employee.termination_date and payload.work_date > employee.termination_date.date()):
        raise HTTPException(422, "Attendance date is outside the employee's employment period")
    existing = db.query(HRAttendanceRecord).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if existing:
        same = (existing.employee_id == employee.id and existing.work_date.date() == payload.work_date
                and _same_instant(existing.clock_in, payload.clock_in) and _same_instant(existing.clock_out, payload.clock_out)
                and existing.break_minutes == payload.break_minutes
                and existing.scheduled_minutes == payload.scheduled_minutes)
        if not same or existing.submitted_by != user.id:
            raise HTTPException(409, "Attendance idempotency key belongs to a different submission")
        return attendance_out(existing)
    elapsed = int((payload.clock_out - payload.clock_in).total_seconds() // 60)
    worked = elapsed - payload.break_minutes
    row = HRAttendanceRecord(
        organization_id=membership.organization_id, branch_id=employee.branch_id,
        employee_id=employee.id,
        work_date=datetime.combine(payload.work_date, time.min, tzinfo=timezone.utc),
        clock_in=payload.clock_in.astimezone(timezone.utc), clock_out=payload.clock_out.astimezone(timezone.utc),
        break_minutes=payload.break_minutes, scheduled_minutes=payload.scheduled_minutes,
        worked_minutes=worked, overtime_minutes=max(0, worked - payload.scheduled_minutes),
        status="pending_approval", idempotency_key=payload.idempotency_key,
        submitted_by=user.id,
    )
    db.add(row)
    try:
        db.flush()
        audit(db, user, membership.organization_id, "hr.attendance.submitted", "hr_attendance", row.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Attendance already exists for this employee and work date")
    db.refresh(row)
    return attendance_out(row)


@router.post("/hr/attendance/{attendance_id}/decision")
def decide_attendance(attendance_id: int, payload: AttendanceDecisionIn,
                      membership=Depends(active_membership), user: User=Depends(current_user),
                      db: Session=Depends(get_db)):
    require_hr_write(membership)
    row = db.query(HRAttendanceRecord).filter_by(
        id=attendance_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Attendance record not found")
    if row.status != "pending_approval":
        raise HTTPException(409, "Attendance has already been decided")
    if row.submitted_by == user.id:
        raise HTTPException(409, "Attendance submitter cannot approve their own record")
    row.status = payload.decision
    row.decision_note = payload.note
    if payload.decision == "approved":
        row.approved_by = user.id
        row.approved_at = datetime.now(timezone.utc)
    audit(db, user, membership.organization_id, "hr.attendance." + payload.decision,
          "hr_attendance", row.id, payload.note)
    db.commit()
    return attendance_out(row)


@router.get("/hr/payroll-adjustments")
def list_payroll_adjustments(employee_id: int | None = None, status: str | None = None,
                             membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    require_hr_read(membership)
    if status and status not in {"pending", "approved", "rejected", "applied"}:
        raise HTTPException(422, "Invalid payroll adjustment status")
    q = db.query(PayrollAdjustment).filter_by(organization_id=membership.organization_id)
    q = scoped(q, PayrollAdjustment, membership)
    if employee_id is not None:
        q = q.filter(PayrollAdjustment.employee_id == employee_id)
    if status:
        q = q.filter(PayrollAdjustment.status == status)
    return [payroll_adjustment_out(x) for x in q.order_by(PayrollAdjustment.id.desc()).limit(500).all()]


@router.post("/hr/employees/{employee_id}/payroll-adjustments", status_code=201)
def create_payroll_adjustment(employee_id: int, payload: PayrollAdjustmentIn,
                              membership=Depends(active_membership), user: User=Depends(current_user),
                              db: Session=Depends(get_db)):
    require_hr_write(membership)
    employee = db.query(HREmployee).filter_by(
        id=employee_id, organization_id=membership.organization_id, employment_status="active"
    ).first()
    if not employee or not can_access_branch(membership, employee.branch_id):
        raise HTTPException(404, "Active employee not found")
    if payload.effective_date < employee.hire_date.date() or (
        employee.termination_date and payload.effective_date > employee.termination_date.date()
    ):
        raise HTTPException(422, "Adjustment date is outside the employee's employment period")
    existing = db.query(PayrollAdjustment).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if existing:
        same = (existing.employee_id == employee.id and existing.adjustment_type == payload.adjustment_type
                and dec(existing.amount) == dec(payload.amount) and existing.effective_date == payload.effective_date
                and existing.description == payload.description and existing.reason == payload.reason)
        if not same or existing.submitted_by != user.id:
            raise HTTPException(409, "Payroll adjustment idempotency key belongs to another submission")
        return payroll_adjustment_out(existing)
    row = PayrollAdjustment(
        organization_id=membership.organization_id, branch_id=employee.branch_id, employee_id=employee.id,
        adjustment_type=payload.adjustment_type, amount=rounded(payload.amount),
        effective_date=payload.effective_date, description=payload.description, reason=payload.reason,
        status="pending", idempotency_key=payload.idempotency_key, submitted_by=user.id,
    )
    db.add(row)
    try:
        db.flush()
        audit(db, user, membership.organization_id, "payroll.adjustment.submitted",
              "payroll_adjustment", row.id, payload.reason)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Payroll adjustment idempotency conflict")
    db.refresh(row)
    return payroll_adjustment_out(row)


@router.post("/hr/payroll-adjustments/{adjustment_id}/decision")
def decide_payroll_adjustment(adjustment_id: int, payload: PayrollAdjustmentDecisionIn,
                              membership=Depends(active_membership), user: User=Depends(current_user),
                              db: Session=Depends(get_db)):
    require_hr_write(membership)
    row = db.query(PayrollAdjustment).filter_by(
        id=adjustment_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Payroll adjustment not found")
    if row.status != "pending":
        raise HTTPException(409, "Only pending payroll adjustments can be decided")
    if row.submitted_by == user.id:
        raise HTTPException(409, "Adjustment submitter cannot approve or reject their own adjustment")
    row.status = payload.decision
    row.decided_by = user.id
    row.decided_at = datetime.now(timezone.utc)
    audit(db, user, membership.organization_id, "payroll.adjustment." + payload.decision,
          "payroll_adjustment", row.id, payload.note)
    db.commit()
    return payroll_adjustment_out(row)


# Payroll payment batches and bank reconciliation
class PayrollPaymentBatchIn(BaseModel):
    payroll_run_ids: list[int] = Field(min_length=1, max_length=200)
    idempotency_key: str = Field(min_length=8, max_length=100)

    @field_validator("payroll_run_ids")
    @classmethod
    def unique_run_ids(cls, values):
        if len(values) != len(set(values)):
            raise ValueError("Payroll run IDs must be unique")
        return values


class PayrollBatchSettlementItemIn(BaseModel):
    payroll_run_id: int = Field(gt=0)
    payment_reference: str = Field(min_length=3, max_length=120)


class PayrollBatchSettlementIn(BaseModel):
    items: list[PayrollBatchSettlementItemIn] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique_settlements(self):
        ids = [x.payroll_run_id for x in self.items]
        refs = [x.payment_reference for x in self.items]
        if len(ids) != len(set(ids)) or len(refs) != len(set(refs)):
            raise ValueError("Settlement run IDs and payment references must be unique")
        return self


class PayrollStatementLineIn(BaseModel):
    transaction_date: date
    reference: str = Field(min_length=1, max_length=120)
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    currency: str = Field(default="KES", pattern="^[A-Z]{3}$")


class PayrollStatementImportIn(BaseModel):
    lines: list[PayrollStatementLineIn] = Field(min_length=1, max_length=1000)


class PayrollStatementResolveIn(BaseModel):
    batch_item_id: int = Field(gt=0)
    note: str = Field(min_length=5, max_length=500)


def _assert_payment_batch_branch_scope(db, batch, membership):
    items = db.query(PayrollPaymentBatchItem).filter_by(
        organization_id=membership.organization_id, batch_id=batch.id
    ).all()
    if not items or any(not can_access_branch(membership, item.branch_id) for item in items):
        raise HTTPException(404, "Payment batch not found")
    return items


def _payment_batch_out(db, batch):
    items = db.query(PayrollPaymentBatchItem).filter_by(
        organization_id=batch.organization_id, batch_id=batch.id
    ).order_by(PayrollPaymentBatchItem.id).all()
    return {
        "id": batch.id, "currency": batch.currency, "status": batch.status,
        "item_count": batch.item_count, "total_amount": str(batch.total_amount),
        "idempotency_key": batch.idempotency_key,
        "created_by": batch.created_by, "submitted_by": batch.submitted_by,
        "approved_by": batch.approved_by,
        "created_at": batch.created_at.isoformat() if batch.created_at else None,
        "submitted_at": batch.submitted_at.isoformat() if batch.submitted_at else None,
        "approved_at": batch.approved_at.isoformat() if batch.approved_at else None,
        "items": [{
            "id": x.id, "payroll_run_id": x.payroll_run_id, "branch_id": x.branch_id,
            "currency": x.currency, "amount": str(x.amount), "status": x.status,
            "payment_reference": x.payment_reference,
            "settlement_journal_id": x.settlement_journal_id,
            "paid_by": x.paid_by, "paid_at": x.paid_at.isoformat() if x.paid_at else None,
        } for x in items],
    }


@router.get("/payroll/payment-batches")
def list_payroll_payment_batches(membership=Depends(active_membership), db: Session=Depends(get_db)):
    require_permission(membership, "read")
    require_hr_read(membership)
    rows = db.query(PayrollPaymentBatch).filter_by(
        organization_id=membership.organization_id
    ).order_by(PayrollPaymentBatch.created_at.desc()).limit(200).all()
    visible = []
    for row in rows:
        items = db.query(PayrollPaymentBatchItem).filter_by(batch_id=row.id).all()
        if items and all(can_access_branch(membership, item.branch_id) for item in items):
            visible.append(_payment_batch_out(db, row))
    return visible


@router.post("/payroll/payment-batches", status_code=201)
def create_payroll_payment_batch(payload: PayrollPaymentBatchIn,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_payroll_action(membership, "prepare")
    existing = db.query(PayrollPaymentBatch).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if existing:
        existing_ids = [x.payroll_run_id for x in db.query(PayrollPaymentBatchItem).filter_by(batch_id=existing.id).all()]
        if set(existing_ids) != set(payload.payroll_run_ids) or len(existing_ids) != len(payload.payroll_run_ids):
            raise HTTPException(409, "Payment batch idempotency key was already used for different payroll runs")
        _assert_payment_batch_branch_scope(db, existing, membership)
        return _payment_batch_out(db, existing)
    runs = db.query(PayrollRun).filter(
        PayrollRun.organization_id == membership.organization_id,
        PayrollRun.id.in_(payload.payroll_run_ids)
    ).with_for_update().all()
    if len(runs) != len(payload.payroll_run_ids):
        raise HTTPException(404, "One or more payroll runs were not found in this organization")
    currencies = {x.currency for x in runs}
    if len(currencies) != 1:
        raise HTTPException(422, "A payment batch can contain only one currency")
    for run in runs:
        if not can_access_branch(membership, run.branch_id):
            raise HTTPException(404, "One or more payroll runs were not found in your branch scope")
        if run.status != "approved" or dec(run.net_total) <= 0:
            raise HTTPException(409, "Only approved payroll runs with a positive net total can enter a payment batch")
        link = db.query(PayrollAccountingLink).filter_by(
            organization_id=membership.organization_id, payroll_run_id=run.id
        ).first()
        if not link or link.reversal_journal_id or link.settlement_journal_id:
            raise HTTPException(409, "Every payroll run must have an unreversed accrual journal and no prior settlement")
        if db.query(PayrollPaymentBatchItem).filter(
            PayrollPaymentBatchItem.payroll_run_id == run.id,
            PayrollPaymentBatchItem.status != "cancelled"
        ).first():
            raise HTTPException(409, "A payroll run is already reserved by a payment batch")
    batch = PayrollPaymentBatch(
        organization_id=membership.organization_id, currency=next(iter(currencies)),
        status="draft", item_count=len(runs), total_amount=rounded(sum((dec(x.net_total) for x in runs), ZERO)),
        idempotency_key=payload.idempotency_key, created_by=user.id,
    )
    db.add(batch)
    try:
        db.flush()
        for run in runs:
            db.add(PayrollPaymentBatchItem(
                organization_id=membership.organization_id, batch_id=batch.id,
                payroll_run_id=run.id, branch_id=run.branch_id, currency=run.currency,
                amount=rounded(run.net_total), status="pending",
            ))
        audit(db, user, membership.organization_id, "payroll.payment_batch.created",
              "payroll_payment_batch", batch.id, f"{len(runs)} payroll runs; total {batch.total_amount} {batch.currency}")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "One or more payroll runs were concurrently reserved by another payment batch")
    db.refresh(batch)
    return _payment_batch_out(db, batch)


@router.post("/payroll/payment-batches/{batch_id}/cancel")
def cancel_payroll_payment_batch(batch_id: int, membership=Depends(active_membership),
        user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_payroll_action(membership, "prepare")
    batch = db.query(PayrollPaymentBatch).filter_by(
        id=batch_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not batch:
        raise HTTPException(404, "Payment batch not found")
    _assert_payment_batch_branch_scope(db, batch, membership)
    if user.id != batch.created_by and (membership.role or "").lower() != "org_admin":
        raise HTTPException(403, "Only the batch creator or organization administrator can cancel it")
    if batch.status not in {"draft", "pending_approval"}:
        raise HTTPException(409, "Only an unapproved batch can be cancelled")
    for item in db.query(PayrollPaymentBatchItem).filter_by(
        organization_id=membership.organization_id, batch_id=batch.id
    ).with_for_update().all():
        if item.status != "pending":
            raise HTTPException(409, "Only unpaid batch items can be released by cancellation")
        item.status = "cancelled"
    batch.status = "cancelled"
    audit(db, user, membership.organization_id, "payroll.payment_batch.cancelled",
          "payroll_payment_batch", batch.id, "Unprocessed batch cancelled; payroll runs released")
    db.commit()
    return _payment_batch_out(db, batch)


@router.post("/payroll/payment-batches/{batch_id}/submit")
def submit_payroll_payment_batch(batch_id: int, membership=Depends(active_membership),
        user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_payroll_action(membership, "prepare")
    batch = db.query(PayrollPaymentBatch).filter_by(
        id=batch_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not batch:
        raise HTTPException(404, "Payment batch not found")
    _assert_payment_batch_branch_scope(db, batch, membership)
    if batch.status != "draft":
        raise HTTPException(409, "Only draft payment batches can be submitted")
    batch.status = "pending_approval"
    batch.submitted_by = user.id
    batch.submitted_at = datetime.now(timezone.utc)
    audit(db, user, membership.organization_id, "payroll.payment_batch.submitted",
          "payroll_payment_batch", batch.id)
    db.commit()
    return _payment_batch_out(db, batch)


@router.post("/payroll/payment-batches/{batch_id}/approve")
def approve_payroll_payment_batch(batch_id: int, membership=Depends(active_membership),
        user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_payroll_action(membership, "approve")
    batch = db.query(PayrollPaymentBatch).filter_by(
        id=batch_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not batch:
        raise HTTPException(404, "Payment batch not found")
    _assert_payment_batch_branch_scope(db, batch, membership)
    if batch.status != "pending_approval":
        raise HTTPException(409, "Only submitted payment batches can be approved")
    assert_approval_actor(membership, user.id, batch.created_by, batch.submitted_by, "payment batch")
    items = db.query(PayrollPaymentBatchItem).filter_by(
        organization_id=membership.organization_id, batch_id=batch.id
    ).all()
    if len(items) != batch.item_count or not items:
        raise HTTPException(409, "Payment batch items are incomplete")
    for item in items:
        run = db.query(PayrollRun).filter_by(
            id=item.payroll_run_id, organization_id=membership.organization_id
        ).with_for_update().first()
        link = db.query(PayrollAccountingLink).filter_by(
            organization_id=membership.organization_id, payroll_run_id=item.payroll_run_id
        ).first()
        if not run or run.status != "approved" or not link or link.reversal_journal_id or link.settlement_journal_id:
            raise HTTPException(409, "A payroll run changed after batch creation; refresh or rebuild the batch")
    batch.status = "approved"
    batch.approved_by = user.id
    batch.approved_at = datetime.now(timezone.utc)
    audit(db, user, membership.organization_id, "payroll.payment_batch.approved",
          "payroll_payment_batch", batch.id,
          "Approved payment batch")
    db.commit()
    return _payment_batch_out(db, batch)


def _require_posted_payroll_accrual(db, organization_id, link):
    journal=db.query(AccountingJournal).filter_by(
        id=link.journal_id,organization_id=organization_id,status="posted"
    ).first()
    if not journal:
        raise HTTPException(409,"Payroll accrual journal must receive independent finance approval before settlement")
    return journal


def _confirm_payroll_batch_item_from_statement(db, membership, user, item, statement_line):
    """Settle only after exact bank-statement evidence has been imported or reviewed."""
    if item.status != "submitted":
        raise HTTPException(409, "Only submitted payment instructions can be confirmed")
    if statement_line.reference != item.payment_reference:
        raise HTTPException(409, "Bank statement reference must exactly match the submitted payment instruction")
    if statement_line.amount != item.amount or statement_line.currency != item.currency:
        raise HTTPException(409, "Bank statement amount and currency must exactly match the payment instruction")
    if statement_line.bank_account_id is None:
        raise HTTPException(409, "Bank statement line has no configured bank account")
    if db.query(PayrollBankStatementLine).filter(
        PayrollBankStatementLine.organization_id == membership.organization_id,
        PayrollBankStatementLine.batch_item_id == item.id,
        PayrollBankStatementLine.id != statement_line.id,
    ).first():
        raise HTTPException(409, "Payment instruction is already reconciled against another bank line")
    mapping=db.query(PayrollAccountingMapping).filter_by(
        organization_id=membership.organization_id).first()
    if not mapping or statement_line.bank_account_id != mapping.bank_account_id:
        raise HTTPException(409, "Statement line does not belong to the configured payroll bank account")
    bank=db.query(AccountingAccount).filter_by(
        id=mapping.bank_account_id,organization_id=membership.organization_id,
        is_active=True,account_type="asset").first()
    payable=db.query(AccountingAccount).filter_by(
        id=mapping.net_payable_account_id,organization_id=membership.organization_id,
        is_active=True,account_type="liability").first()
    if not bank or not payable:
        raise HTTPException(409, "The mapped bank or net-payable account is no longer active")
    if not can_access_branch(membership,item.branch_id):
        raise HTTPException(404,"Payroll payment instruction not found")
    run=db.query(PayrollRun).filter_by(
        id=item.payroll_run_id,organization_id=membership.organization_id).with_for_update().first()
    link=db.query(PayrollAccountingLink).filter_by(
        organization_id=membership.organization_id,payroll_run_id=item.payroll_run_id).with_for_update().first()
    if not run or run.status!="approved" or not link or link.reversal_journal_id or link.settlement_journal_id:
        raise HTTPException(409, "Payroll run is no longer eligible for settlement")
    _require_posted_payroll_accrual(db,membership.organization_id,link)
    batch=db.query(PayrollPaymentBatch).filter_by(
        id=item.batch_id,organization_id=membership.organization_id).with_for_update().first()
    if not batch:
        raise HTTPException(404,"Payroll payment batch not found")
    if batch.status not in {"submitted","partially_submitted","partially_paid"}:
        raise HTTPException(409,"Payroll payment batch is not eligible for bank confirmation")
    if dec(run.net_total) != dec(item.amount) or run.currency != item.currency:
        raise HTTPException(409,"Payroll run amount or currency no longer matches the submitted payment instruction")
    if user.id in {run.created_by,run.submitted_by,run.approved_by}:
        raise HTTPException(409,"Payroll preparer, submitter and approver cannot confirm its settlement")
    if user.id in {batch.created_by,batch.submitted_by,batch.approved_by}:
        raise HTTPException(409,"Batch creator, submitter and approver cannot confirm its settlement")
    if user.id==link.created_by:
        raise HTTPException(409,"The payroll accounting poster cannot confirm its settlement")
    settlement_date=statement_line.transaction_date.date()
    _assert_accounting_date_open(db,membership.organization_id,settlement_date)
    lines=[
        {"account_id":mapping.net_payable_account_id,"description":f"Settle payroll run {run.id} net payable",
         "debit":dec(item.amount),"credit":ZERO,"branch_id":run.branch_id},
        {"account_id":mapping.bank_account_id,"description":f"Bank-confirmed payroll payment {item.payment_reference}",
         "debit":ZERO,"credit":dec(item.amount),"branch_id":run.branch_id},
    ]
    validate_journal_lines([type("Line",(),x)() for x in lines])
    journal=AccountingJournal(
        organization_id=membership.organization_id,branch_id=run.branch_id,
        journal_number="JRN-"+uuid.uuid4().hex[:16].upper(),
        reference=f"PAYROLL-BATCH-{item.batch_id}-RUN-{run.id}",
        memo=f"Bank-statement-confirmed settlement; reference {item.payment_reference}; statement line {statement_line.id}",
        status="posted",entry_date=datetime.combine(settlement_date,time.min,tzinfo=timezone.utc),
        created_by=user.id,posted_by=user.id,posted_at=datetime.now(timezone.utc))
    db.add(journal);db.flush()
    for line in lines:
        db.add(AccountingJournalLine(organization_id=membership.organization_id,journal_id=journal.id,
            account_id=line["account_id"],branch_id=line["branch_id"],description=line["description"],
            debit=line["debit"],credit=line["credit"]))
    link.settlement_journal_id=journal.id
    run.status="paid";run.paid_by=user.id;run.paid_at=datetime.now(timezone.utc)
    run.payment_reference=item.payment_reference
    item.status="paid";item.settlement_journal_id=journal.id
    item.paid_by=user.id;item.paid_at=datetime.now(timezone.utc)
    statement_line.status="matched";statement_line.batch_item_id=item.id
    statement_line.matched_by=user.id;statement_line.matched_at=datetime.now(timezone.utc)
    statement_line.match_note="Exact bank statement reference, amount and currency matched to submitted payroll instruction"
    batch=db.query(PayrollPaymentBatch).filter_by(
        id=item.batch_id,organization_id=membership.organization_id).with_for_update().first()
    batch_items=db.query(PayrollPaymentBatchItem).filter_by(
        organization_id=membership.organization_id,batch_id=batch.id).all()
    if all(x.status=="paid" for x in batch_items):
        batch.status="paid"
    elif any(x.status=="paid" for x in batch_items):
        batch.status="partially_paid"
    else:
        batch.status="submitted"
    audit(db,user,membership.organization_id,"payroll.payment_batch.item_bank_confirmed",
        "payroll_payment_batch_item",item.id,
        f"Statement line {statement_line.id}; amount {item.amount} {item.currency}; reference {item.payment_reference}; settlement journal {journal.id}")

    # A bank-confirmed settlement is the only automatic payslip-email trigger.
    # Email is queued only where the employee explicitly opted in and the
    # recipient matches their authenticated account email.
    try:
        from app.core.hr_workforce_models import HRWorkforceRecord
        from app.api.hr_workforce import _decrypt_hr_onboarding_profile
        organization = db.query(Organization).filter_by(id=membership.organization_id).first()
        slips = db.query(PayrollPayslip).filter_by(
            organization_id=membership.organization_id, payroll_run_id=run.id
        ).all()
        queued_count = 0
        for slip in slips:
            linked, skip_reason = _employee_payslip_account(db, membership.organization_id, slip)
            if not linked:
                continue
            employee, account = linked
            onboarding = db.query(HRWorkforceRecord).filter_by(
                organization_id=membership.organization_id, employee_id=employee.id,
                record_type="onboarding"
            ).first()
            state = onboarding.payload or {} if onboarding else {}
            encrypted = state.get("bank_details_encrypted", "")
            if not encrypted:
                continue
            preferences = _decrypt_hr_onboarding_profile(encrypted)
            if not preferences.get("payslip_email_enabled"):
                continue
            recipient = str(preferences.get("payslip_email") or "").strip().lower()
            if not recipient or recipient != (account.email or "").strip().lower():
                continue
            event_key = payroll_payslip_event_key(membership.organization_id, run.id, slip.id, 0)
            existing = db.query(IdentityEmailDelivery).filter_by(
                user_id=account.id, purpose="payroll_payslip", event_key=event_key
            ).first()
            if existing:
                continue
            # Isolate provider/configuration failures from the bank settlement
            # transaction: the paid status remains committed, while email can
            # be retried through the existing payslip delivery controls.
            with db.begin_nested():
                pdf = _render_single_payslip_pdf(organization, run, slip, db)
                queue_payroll_payslip_email(
                    db, user_id=account.id, email=recipient, employee_name=slip.employee_name,
                    organization_name=organization.name if organization else "your organisation",
                    period_start=run.period_start.date().isoformat(),
                    period_end=run.period_end.date().isoformat(),
                    organization_id=membership.organization_id, run_id=run.id,
                    payslip_id=slip.id, pdf_base64=base64.b64encode(pdf).decode("ascii"), attempt=0,
                )
                queued_count += 1
        audit(db, user, membership.organization_id, "payroll.payslips.payment_confirmed_email_queue",
              "payroll_run", run.id,
              f"Payment confirmation triggered {queued_count} opted-in payslip email deliveries")
    except Exception as exc:
        # Never reverse or block a bank-confirmed payment because an email
        # provider, encryption key or rendering service is temporarily unavailable.
        audit(db, user, membership.organization_id, "payroll.payslips.payment_confirmed_email_queue_failed",
              "payroll_run", run.id, f"Email enqueue deferred after confirmed payment: {type(exc).__name__}")
    return journal

@router.post("/payroll/payment-batches/{batch_id}/settlements")
def settle_payroll_payment_batch(batch_id: int, payload: PayrollBatchSettlementIn,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    """Record provider payment instructions; never mark payroll paid from a typed reference."""
    require_payroll_action(membership, "pay")
    batch=db.query(PayrollPaymentBatch).filter_by(
        id=batch_id,organization_id=membership.organization_id).with_for_update().first()
    if not batch or batch.status not in {"approved","partially_submitted","partially_paid"}:
        raise HTTPException(409,"Only approved or partially submitted batches can receive payment instructions")
    _assert_payment_batch_branch_scope(db,batch,membership)
    if user.id in {batch.created_by,batch.submitted_by,batch.approved_by}:
        raise HTTPException(409,"Batch creator, submitter and approver cannot authorize payment instructions")
    items_by_run={x.payroll_run_id:x for x in db.query(PayrollPaymentBatchItem).filter_by(
        organization_id=membership.organization_id,batch_id=batch.id).with_for_update().all()}
    instructions=[]
    for requested in payload.items:
        item=items_by_run.get(requested.payroll_run_id)
        if not item: raise HTTPException(404,"A requested payroll run is not part of this batch")
        if item.status!="pending": raise HTTPException(409,"A payment instruction already exists for this payroll item")
        if db.query(PayrollPaymentBatchItem).filter(
            PayrollPaymentBatchItem.organization_id==membership.organization_id,
            PayrollPaymentBatchItem.payment_reference==requested.payment_reference,
            PayrollPaymentBatchItem.id!=item.id).first():
            raise HTTPException(409,"Payment reference is already used by another payroll item")
        item.payment_reference=requested.payment_reference
        item.status="submitted"
        instructions.append({"payroll_run_id":item.payroll_run_id,"payment_reference":item.payment_reference,"status":"submitted"})
        audit(db,user,membership.organization_id,"payroll.payment_instruction.submitted",
            "payroll_payment_batch_item",item.id,
            f"Payment instruction recorded for {item.amount} {item.currency}; provider confirmation pending")
    all_items=list(items_by_run.values())
    if any(x.status=="paid" for x in all_items):
        batch.status="paid" if all(x.status=="paid" for x in all_items) else "partially_paid"
    else:
        batch.status="submitted" if all(x.status=="submitted" for x in all_items) else "partially_submitted"
    db.commit()
    return {"batch":_payment_batch_out(db,batch),"instructions":instructions,
        "message":"Payment instructions recorded; no funds movement or settlement is asserted. Import and reconcile the bank statement to confirm payment."}

@router.post("/payroll/bank-statements/import", status_code=201)
def import_payroll_bank_statement(payload: PayrollStatementImportIn,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_payroll_action(membership, "accounting")
    require_payroll_reconciliation_branch_scope(membership)
    mapping = db.query(PayrollAccountingMapping).filter_by(
        organization_id=membership.organization_id
    ).first()
    if not mapping:
        raise HTTPException(409, "Configure payroll accounting mapping before importing bank statements")
    bank = db.query(AccountingAccount).filter_by(
        id=mapping.bank_account_id, organization_id=membership.organization_id,
        is_active=True, account_type="asset"
    ).first()
    if not bank:
        raise HTTPException(409, "Configured payroll bank account is not active")
    created = []
    for line in payload.lines:
        tx_date = datetime.combine(line.transaction_date, time.min, tzinfo=timezone.utc)
        row = PayrollBankStatementLine(
            organization_id=membership.organization_id, bank_account_id=bank.id,
            transaction_date=tx_date, reference=line.reference, amount=rounded(line.amount),
            currency=line.currency, status="unmatched", imported_by=user.id,
        )
        candidates = db.query(PayrollPaymentBatchItem).join(
            PayrollPaymentBatch, PayrollPaymentBatch.id == PayrollPaymentBatchItem.batch_id
        ).filter(
            PayrollPaymentBatchItem.organization_id == membership.organization_id,
            PayrollPaymentBatchItem.status == "submitted",
            PayrollPaymentBatchItem.payment_reference == line.reference,
            PayrollPaymentBatchItem.amount == rounded(line.amount),
            PayrollPaymentBatchItem.currency == line.currency,
            PayrollPaymentBatch.currency == line.currency,
        ).all()
        db.add(row)
        db.flush()
        if len(candidates) == 1:
            candidate = candidates[0]
            already_matched = db.query(PayrollBankStatementLine).filter_by(
                organization_id=membership.organization_id, batch_item_id=candidate.id
            ).first()
            if already_matched:
                row.status = "exception"
                row.match_note = "Payment instruction already has a matched bank statement line"
            else:
                try:
                    _confirm_payroll_batch_item_from_statement(db,membership,user,candidate,row)
                except HTTPException as exc:
                    row.status = "exception"
                    row.match_note = str(exc.detail)[:500]
        elif len(candidates) > 1:
            row.status = "exception"
            row.match_note = "Multiple submitted payroll instructions share this reference, amount and currency"
        else:
            row.status = "unmatched"
            row.match_note = "No exact submitted payroll instruction matched this bank line"
        created.append(row)
    try:
        db.flush()
        audit(db, user, membership.organization_id, "payroll.bank_statement.imported",
              "payroll_bank_statement", created[0].id,
              f"Imported {len(created)} line(s); matched {sum(1 for x in created if x.status == 'matched')}")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "The statement contains a duplicate line already imported for this bank account")
    return [{"id": x.id, "transaction_date": x.transaction_date.date().isoformat(),
             "reference": x.reference, "amount": str(x.amount), "currency": x.currency,
             "status": x.status, "batch_item_id": x.batch_item_id, "match_note": x.match_note}
            for x in created]

@router.get("/payroll/bank-statements")
def list_payroll_bank_statement_lines(status: str | None = None,
        membership=Depends(active_membership), db: Session=Depends(get_db)):
    require_payroll_action(membership, "accounting")
    require_payroll_reconciliation_branch_scope(membership)
    if status and status not in {"matched", "unmatched", "exception"}:
        raise HTTPException(422, "Invalid statement reconciliation status")
    q = db.query(PayrollBankStatementLine).filter_by(organization_id=membership.organization_id)
    if status:
        q = q.filter(PayrollBankStatementLine.status == status)
    return [{"id": x.id, "transaction_date": x.transaction_date.date().isoformat(),
             "reference": x.reference, "amount": str(x.amount), "currency": x.currency,
             "status": x.status, "batch_item_id": x.batch_item_id, "match_note": x.match_note,
             "matched_by": x.matched_by, "matched_at": x.matched_at.isoformat() if x.matched_at else None}
            for x in q.order_by(PayrollBankStatementLine.transaction_date.desc()).limit(1000).all()]


@router.post("/payroll/bank-statements/{line_id}/resolve")
def resolve_payroll_bank_statement_line(line_id: int, payload: PayrollStatementResolveIn,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_payroll_action(membership, "accounting")
    require_payroll_reconciliation_branch_scope(membership)
    line = db.query(PayrollBankStatementLine).filter_by(
        id=line_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not line:
        raise HTTPException(404, "Bank statement line not found")
    if line.status == "matched":
        raise HTTPException(409, "A reconciled bank statement line cannot be rematched")
    item = db.query(PayrollPaymentBatchItem).filter_by(
        id=payload.batch_item_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not item or item.status != "submitted":
        raise HTTPException(404, "Submitted payroll payment instruction not found")
    if line.reference != item.payment_reference:
        raise HTTPException(409, "Bank statement reference must exactly match the submitted payment instruction")
    if line.amount != item.amount or line.currency != item.currency:
        raise HTTPException(409, "Statement amount and currency must exactly match the submitted payment instruction")
    journal=_confirm_payroll_batch_item_from_statement(db,membership,user,item,line)
    line.match_note = "Manually resolved by authorized finance reviewer: " + payload.note
    audit(db, user, membership.organization_id, "payroll.bank_statement.manually_matched",
          "payroll_bank_statement", line.id, line.match_note+"; settlement_journal_id="+str(journal.id))
    db.commit()
    return {"id": line.id, "status": line.status, "batch_item_id": line.batch_item_id,
            "matched_by": line.matched_by, "matched_at": line.matched_at.isoformat(),
            "match_note": line.match_note}


@router.get("/payroll/runs/{run_id}/source-reconciliation")
def payroll_source_reconciliation(run_id: int, membership=Depends(active_membership),
                                  db: Session=Depends(get_db)):
    """Read-only reconciliation across immutable payroll, payslips, GL, bank and statutory evidence."""
    require_permission(membership, "read")
    require_hr_read(membership)
    run = db.query(PayrollRun).filter_by(
        id=run_id, organization_id=membership.organization_id
    ).first()
    if not run or not can_access_branch(membership, run.branch_id):
        raise HTTPException(404, "Payroll run not found")

    slips = _payslips_for_authorized_branch_scope(db, membership, run).all()
    slip_gross = rounded(sum((dec(x.gross_pay) for x in slips), ZERO))
    slip_deductions = rounded(sum((dec(x.total_deductions) for x in slips), ZERO))
    slip_net = rounded(sum((dec(x.net_pay) for x in slips), ZERO))
    snapshot_items = (run.calculation_snapshot or {}).get("items") or []
    snapshot_by_employee = {item.get("employee_id"): item for item in snapshot_items if isinstance(item, dict)}
    payslip_snapshot_consistent = len(snapshot_items) == run.employee_count and len(snapshot_by_employee) == run.employee_count and all(
        (slip.snapshot or {}).get("employee_id") == slip.employee_id
        and slip.employee_id in snapshot_by_employee
        and dec((slip.snapshot or {}).get("gross_pay")) == dec(slip.gross_pay)
        and dec((slip.snapshot or {}).get("total_deductions")) == dec(slip.total_deductions)
        and dec((slip.snapshot or {}).get("net_pay")) == dec(slip.net_pay)
        and dec(snapshot_by_employee[slip.employee_id].get("gross_pay")) == dec(slip.gross_pay)
        and dec(snapshot_by_employee[slip.employee_id].get("total_deductions")) == dec(slip.total_deductions)
        and dec(snapshot_by_employee[slip.employee_id].get("net_pay")) == dec(slip.net_pay)
        for slip in slips
    )
    payslip_check = {
        "ready": run.status in {"approved", "posted", "paid"}
            and len(slips) == run.employee_count and len(slips) > 0
            and payslip_snapshot_consistent
            and slip_gross == rounded(run.gross_total)
            and slip_deductions == rounded(run.deductions_total)
            and slip_net == rounded(run.net_total),
        "expected_employee_count": run.employee_count, "actual_payslip_count": len(slips),
        "run_gross": str(run.gross_total), "payslip_gross": str(slip_gross),
        "run_deductions": str(run.deductions_total), "payslip_deductions": str(slip_deductions),
        "run_net": str(run.net_total), "payslip_net": str(slip_net),
        "immutable_snapshot_consistent": payslip_snapshot_consistent,
    }

    link = db.query(PayrollAccountingLink).filter_by(
        organization_id=membership.organization_id, payroll_run_id=run.id
    ).first()
    journal_check = {"ready": False, "journal_id": None, "status": "missing"}
    if link and not link.reversal_journal_id:
        journal = db.query(AccountingJournal).filter_by(
            id=link.journal_id, organization_id=membership.organization_id
        ).first()
        if journal:
            lines = db.query(AccountingJournalLine).filter_by(
                organization_id=membership.organization_id, journal_id=journal.id
            ).all()
            debits = rounded(sum((dec(x.debit) for x in lines), ZERO))
            credits = rounded(sum((dec(x.credit) for x in lines), ZERO))
            employer_contributions = rounded(sum(
                (dec(x.nssf_employer) + dec(x.housing_levy_employer) for x in slips), ZERO
            ))
            expected_journal_total = rounded(slip_gross + employer_contributions)
            branch_valid = all(x.branch_id == journal.branch_id for x in lines)
            mapping_snapshot = link.mapping_snapshot or {}
            expected_debits = {}
            expected_credits = {}
            def add_expected(target, account_id, amount):
                if account_id is not None and dec(amount) != ZERO:
                    target[account_id] = rounded(target.get(account_id, ZERO) + dec(amount))
            add_expected(expected_debits, mapping_snapshot.get("salary_expense_account_id"), slip_gross)
            add_expected(expected_debits, mapping_snapshot.get("employer_contribution_expense_account_id"), employer_contributions)
            add_expected(expected_credits, mapping_snapshot.get("net_payable_account_id"), slip_net)
            add_expected(expected_credits, mapping_snapshot.get("paye_payable_account_id"),
                         sum((dec(x.paye) for x in slips), ZERO))
            add_expected(expected_credits, mapping_snapshot.get("nssf_payable_account_id"),
                         sum((dec(x.nssf_employee) + dec(x.nssf_employer) for x in slips), ZERO))
            add_expected(expected_credits, mapping_snapshot.get("shif_payable_account_id"),
                         sum((dec(x.shif_employee) for x in slips), ZERO))
            add_expected(expected_credits, mapping_snapshot.get("housing_levy_payable_account_id"),
                         sum((dec(x.housing_levy_employee) + dec(x.housing_levy_employer) for x in slips), ZERO))
            add_expected(expected_credits, mapping_snapshot.get("pension_payable_account_id"),
                         sum((dec(x.pension_employee) for x in slips), ZERO))
            other_deductions = sum((dec((x.snapshot or {}).get("one_off_deductions", 0)) for x in slips), ZERO)
            add_expected(expected_credits, mapping_snapshot.get("other_deductions_payable_account_id"), other_deductions)
            actual_debits, actual_credits = {}, {}
            for line in lines:
                actual_debits[line.account_id] = rounded(actual_debits.get(line.account_id, ZERO) + dec(line.debit))
                actual_credits[line.account_id] = rounded(actual_credits.get(line.account_id, ZERO) + dec(line.credit))
            account_lines_valid = actual_debits == expected_debits and actual_credits == expected_credits
            account_ids = set(actual_debits) | set(actual_credits)
            account_rows = db.query(AccountingAccount).filter(
                AccountingAccount.organization_id == membership.organization_id,
                AccountingAccount.id.in_(account_ids or {-1}),
            ).all()
            account_ownership_valid = {x.id for x in account_rows} == account_ids
            journal_check = {
                "ready": journal.status == "posted" and journal.reference == f"PAYROLL-RUN-{run.id}"
                    and journal.branch_id == run.branch_id and len(lines) >= 2
                    and debits == credits == expected_journal_total and branch_valid
                    and account_lines_valid and account_ownership_valid,
                "journal_id": journal.id, "status": journal.status,
                "debits": str(debits), "credits": str(credits),
                "expected_total": str(expected_journal_total),
                "line_count": len(lines), "branch_lines_valid": branch_valid,
                "account_lines_valid": account_lines_valid,
                "account_ownership_valid": account_ownership_valid,
            }
        else:
            journal_check = {"ready": False, "journal_id": link.journal_id, "status": "missing_journal"}
    elif link and link.reversal_journal_id:
        journal_check = {"ready": False, "journal_id": link.journal_id, "status": "reversed"}

    payroll_mapping = db.query(PayrollAccountingMapping).filter_by(
        organization_id=membership.organization_id
    ).first()
    payment_items = db.query(PayrollPaymentBatchItem).filter_by(
        organization_id=membership.organization_id, payroll_run_id=run.id
    ).all()
    payment_evidence = []
    for item in payment_items:
        statement = db.query(PayrollBankStatementLine).filter_by(
            organization_id=membership.organization_id, batch_item_id=item.id, status="matched"
        ).first()
        settlement = db.query(AccountingJournal).filter_by(
            id=item.settlement_journal_id, organization_id=membership.organization_id
        ).first() if item.settlement_journal_id else None
        settlement_lines = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id, journal_id=settlement.id
        ).all() if settlement else []
        settlement_debits = rounded(sum((dec(x.debit) for x in settlement_lines), ZERO))
        settlement_credits = rounded(sum((dec(x.credit) for x in settlement_lines), ZERO))
        settlement_branch_valid = bool(settlement_lines) and all(
            x.branch_id == run.branch_id for x in settlement_lines
        )
        bank_credit_valid = bool(payroll_mapping) and any(
            x.account_id == payroll_mapping.bank_account_id and dec(x.credit) == dec(item.amount)
            for x in settlement_lines
        )
        payable_debit_valid = bool(payroll_mapping) and any(
            x.account_id == payroll_mapping.net_payable_account_id and dec(x.debit) == dec(item.amount)
            for x in settlement_lines
        )
        verified = bool(
            item.branch_id == run.branch_id and item.status == "paid" and item.paid_at
            and item.payment_reference and statement and statement.status == "matched"
            and statement.batch_item_id == item.id and statement.matched_by and statement.matched_at
            and statement.reference == item.payment_reference
            and dec(statement.amount) == dec(item.amount) and statement.currency == item.currency
            and payroll_mapping and statement.bank_account_id == payroll_mapping.bank_account_id
            and settlement and settlement.status == "posted"
            and settlement.reference == f"PAYROLL-BATCH-{item.batch_id}-RUN-{run.id}"
            and settlement.branch_id == run.branch_id
            and settlement_debits == settlement_credits == rounded(item.amount)
            and settlement_branch_valid and bank_credit_valid and payable_debit_valid
        )
        payment_evidence.append({
            "batch_item_id": item.id, "status": item.status, "amount": str(item.amount),
            "currency": item.currency, "payment_reference": item.payment_reference,
            "statement_line_id": statement.id if statement else None,
            "settlement_journal_id": settlement.id if settlement else None,
            "settlement_debits": str(settlement_debits), "settlement_credits": str(settlement_credits),
            "settlement_branch_lines_valid": settlement_branch_valid,
            "bank_credit_valid": bank_credit_valid, "payable_debit_valid": payable_debit_valid,
            "ready": verified,
        })
    payment_check = {
        "ready": bool(payment_evidence) and all(x["ready"] for x in payment_evidence),
        "items": payment_evidence,
    }

    from app.core.hr_workforce_models import HRWorkforceRecord
    from app.core.finance_ops_models import PayrollStatutoryBatch
    filings = db.query(HRWorkforceRecord).filter(
        HRWorkforceRecord.organization_id == membership.organization_id,
        HRWorkforceRecord.record_type == "statutory_filing",
        HRWorkforceRecord.branch_id == run.branch_id,
    ).limit(5001).all()
    filings_truncated = len(filings) > 5000
    statutory = []
    for filing in filings:
        payload = filing.payload or {}
        if str(payload.get("payroll_run_id")) != str(run.id):
            continue
        provider_status = str(payload.get("provider_submission_status", "not_submitted"))
        receipt = str(payload.get("provider_receipt_reference", "")).strip()
        statutory.append({
            "filing_id": filing.id, "authority": payload.get("authority"),
            "status": filing.status, "provider_status": provider_status,
            "receipt_reference_present": bool(receipt),
            "provider_signature_verified": payload.get("provider_receipt_signature_verified") is True,
            "ready": filing.status in {"accepted", "reconciled"}
                and provider_status in {"accepted", "paid", "reconciled"} and bool(receipt)
                and payload.get("provider_receipt_signature_verified") is True
                and bool(payload.get("provider_receipt_verified_at")),
        })
    batch_rows = db.query(PayrollStatutoryBatch).filter_by(
        organization_id=membership.organization_id
    ).order_by(PayrollStatutoryBatch.id.desc()).limit(5001).all()
    batches_truncated = len(batch_rows) > 5000
    remittance_batches = []
    for batch in batch_rows:
        if run.id not in (batch.source_run_ids or []):
            continue
        totals = batch.totals or {}
        batch_run_ids = list(batch.source_run_ids or [])
        batch_runs = db.query(PayrollRun).filter(
            PayrollRun.organization_id == membership.organization_id,
            PayrollRun.id.in_(batch_run_ids),
        ).all() if batch_run_ids else []
        batch_slips = db.query(PayrollPayslip).filter(
            PayrollPayslip.organization_id == membership.organization_id,
            PayrollPayslip.payroll_run_id.in_(batch_run_ids),
        ).all() if batch_run_ids else []
        source_totals = {
            "PAYE": rounded(sum((dec(x.paye) for x in batch_slips), ZERO)),
            "NSSF_EMPLOYEE": rounded(sum((dec(x.nssf_employee) for x in batch_slips), ZERO)),
            "NSSF_EMPLOYER": rounded(sum((dec(x.nssf_employer) for x in batch_slips), ZERO)),
            "SHIF": rounded(sum((dec(x.shif_employee) for x in batch_slips), ZERO)),
            "HOUSING_LEVY_EMPLOYEE": rounded(sum((dec(x.housing_levy_employee) for x in batch_slips), ZERO)),
            "HOUSING_LEVY_EMPLOYER": rounded(sum((dec(x.housing_levy_employer) for x in batch_slips), ZERO)),
            "PENSION": rounded(sum((dec(x.pension_employee) for x in batch_slips), ZERO)),
        }
        source_totals_valid = bool(
            batch_run_ids and len(batch_run_ids) == len(set(batch_run_ids))
            and len(batch_runs) == len(batch_run_ids)
            and len(batch_slips) == sum(x.employee_count for x in batch_runs)
            and all(x.status in {"approved", "paid"} and x.currency == batch.currency for x in batch_runs)
            and {x.branch_id for x in batch_runs} == {run.branch_id}
            and all(rounded(totals.get(key, 0)) == amount for key, amount in source_totals.items())
        )
        remittance_total = rounded(
            dec(totals.get("PAYE", 0))
            + dec(totals.get("NSSF_EMPLOYEE", 0)) + dec(totals.get("NSSF_EMPLOYER", 0))
            + dec(totals.get("SHIF", 0))
            + dec(totals.get("HOUSING_LEVY_EMPLOYEE", 0)) + dec(totals.get("HOUSING_LEVY_EMPLOYER", 0))
            + dec(totals.get("PENSION", 0))
        )
        bank_line = db.query(AccountingBankStatementLine).filter_by(
            id=batch.bank_statement_line_id, organization_id=membership.organization_id
        ).first() if batch.bank_statement_line_id else None
        bank_statement = db.query(AccountingBankStatement).filter_by(
            id=bank_line.statement_id, organization_id=membership.organization_id
        ).first() if bank_line else None
        journal = db.query(AccountingJournal).filter_by(
            id=batch.payment_journal_id, organization_id=membership.organization_id
        ).first() if batch.payment_journal_id else None
        journal_lines = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id, journal_id=journal.id
        ).all() if journal else []
        debit_total = rounded(sum((dec(x.debit) for x in journal_lines), ZERO))
        credit_total = rounded(sum((dec(x.credit) for x in journal_lines), ZERO))
        bank_journal_line = next((x for x in journal_lines if bank_line and x.id == bank_line.matched_journal_line_id), None)
        branch_valid = bool(journal and journal.branch_id == run.branch_id
            and all(x.branch_id == run.branch_id for x in journal_lines))
        verified = bool(
            batch.status == "remitted" and batch.paid_at and batch.payment_reference
            and bank_line and bank_statement and bank_line.matched_journal_line_id
            and bank_line.matched_by and bank_line.matched_at
            and bank_line.reference.strip().upper() == batch.payment_reference.strip().upper()
            and rounded(-dec(bank_line.amount)) == remittance_total
            and bank_statement.bank_account_id == bank_line.bank_account_id
            and journal and journal.status == "posted"
            and journal.reference == batch.payment_reference
            and debit_total == credit_total == remittance_total
            and source_totals_valid
            and bank_journal_line and bank_journal_line.account_id == bank_line.bank_account_id
            and rounded(bank_journal_line.credit) == remittance_total
            and branch_valid
        )
        remittance_batches.append({
            "batch_id": batch.id, "status": batch.status,
            "payment_reference": batch.payment_reference,
            "bank_statement_line_id": bank_line.id if bank_line else None,
            "payment_journal_id": journal.id if journal else None,
            "amount": str(remittance_total), "source_totals_valid": source_totals_valid, "ready": verified,
        })
    statutory_check = {
        "ready": not filings_truncated and not batches_truncated
            and len(statutory) >= 3 and {"KRA", "NSSF", "SHA"} <= {x["authority"] for x in statutory}
            and all(x["ready"] for x in statutory)
            and bool(remittance_batches) and all(x["ready"] for x in remittance_batches),
        "filings": statutory, "bank_statement_confirmed_remittances": remittance_batches,
        "filing_scan_truncated": filings_truncated, "remittance_batch_scan_truncated": batches_truncated,
        "note": "A filing package or manually typed reference is not a provider acknowledgement or payment receipt.",
    }

    checks = {
        "payslips": payslip_check, "payroll_accrual_journal": journal_check,
        "bank_confirmed_payments": payment_check, "statutory_provider_receipts": statutory_check,
    }
    ready = all(item["ready"] for item in checks.values())
    return {
        "payroll_run_id": run.id, "organization_id": membership.organization_id,
        "branch_id": run.branch_id, "currency": run.currency, "ready": ready,
        "checks": checks,
        "reconciliation_note": "Read-only evidence check; no journal, payment, filing or source record is modified.",
    }


def _verify_resend_webhook_signature(secret: str, event_id: str, timestamp: str,
                                     signatures: list[str], raw_body: bytes,
                                     now: datetime | None = None) -> bool:
    if not secret or not event_id or not timestamp or len(raw_body) > 256_000:
        return False
    try:
        timestamp_int = int(timestamp)
    except (TypeError, ValueError):
        return False
    current = now or datetime.now(timezone.utc)
    if abs(int(current.timestamp()) - timestamp_int) > 300:
        return False
    try:
        encoded_secret = secret.removeprefix("whsec_")
        signing_key = base64.b64decode(encoded_secret + "=" * (-len(encoded_secret) % 4), validate=True)
    except Exception:
        return False
    signed_content = event_id.encode("utf-8") + b"." + timestamp.encode("ascii") + b"." + raw_body
    expected = base64.b64encode(hmac.new(signing_key, signed_content, hashlib.sha256).digest()).decode("ascii")
    return any(part.startswith("v1,") and hmac.compare_digest(part[3:], expected) for part in signatures)


@router.post("/webhooks/resend/payslips")
async def resend_payslip_delivery_webhook(request: Request, db: Session = Depends(get_db)):
    """Verify Resend/Svix signature before applying transactional email delivery outcomes."""
    from app.services.platform_provider_runtime import get_platform_shared_credentials
    shared_email = get_platform_shared_credentials("email_provider") or {}
    secret = (shared_email.get("webhook_secret") or settings.resend_webhook_secret).strip()
    if not secret:
        raise HTTPException(503, "Resend webhook verification is not configured")
    event_id = request.headers.get("svix-id", "").strip()
    timestamp = request.headers.get("svix-timestamp", "").strip()
    signatures = request.headers.get("svix-signature", "").split()
    raw_body = await request.body()
    if len(raw_body) > 256_000 or not event_id or len(event_id) > 200:
        raise HTTPException(400, "Invalid or oversized provider event")
    if not _verify_resend_webhook_signature(secret, event_id, timestamp, signatures, raw_body):
        raise HTTPException(401, "Provider webhook signature is invalid")
    try:
        event = await request.json()
    except Exception:
        raise HTTPException(400, "Provider event body is invalid JSON")
    if not isinstance(event, dict):
        raise HTTPException(400, "Provider event body must be an object")
    event_type = str(event.get("type", ""))
    data = event.get("data") or {}
    if not isinstance(data, dict):
        raise HTTPException(422, "Provider event data must be an object")
    provider_id = str(data.get("email_id") or data.get("id") or "").strip()
    outcomes = {
        "email.delivered": "delivered",
        "email.bounced": "bounced",
        "email.complained": "complained",
        "email.delivery_delayed": "delayed",
        "email.failed": "failed",
    }
    outcome = outcomes.get(event_type)
    if not outcome or not provider_id:
        raise HTTPException(422, "Unsupported Resend event or missing provider email ID")
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.identity_email_provider_callback_verified', 'true', true)"))
    delivery = db.query(IdentityEmailDelivery).filter(
        IdentityEmailDelivery.provider_message_id == provider_id,
        IdentityEmailDelivery.purpose.in_(("payroll_payslip", "workflow_assignment", "workflow_escalation", "document_lifecycle_reminder", "client_project_invitation")),
    ).with_for_update().first()
    if not delivery:
        raise HTTPException(404, "Transactional email delivery not found")
    priority = {"pending": 0, "accepted": 1, "delayed": 2, "delivered": 3,
                "failed": 4, "bounced": 5, "complained": 6}
    current = delivery.provider_delivery_status or "pending"
    if priority.get(outcome, 0) >= priority.get(current, 0):
        delivery.provider_delivery_status = outcome
        delivery.updated_at = datetime.now(timezone.utc)
        if outcome == "delivered":
            delivery.delivered_at = delivery.updated_at
        if outcome in {"bounced", "complained", "failed"}:
            delivery.last_error = outcome
        db.commit()
    return {"accepted": True, "delivery_id": delivery.id,
            "provider_delivery_status": delivery.provider_delivery_status}
