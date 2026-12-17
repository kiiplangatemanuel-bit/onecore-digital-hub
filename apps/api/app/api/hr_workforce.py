"""Recruitment, employment lifecycle, workforce, development and statutory workflows."""
from datetime import date, datetime, timezone
import base64
import hashlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Literal
from uuid import uuid4
from urllib.parse import urlsplit
from decimal import Decimal
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, ConfigDict, Field, field_validator, StrictInt, model_validator
from sqlalchemy.orm import Session
from sqlalchemy import String, cast, or_, func
from app.core.database import get_db
from app.core.authorization import require_permission, branch_scope_ids, can_access_branch
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.models import AuditEvent, User, Organization, Membership, Record, AccountingAccount, AccountingJournal, AccountingJournalLine
from app.core.hr_payroll_models import HREmployee, HRLeaveRequest, PayrollRun, PayrollPayslip, PayrollPaymentBatchItem, PayrollBankStatementLine, PayrollAccountingMapping
from app.api.hr_payroll import LeaveIn, EmployeeIn, _validate_employee_manager, _validate_employee_department
from app.core.hr_workforce_models import HRWorkforceRecord, HRInterview, HRInterviewPanelist, HRInterviewEvaluation, HRInterviewEvaluationScore, HROnboardingTask, HROffer, HREmployeeOnboardingDocument
from app.core.platform_commerce_models import ManagedFile, ManagedFileVersion
from app.core.config import settings
from app.api.platform_commerce import _scan as _scan_private_upload, _s3 as _private_storage_client
from app.api.hr_payroll import require_hr_read, require_hr_write, branch_or_404, is_single_member_organization

router = APIRouter(prefix="/api/v1/hr", tags=["HR workforce lifecycle"])


def _validate_interview_timezone(value: str) -> None:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise ValueError("timezone_name must be a valid IANA timezone") from exc
KINDS = {
    "candidates": ("candidate", {"draft","applied","screening","shortlisted","interview","hired","rejected","withdrawn"}),
    "contracts": ("contract", {"draft","pending_signature","active","renewal_due","expired","terminated"}),
    "onboarding": ("onboarding", {"not_started","in_progress","awaiting_documents","ready_for_work","completed","cancelled"}),
    "shifts": ("shift", {"draft","published","assigned","completed","cancelled"}),
    "reviews": ("performance_review", {"draft","self_assessment","manager_review","calibration","acknowledged","closed"}),
    "training": ("training", {"planned","enrolled","in_progress","completed","failed","cancelled"}),
    "disciplinary": ("disciplinary_case", {"open","investigation","hearing_scheduled","decision_pending","warning_issued","appealed","closed"}),
    "statutory-filings": ("statutory_filing", {"draft","review","approved","ready_to_submit","submitted","accepted","rejected","payment_pending","paid","reconciled"}),
    "payment-instructions": ("payment_instruction", {"draft","approved","queued","sent","confirmed","failed","reversed"}),
}
class RecordIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    branch_id: str | None = None
    employee_id: int | None = None
    title: str = Field(min_length=2, max_length=180)
    payload: dict[str, Any] = Field(default_factory=dict)
    employee_visible: bool = False
class InterviewIn(BaseModel):
    stage: str = Field(pattern="^(first_round|technical|panel|final)$")
    starts_at: datetime
    ends_at: datetime
    timezone_name: str = Field(min_length=1, max_length=80)
    location: str = Field(default="", max_length=240)
    meeting_url: str = Field(default="", max_length=1000)
    interviewer_user_ids: list[StrictInt] = Field(min_length=1, max_length=20)

    @field_validator("interviewer_user_ids")
    @classmethod
    def positive_interviewer_ids(cls, value):
        if any(item < 1 for item in value):
            raise ValueError("Interviewer IDs must be positive user IDs")
        return value

    @field_validator("meeting_url")
    @classmethod
    def secure_meeting_url(cls, value):
        value = value.strip()
        if value:
            parsed = urlsplit(value)
            if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username is not None or parsed.password is not None:
                raise ValueError("Meeting links must be valid HTTPS URLs without embedded credentials")
            try:
                parsed.port
            except ValueError as exc:
                raise ValueError("Meeting link contains an invalid port") from exc
        return value

    @staticmethod
    def _aware(value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Interview timestamps must include a timezone offset")
        return value

    @classmethod
    def validate_times(cls, values):
        return values

    @model_validator(mode="after")
    def valid_window(self):
        self._aware(self.starts_at); self._aware(self.ends_at)
        if self.ends_at <= self.starts_at:
            raise ValueError("Interview end must be after its start")
        _validate_interview_timezone(self.timezone_name)
        if len(set(self.interviewer_user_ids)) != len(self.interviewer_user_ids):
            raise ValueError("Interviewer IDs must be unique")
        return self


class InterviewRescheduleIn(BaseModel):
    starts_at: datetime
    ends_at: datetime
    timezone_name: str = Field(min_length=1, max_length=80)
    location: str = Field(default="", max_length=240)
    meeting_url: str = Field(default="", max_length=1000)
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("meeting_url")
    @classmethod
    def secure_meeting_url(cls, value):
        value = value.strip()
        if value:
            parsed = urlsplit(value)
            if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username is not None or parsed.password is not None:
                raise ValueError("Meeting links must be valid HTTPS URLs without embedded credentials")
            try:
                parsed.port
            except ValueError as exc:
                raise ValueError("Meeting link contains an invalid port") from exc
        return value

    @model_validator(mode="after")
    def valid_window(self):
        if self.starts_at.tzinfo is None or self.starts_at.utcoffset() is None or self.ends_at.tzinfo is None or self.ends_at.utcoffset() is None:
            raise ValueError("Interview timestamps must include a timezone offset")
        if self.ends_at <= self.starts_at:
            raise ValueError("Interview end must be after its start")
        _validate_interview_timezone(self.timezone_name)
        return self


class InterviewConflictIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class InterviewCancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class InterviewAttendanceIn(BaseModel):
    interviewer_user_id: StrictInt = Field(ge=1)
    attendance_status: str = Field(pattern="^(attended|no_show|excused)$")


class InterviewEvaluationScoreIn(BaseModel):
    criterion_code: str = Field(min_length=1, max_length=64, pattern="^[a-z0-9_-]+$")
    criterion_label: str = Field(min_length=2, max_length=120)
    weight: Decimal = Field(gt=0, max_digits=7, decimal_places=3)
    score: Decimal = Field(ge=0, le=5, max_digits=4, decimal_places=2)
    evidence: str = Field(default="", max_length=2000)


class InterviewEvaluationIn(BaseModel):
    recommendation: str = Field(pattern="^(strong_yes|yes|hold|no|strong_no)$")
    feedback: str = Field(min_length=3, max_length=5000)
    strengths: str = Field(default="", max_length=2000)
    weaknesses: str = Field(default="", max_length=2000)
    scores: list[InterviewEvaluationScoreIn] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def unique_criteria(self):
        codes=[item.criterion_code for item in self.scores]
        if len(codes) != len(set(codes)):
            raise ValueError("Evaluation criteria must be unique")
        return self




class OfferCreateIn(BaseModel):
    contract_file_id: int | None = Field(default=None, ge=1)
    terms_version: str | None = Field(default=None, min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    terms_text: str | None = Field(default=None, min_length=50, max_length=12000)
    position: str = Field(min_length=2, max_length=180)
    department: str = Field(min_length=2, max_length=120)
    salary: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3, pattern="^[A-Z]{3}$")
    employment_type: str = Field(pattern="^(permanent|fixed_term|probationary|temporary|casual)$")
    valid_until: date
    benefits: dict[str, str] = Field(default_factory=dict)
    branch_id: str | None = None
    reporting_manager_employee_id: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def contract_snapshot_complete(self):
        supplied=(self.contract_file_id is not None,self.terms_version is not None,self.terms_text is not None)
        if any(supplied) and not all(supplied):
            raise ValueError("Contract PDF, terms version and exact terms text must be supplied together")
        return self

    @model_validator(mode="after")
    def future_expiry(self):
        if self.valid_until < date.today():
            raise ValueError("Offer validity date must not be in the past")
        return self


class OfferAcceptanceIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    terms_accepted: Literal[True]
    terms_version: str = Field(min_length=1, max_length=64)
    acceptance_note: str = Field(min_length=3, max_length=1000)
    acceptance_reference: str = Field(min_length=3, max_length=240)


class OfferContractIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    contract_file_id: int = Field(ge=1)
    terms_version: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    terms_text: str = Field(min_length=50, max_length=12000)


class EmployeeOnboardingProfileIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    phone: str = Field(min_length=7, max_length=40)
    date_of_birth: date
    residential_address: str = Field(min_length=5, max_length=500)
    emergency_contact_name: str = Field(min_length=2, max_length=160)
    emergency_contact_phone: str = Field(min_length=7, max_length=40)

    @field_validator("date_of_birth")
    @classmethod
    def plausible_birth_date(cls, value):
        if value >= date.today() or value < date(1900, 1, 1):
            raise ValueError("Enter a valid date of birth")
        return value


class OfferDecisionIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class OnboardingTaskCompleteIn(BaseModel):
    completion_note: str = Field(min_length=3, max_length=2000)
    evidence_reference: str = Field(default="", max_length=500)


class OnboardingActivateIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)



class HireFromAcceptedOfferIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    employee_number: str = Field(min_length=1, max_length=80)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=5, max_length=254)
    phone: str = Field(default="", max_length=40)
    hire_date: date
    branch_id: str | None = Field(default=None, max_length=100)
    recurring_allowances: dict[str, Decimal] = Field(default_factory=dict)
    recurring_benefits: dict[str, Decimal] = Field(default_factory=dict)
    pension_contribution: Decimal = Field(default=Decimal("0"), ge=0, max_digits=10, decimal_places=2)
    scheduled_minutes_per_day: int = Field(default=480, ge=1, le=1440)
    overtime_multiplier: Decimal = Field(default=Decimal("1.5"), gt=0, le=Decimal("5"), max_digits=4, decimal_places=2)

    @field_validator("email")
    @classmethod
    def valid_work_email(cls, value):
        value = value.strip()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("A valid work email is required")
        return value


class TransitionIn(BaseModel):
    status: str = Field(min_length=2, max_length=32)
    reason: str = Field(min_length=3, max_length=500)
class ContractSignatureIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    signed_contract_url: str = Field(min_length=12, max_length=1000)
    signed_at: datetime
    signed_by: str = Field(min_length=2, max_length=160)

    @field_validator("signed_contract_url")
    @classmethod
    def secure_contract_url(cls, value):
        parsed = urlsplit(value.strip())
        if (
            parsed.scheme.lower() != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError("Signed contract evidence must be a valid HTTPS URL without embedded credentials")
        try:
            parsed.port
        except ValueError as exc:
            raise ValueError("Signed contract evidence contains an invalid port") from exc
        return value.strip()

    @field_validator("signed_at")
    @classmethod
    def valid_signature_time(cls, value):
        if value.tzinfo is None or value.utcoffset() is None or value > datetime.now(timezone.utc):
            raise ValueError("Signature time must include a timezone and cannot be in the future")
        return value
class SelfServiceRequest(BaseModel):
    request_type: str = Field(pattern="^(leave|profile_change|document|payslip_query|training|other)$")
    title: str = Field(min_length=2, max_length=180)
    details: str = Field(min_length=3, max_length=2000)
class FilingPackageIn(BaseModel):
    authority: str = Field(pattern="^(KRA|NSSF|SHA)$")

class OnboardingChecklistItemIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=3, max_length=180)
    assigned_user_id: int | None = Field(default=None, ge=1)
    due_date: date | None = None


class OnboardingChecklistUpdateIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    completed: bool
    notes: str = Field(default="", max_length=1000)


class CandidateInterviewIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    scheduled_at: datetime
    interviewer_user_ids: list[int] = Field(min_length=1, max_length=10)
    interview_type: Literal["phone", "video", "onsite", "technical", "panel"] = "panel"
    location: str = Field(default="", max_length=250)
    meeting_url: str | None = Field(default=None, max_length=1000)
    notes: str = Field(default="", max_length=2000)

    @field_validator("interviewer_user_ids")
    @classmethod
    def unique_interviewers(cls, value):
        if len(value) != len(set(value)) or any(item < 1 for item in value):
            raise ValueError("Interviewers must be unique valid user IDs")
        return value

    @field_validator("meeting_url")
    @classmethod
    def require_secure_meeting_url(cls, value):
        if value is None or not value.strip():
            return None
        parsed = urlsplit(value.strip())
        if (
            parsed.scheme.lower() != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError("Meeting links must be valid HTTPS URLs without embedded credentials")
        try:
            parsed.port
        except ValueError as exc:
            raise ValueError("Meeting link contains an invalid port") from exc
        return value.strip()

    @field_validator("scheduled_at")
    @classmethod
    def require_timezone(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Interview time must include a timezone")
        if value <= datetime.now(timezone.utc):
            raise ValueError("Interview must be scheduled in the future")
        return value


class CandidateInterviewOutcomeIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    outcome: Literal["passed", "failed", "follow_up"]
    feedback: str = Field(min_length=3, max_length=2000)


def _scope(db, membership, kind, record_id=None):
    q = db.query(HRWorkforceRecord).filter_by(organization_id=membership.organization_id, record_type=kind)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        # Legacy records may have a NULL record branch even though their linked
        # employee belongs to a branch. Apply both scopes so those rows cannot
        # leak across branches while genuinely org-wide records remain visible.
        q = q.outerjoin(HREmployee, HRWorkforceRecord.employee_id == HREmployee.id)
        q = q.filter(or_(HRWorkforceRecord.branch_id.is_(None), HRWorkforceRecord.branch_id.in_(allowed)))
        q = q.filter(or_(
            HRWorkforceRecord.employee_id.is_(None),
            HREmployee.branch_id.is_(None),
            HREmployee.branch_id.in_(allowed),
        ))
    if record_id is not None:
        q = q.filter(HRWorkforceRecord.id == record_id)
    return q

COMPENSATION_VIEW_ROLES = {
    "org_admin", "hr_admin", "hr_manager",
    "payroll_manager", "payroll_approver", "payroll_payment", "payroll_accounting",
}


def _can_view_compensation(membership) -> bool:
    return (membership.role or "").lower() in COMPENSATION_VIEW_ROLES


def _redact_compensation(value):
    sensitive = ("salary", "compensation", "pension", "allowance", "benefit", "gross_pay", "net_pay", "bank_account")
    if isinstance(value, dict):
        return {
            key: ("[REDACTED]" if any(token in str(key).lower() for token in sensitive)
                  else _redact_compensation(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_compensation(item) for item in value]
    return value


def _out(r, include_compensation=True):
    payload = r.payload or {}
    if not include_compensation:
        payload = _redact_compensation(payload)
    return {"id":r.id,"branch_id":r.branch_id,"employee_id":r.employee_id,"type":r.record_type,
            "title":r.title,"status":r.status,"payload":payload,"employee_visible":r.employee_visible,
            "created_at":r.created_at.isoformat(),"updated_at":r.updated_at.isoformat()}

def _audit(db,user,org,action,kind,row,detail=""):
    db.add(AuditEvent(actor_user_id=user.id,organization_id=org,action=action,
                      resource_type="hr_"+kind,resource_id=str(row),detail=detail))

def _default_onboarding_checklist(created_by: int):
    now = datetime.now(timezone.utc).isoformat()
    titles = [
        "Employment contract",
        "Identity and statutory documents",
        "Payroll and bank details",
        "Policy acknowledgement",
        "Equipment and system access",
        "Induction and role training",
    ]
    return [
        {
            "id": str(uuid4()), "title": title, "assigned_user_id": None,
            "due_date": None, "completed": False, "notes": "",
            "created_by": created_by, "created_at": now,
        }
        for title in titles
    ]

def _resolve_workforce_branch(employee, requested_branch_id, allowed_branch_ids):
    """Bind employee-linked HR records to the employee's branch and enforce membership scope."""
    employee_branch_id = employee.branch_id if employee is not None else None
    if employee_branch_id is not None:
        if allowed_branch_ids is not None and employee_branch_id not in allowed_branch_ids:
            raise HTTPException(404, "Employee not found")
        if requested_branch_id is not None and requested_branch_id != employee_branch_id:
            raise HTTPException(422, "Employee and workflow branch do not match")
        if requested_branch_id is None:
            requested_branch_id = employee_branch_id
    if allowed_branch_ids is not None and requested_branch_id is not None and requested_branch_id not in allowed_branch_ids:
        raise HTTPException(404, "Branch not found")
    return requested_branch_id


def _employee_for_user(db, membership, user):
    # Self-service identity is deliberately matched by verified account email; never accept employee_id from the client.
    employee_query = db.query(HREmployee).filter(
        HREmployee.organization_id == membership.organization_id,
        HREmployee.employment_status.in_(("active", "on_probation", "on_leave")),
        HREmployee.email.ilike(user.email),
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        employee_query = employee_query.filter(or_(
            HREmployee.branch_id.is_(None),
            HREmployee.branch_id.in_(allowed),
        ))
    matches = employee_query.limit(2).all()
    if not matches:
        raise HTTPException(404,"No active employee profile is linked to this account")
    if len(matches) > 1:
        raise HTTPException(409,"More than one employee profile uses this account email; ask an administrator to resolve the link")
    return matches[0]

@router.get("/workforce/{collection}")
def list_workforce_records(
    collection: str,
    membership=Depends(active_membership),
    db: Session=Depends(get_db),
    limit: int=Query(100, ge=1, le=500),
    offset: int=Query(0, ge=0, le=100000),
    status: str | None=Query(default=None, max_length=32),
    search: str | None=Query(default=None, max_length=100),
    branch_id: str | None=Query(default=None, max_length=100),
):
    if collection not in KINDS:
        raise HTTPException(404, "Unknown HR workflow")
    require_permission(membership, "read")
    require_hr_read(membership)
    kind, states = KINDS[collection]
    allowed_states = states | ({"offered","offer_accepted","offer_declined","offer_withdrawn"} if collection == "candidates" else set())
    if status is not None and status not in allowed_states:
        raise HTTPException(422, "Invalid lifecycle status for this workflow")
    query = _scope(db, membership, kind)
    if status is not None:
        query = query.filter(HRWorkforceRecord.status == status)
    if search and search.strip():
        query = query.filter(or_(HRWorkforceRecord.title.ilike(f"%{search.strip()}%"), cast(HRWorkforceRecord.payload, String).ilike(f"%{search.strip()}%")))
    if branch_id is not None:
        branch_or_404(db, membership, branch_id)
        query = query.filter(HRWorkforceRecord.branch_id == branch_id)
    return [
        _out(row, include_compensation=_can_view_compensation(membership))
        for row in query.order_by(HRWorkforceRecord.updated_at.desc())
        .offset(offset).limit(limit).all()
    ]

@router.post("/workforce/{collection}",status_code=201)
def create_workforce_record(collection: str,payload: RecordIn,membership=Depends(active_membership),
                            user: User=Depends(current_user),db: Session=Depends(get_db)):
    if collection not in KINDS: raise HTTPException(404,"Unknown HR workflow")
    require_hr_write(membership)
    if collection == "contracts" and not _can_view_compensation(membership):
        raise HTTPException(403, "Employment contracts with compensation terms require authorized HR access")
    employee = None
    if payload.employee_id is not None:
        employee=db.query(HREmployee).filter_by(id=payload.employee_id,organization_id=membership.organization_id).first()
        if not employee: raise HTTPException(404,"Employee not found")
    allowed=branch_scope_ids(membership)
    branch_id = _resolve_workforce_branch(employee, payload.branch_id, allowed)
    # Verify that the effective branch is an active branch of this tenant.
    branch_or_404(db, membership, branch_id)
    kind=KINDS[collection][0]
    initial={"candidates":"applied","contracts":"draft","onboarding":"not_started","shifts":"draft",
             "reviews":"draft","training":"planned","disciplinary":"open","statutory-filings":"draft",
             "payment-instructions":"draft"}[collection]
    row=HRWorkforceRecord(organization_id=membership.organization_id,branch_id=branch_id,
        employee_id=payload.employee_id,record_type=kind,title=payload.title,status=initial,
        payload=payload.payload,employee_visible=payload.employee_visible,created_by=user.id,updated_by=user.id)
    db.add(row); db.flush(); _audit(db,user,membership.organization_id,kind+".created",kind,row.id)
    db.commit(); db.refresh(row); return _out(row, include_compensation=_can_view_compensation(membership))

@router.post("/workforce/{collection}/{record_id}/transition")
def transition_workforce_record(collection: str,record_id: int,payload: TransitionIn,
                                membership=Depends(active_membership),user: User=Depends(current_user),
                                db: Session=Depends(get_db)):
    if collection not in KINDS: raise HTTPException(404,"Unknown HR workflow")
    require_hr_write(membership)
    if collection == "contracts" and not _can_view_compensation(membership):
        raise HTTPException(403, "Employment contract changes require authorized HR access")
    kind,states=KINDS[collection]
    if payload.status not in states: raise HTTPException(422,"Invalid lifecycle status for this workflow")
    row=_scope(db,membership,kind,record_id).with_for_update().first()
    if not row: raise HTTPException(404,"HR record not found")
    # Explicit transition graph prevents arbitrary lifecycle jumps.
    graph={
      "candidate":{"draft":{"applied","withdrawn"},"applied":{"screening","withdrawn"},"screening":{"shortlisted","rejected"},"shortlisted":{"interview","rejected"},"interview":{"rejected"},"offered":set(),"offer_accepted":set(),"offer_declined":{"interview","rejected","withdrawn"},"offer_withdrawn":{"interview","rejected","withdrawn"},"hired":set(),"rejected":set(),"withdrawn":set()},
      "contract":{"draft":{"pending_signature"},"pending_signature":{"active","draft"},"active":{"renewal_due","terminated","expired"},"renewal_due":{"pending_signature","expired","terminated"},"expired":set(),"terminated":set()},
      "onboarding":{"not_started":{"in_progress","cancelled"},"in_progress":{"awaiting_documents","ready_for_work","cancelled"},"awaiting_documents":{"in_progress","ready_for_work","cancelled"},"ready_for_work":{"completed"},"completed":set(),"cancelled":set()},
      "shift":{"draft":{"published","cancelled"},"published":{"assigned","cancelled"},"assigned":{"completed","cancelled"},"completed":set(),"cancelled":set()},
      "performance_review":{"draft":{"self_assessment","manager_review"},"self_assessment":{"manager_review"},"manager_review":{"calibration","acknowledged"},"calibration":{"acknowledged"},"acknowledged":{"closed"},"closed":set()},
      "training":{"planned":{"enrolled","cancelled"},"enrolled":{"in_progress","cancelled"},"in_progress":{"completed","failed"},"completed":set(),"failed":{"enrolled"},"cancelled":set()},
      "disciplinary_case":{"open":{"investigation","closed"},"investigation":{"hearing_scheduled","decision_pending","closed"},"hearing_scheduled":{"decision_pending"},"decision_pending":{"warning_issued","closed"},"warning_issued":{"appealed","closed"},"appealed":{"decision_pending","closed"},"closed":set()},
      "statutory_filing":{"draft":{"review"},"review":{"draft","approved"},"approved":{"ready_to_submit","draft"},"ready_to_submit":{"submitted"},"submitted":{"accepted","rejected"},"rejected":{"draft"},"accepted":{"payment_pending","paid","reconciled"},"payment_pending":{"paid"},"paid":{"reconciled"},"reconciled":set()},
      "payment_instruction":{"draft":{"approved"},"approved":{"queued","draft"},"queued":{"sent","failed"},"sent":{"confirmed","failed"},"failed":{"queued","reversed"},"confirmed":{"reversed"},"reversed":set()}
    }
    if payload.status not in graph[kind].get(row.status,set()):
        raise HTTPException(409,f"Invalid transition from {row.status} to {payload.status}")
    if kind == "contract" and payload.status == "active":
        signature = row.payload or {}
        if not (
            isinstance(signature.get("signed_contract_url"), str)
            and signature["signed_contract_url"].startswith("https://")
            and signature.get("signed_at") and signature.get("signed_by")
        ):
            raise HTTPException(409, "A verified HTTPS signed-contract reference and signer details are required before activation")
    role=(membership.role or "").lower()
    sole_admin_exception = False
    if kind in {"statutory_filing","payment_instruction"} and payload.status == "approved":
        sole_admin_exception = role == "org_admin" and is_single_member_organization(db,membership)
        if user.id == row.created_by and not sole_admin_exception:
            raise HTTPException(409,"A different authorized reviewer must approve this filing or payment instruction")
        if role not in {"org_admin","payroll_approver","accountant","payroll_manager"}:
            raise HTTPException(403,"Your role cannot approve statutory filings or payment instructions")
    if kind == "statutory_filing" and payload.status in {"ready_to_submit","submitted","accepted","rejected","paid","reconciled"}:
        if role not in {"org_admin","payroll_payment","accountant","payroll_manager"}:
            raise HTTPException(403,"A payroll/compliance operator must record statutory submission and settlement")
    if kind == "statutory_filing" and payload.status in {"accepted", "rejected", "paid", "reconciled"}:
        raise HTTPException(
            409,
            "Statutory acceptance and payment states can only be set by a verified KRA/NSSF/SHA provider receipt callback; manual status changes are disabled.",
        )
    if kind == "payment_instruction" and payload.status == "confirmed":
        raise HTTPException(
            409,
            "Payment confirmation requires provider-authenticated bank evidence or an independently reconciled bank statement; manual confirmation is disabled.",
        )
    if kind == "payment_instruction" and payload.status in {"queued","sent","confirmed","failed","reversed"}:
        if role not in {"org_admin","payroll_payment"}:
            raise HTTPException(403,"Only an authorized payroll payment operator may process payment instructions")
    row.status=payload.status
    if kind == "contract" and payload.status == "active":
        # Only the signed, approved contract is released to employee self-service.
        row.employee_visible = True
    row.updated_by=user.id; row.updated_at=datetime.now(timezone.utc)
    _audit(db,user,membership.organization_id,kind+".status_changed",kind,row.id,payload.reason + ("; sole-member organisation-admin exception" if sole_admin_exception else ""))
    db.commit(); db.refresh(row); return _out(row, include_compensation=_can_view_compensation(membership))

@router.post("/workforce/contracts/{record_id}/signature")
def record_contract_signature(
    record_id: int,
    payload: ContractSignatureIn,
    membership=Depends(active_membership),
    user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_hr_write(membership)
    if not _can_view_compensation(membership):
        raise HTTPException(403, "Contract signature administration requires authorized HR compensation access")
    contract = _scope(db, membership, "contract", record_id).with_for_update().first()
    if contract is None:
        raise HTTPException(404, "Contract not found")
    if contract.status != "pending_signature":
        raise HTTPException(409, "Only a contract pending signature can receive signature evidence")
    if (contract.payload or {}).get("signed_contract_url"):
        raise HTTPException(409, "Signature evidence is already recorded and cannot be overwritten")
    contract.payload = {
        **(contract.payload or {}),
        "signed_contract_url": payload.signed_contract_url,
        "signed_at": payload.signed_at.astimezone(timezone.utc).isoformat(),
        "signed_by": payload.signed_by,
        "signature_recorded_by": user.id,
    }
    contract.updated_by = user.id
    contract.updated_at = datetime.now(timezone.utc)
    _audit(db, user, membership.organization_id, "hr.contract.signature_recorded", "contract", contract.id,
           "Signed contract evidence recorded; activation requires a separate lifecycle decision")
    db.commit()
    db.refresh(contract)
    return _out(contract)


def _hr_onboarding_fernet():
    secret=(settings.secret_key or "").strip()
    if len(secret)<32:
        raise HTTPException(503,"HR onboarding profile encryption is not configured")
    key=base64.urlsafe_b64encode(hashlib.sha256(("onecore-hr-onboarding-v1:"+secret).encode("utf-8")).digest())
    return Fernet(key)


def _encrypt_hr_onboarding_profile(payload: dict) -> str:
    import json
    return _hr_onboarding_fernet().encrypt(
        json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
    ).decode("ascii")


def _decrypt_hr_onboarding_profile(ciphertext: str) -> dict:
    import json
    try:
        return json.loads(_hr_onboarding_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8"))
    except (InvalidToken, ValueError, UnicodeError) as exc:
        raise HTTPException(503,"Stored employee onboarding profile cannot be decrypted; verify the API secret configuration") from exc


def _pending_onboarding_employee_for_user(db, membership, user):
    """Resolve only the pending employee whose verified login email matches this account."""
    email=(user.email or "").strip().casefold()
    if not email:
        raise HTTPException(404, "No pending onboarding profile is linked to this account")
    query=db.query(HREmployee).filter(
        HREmployee.organization_id==membership.organization_id,
        HREmployee.employment_status=="pending_onboarding",
        func.lower(HREmployee.email)==email,
    )
    allowed=branch_scope_ids(membership)
    if allowed is not None:
        query=query.filter(or_(HREmployee.branch_id.is_(None), HREmployee.branch_id.in_(allowed)))
    rows=query.limit(2).all()
    if not rows:
        raise HTTPException(404, "No pending onboarding profile is linked to this account")
    if len(rows)>1:
        raise HTTPException(409, "More than one pending employee profile uses this account email; contact HR")
    return rows[0]


@router.get("/self-service/onboarding")
def get_employee_self_service_onboarding(membership=Depends(active_membership),
    user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(membership, "read")
    employee=_pending_onboarding_employee_for_user(db,membership,user)
    record=db.query(HRWorkforceRecord).filter_by(
        organization_id=membership.organization_id,employee_id=employee.id,record_type="onboarding"
    ).first()
    encrypted=(record.payload or {}).get("employee_profile_encrypted","") if record else ""
    profile=_decrypt_hr_onboarding_profile(encrypted) if encrypted else {}
    docs=db.query(HREmployeeOnboardingDocument).filter_by(
        organization_id=membership.organization_id,employee_id=employee.id
    ).order_by(HREmployeeOnboardingDocument.created_at.desc()).all()
    latest={}
    for doc in docs:
        latest.setdefault(doc.document_type,doc)
    return {
        "employee":{"id":employee.id,"employee_number":employee.employee_number,
            "first_name":employee.first_name,"last_name":employee.last_name,"email":employee.email,
            "phone":employee.phone,"employment_status":employee.employment_status},
        "profile":profile,
        "required_documents":["national_id","kra_pin_certificate","sha_certificate","nssf_certificate"],
        "documents":[{"document_type":key,"status":row.status,"uploaded_at":row.created_at.isoformat(),
            "review_note":row.review_note} for key,row in latest.items()],
    }


@router.put("/self-service/onboarding")
def save_employee_self_service_onboarding(payload: EmployeeOnboardingProfileIn,
    membership=Depends(active_membership),user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_permission(membership,"read")
    employee=_pending_onboarding_employee_for_user(db,membership,user)
    record=db.query(HRWorkforceRecord).filter_by(
        organization_id=membership.organization_id,employee_id=employee.id,record_type="onboarding"
    ).with_for_update().first()
    if not record:
        raise HTTPException(409,"The employee onboarding workflow has not been initialized by HR")
    profile={
        "phone":payload.phone,"date_of_birth":payload.date_of_birth.isoformat(),
        "residential_address":payload.residential_address,
        "emergency_contact_name":payload.emergency_contact_name,
        "emergency_contact_phone":payload.emergency_contact_phone,
        "submitted_at":datetime.now(timezone.utc).isoformat(),
    }
    data=dict(record.payload or {})
    data.pop("employee_profile",None)
    data["employee_profile_encrypted"]=_encrypt_hr_onboarding_profile(profile)
    record.payload=data
    record.updated_by=user.id
    record.updated_at=datetime.now(timezone.utc)
    employee.phone=payload.phone
    employee.updated_at=datetime.now(timezone.utc)
    _audit(db,user,membership.organization_id,"hr.employee.onboarding_profile_submitted","hr_employee",employee.id,
        "personal_details_updated=true")
    db.commit()
    return {"employee_id":employee.id,"profile":profile,"status":"saved"}


@router.post("/self-service/onboarding/documents/{document_type}",status_code=201)
async def upload_employee_onboarding_document(document_type: str,file: UploadFile=File(...),
    membership=Depends(active_membership),user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_permission(membership,"read")
    allowed_types={"national_id","kra_pin_certificate","sha_certificate","nssf_certificate"}
    if document_type not in allowed_types:
        raise HTTPException(422,"Unsupported onboarding document type")
    employee=_pending_onboarding_employee_for_user(db,membership,user)
    filename=(file.filename or "onboarding-document").replace("\\","/").split("/")[-1].strip()
    if not filename or len(filename)>180:
        raise HTTPException(422,"Invalid document filename")
    data=await file.read(10*1024*1024+1)
    if not data or len(data)>10*1024*1024:
        raise HTTPException(413,"Onboarding documents must be between 1 byte and 10 MB")
    if data.startswith(b"%PDF-"):
        content_type="application/pdf";extension=".pdf"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        content_type="image/png";extension=".png"
    elif data.startswith(b"\xff\xd8\xff"):
        content_type="image/jpeg";extension=".jpg"
    else:
        raise HTTPException(422,"Upload a valid PDF, PNG or JPEG document")
    _scan_private_upload(data)
    import hashlib
    import uuid
    digest=hashlib.sha256(data).hexdigest()
    object_key=f"organizations/{membership.organization_id}/hr-onboarding/{employee.id}/{uuid.uuid4().hex}{extension}"
    client=_private_storage_client()
    try:
        client.put_object(Bucket=settings.s3_bucket,Key=object_key,Body=data,ContentType=content_type,
            Metadata={"sha256":digest,"organization_id":str(membership.organization_id),
                "employee_id":str(employee.id),"document_type":document_type})
    except Exception:
        raise HTTPException(502,"Private document storage rejected the upload")
    managed=ManagedFile(organization_id=membership.organization_id,parent_id=None,uploaded_by=user.id,
        name=f"{document_type}-{filename}",object_key=object_key,content_type=content_type,
        size_bytes=len(data),sha256=digest,classification="restricted",scan_status="clean",is_folder=False)
    db.add(managed)
    try:
        db.flush()
        version=ManagedFileVersion(organization_id=membership.organization_id,file_id=managed.id,
            version_number=1,uploaded_by=user.id,object_key=object_key,content_type=content_type,
            size_bytes=len(data),sha256=digest,scan_status="clean")
        db.add(version)
        previous=db.query(HREmployeeOnboardingDocument).filter_by(
            organization_id=membership.organization_id,employee_id=employee.id,
            document_type=document_type).order_by(HREmployeeOnboardingDocument.created_at.desc()).first()
        if previous and previous.status=="approved":
            raise HTTPException(409,"This document has already been approved; contact HR before replacing it")
        if previous and previous.status=="pending_review":
            previous.status="superseded"
        evidence=HREmployeeOnboardingDocument(organization_id=membership.organization_id,
            branch_id=employee.branch_id,employee_id=employee.id,file_id=managed.id,
            document_type=document_type,status="pending_review",uploaded_by=user.id,
            supersedes_id=previous.id if previous else None)
        db.add(evidence)
        _audit(db,user,membership.organization_id,"hr.employee.onboarding_document_uploaded",
            "hr_employee_onboarding_document",evidence.id,
            f"employee_id={employee.id};document_type={document_type};sha256={digest}")
        db.commit()
    except Exception:
        db.rollback()
        try: client.delete_object(Bucket=settings.s3_bucket,Key=object_key)
        except Exception: pass
        raise
    return {"document_type":document_type,"status":"pending_review","file_name":managed.name,
        "sha256":digest,"message":"Document uploaded securely and is awaiting HR review"}


@router.get("/self-service/me")
def self_service_profile(membership=Depends(active_membership),user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_permission(membership,"read")
    employee=_employee_for_user(db,membership,user)
    return {"employee":{"id":employee.id,"employee_number":employee.employee_number,"first_name":employee.first_name,
        "last_name":employee.last_name,"email":employee.email,"department":employee.department,"job_title":employee.job_title,
        "hire_date":employee.hire_date.isoformat(),"employment_status":employee.employment_status},
        "visible_records":[_out(r) for r in db.query(HRWorkforceRecord).filter_by(
            organization_id=membership.organization_id,employee_id=employee.id,employee_visible=True)
            .order_by(HRWorkforceRecord.updated_at.desc()).limit(100).all()]}

@router.post("/self-service/requests",status_code=201)
def self_service_request(payload: SelfServiceRequest,membership=Depends(active_membership),user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_permission(membership,"read")
    employee=_employee_for_user(db,membership,user)
    row=HRWorkforceRecord(organization_id=membership.organization_id,branch_id=employee.branch_id,
        employee_id=employee.id,record_type="employee_request",title=payload.title,status="submitted",
        payload={"request_type":payload.request_type,"details":payload.details},employee_visible=True,
        created_by=user.id,updated_by=user.id)
    db.add(row); db.flush(); _audit(db,user,membership.organization_id,"employee_request.submitted","employee_request",row.id)
    db.commit(); db.refresh(row); return _out(row)

@router.get("/self-service/payslips")
def self_service_payslips(membership=Depends(active_membership),user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_permission(membership,"read")
    employee=_employee_for_user(db,membership,user)
    rows=(db.query(PayrollPayslip)
        .join(PayrollRun, PayrollRun.id == PayrollPayslip.payroll_run_id)
        .filter(
            PayrollPayslip.organization_id == membership.organization_id,
            PayrollPayslip.employee_id == employee.id,
            PayrollRun.organization_id == membership.organization_id,
            PayrollRun.status.in_(("approved", "paid")),
        )
        .order_by(PayrollPayslip.created_at.desc()).limit(36).all())
    return [{"id":r.id,"payroll_run_id":r.payroll_run_id,"employee_number":r.employee_number,"employee_name":r.employee_name,
        "currency":r.currency,"gross_pay":str(r.gross_pay),"total_deductions":str(r.total_deductions),"net_pay":str(r.net_pay),
        "snapshot":r.snapshot,"created_at":r.created_at.isoformat()} for r in rows]

@router.get("/self-service/payslips/{payslip_id}.pdf")
def download_self_service_payslip_pdf(
    payslip_id: int,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Download only the authenticated employee's approved payslip."""
    from io import BytesIO
    from xml.sax.saxutils import escape

    from fastapi import HTTPException
    from fastapi.responses import StreamingResponse
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    require_permission(membership, "read")
    employee = _employee_for_user(db, membership, user)
    slip = db.query(PayrollPayslip).filter_by(
        id=payslip_id, organization_id=membership.organization_id, employee_id=employee.id,
    ).first()
    if not slip:
        raise HTTPException(404, "Payslip not found")
    run = db.query(PayrollRun).filter_by(
        id=slip.payroll_run_id, organization_id=membership.organization_id,
    ).first()
    if not run or run.status not in {"approved", "paid"}:
        raise HTTPException(409, "Payslip is available only after payroll approval")
    if not can_access_branch(membership, run.branch_id):
        raise HTTPException(404, "Payslip not found")
    organization = db.query(Organization).filter_by(
        id=membership.organization_id,
    ).first()

    output = BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"Employee payslip {slip.id}", author=organization.name if organization else "Organisation",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "OneCoreEmployeePayslipTitle", parent=styles["Title"], alignment=TA_CENTER,
        fontSize=16, leading=20, spaceAfter=5 * mm,
    )
    rows = [
        ("Employee number", slip.employee_number), ("Employee name", slip.employee_name),
        ("Pay period", f"{run.period_start.isoformat()} to {run.period_end.isoformat()}"),
        ("Currency", slip.currency), ("Gross pay", slip.gross_pay),
        ("Taxable pay", slip.taxable_pay), ("PAYE", slip.paye),
        ("Employee NSSF", slip.nssf_employee), ("Employee SHIF", slip.shif_employee),
        ("Employee Housing Levy", slip.housing_levy_employee),
        ("Employee pension", slip.pension_employee), ("Total deductions", slip.total_deductions),
        ("Net pay", slip.net_pay), ("Employer NSSF", slip.nssf_employer),
        ("Employer Housing Levy", slip.housing_levy_employer),
    ]
    table = Table(
        [[Paragraph(escape(str(label)), styles["BodyText"]),
          Paragraph(escape(str(value if value is not None else "")), styles["BodyText"])]
         for label, value in rows],
        colWidths=[68 * mm, 94 * mm],
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story = [
        Paragraph(escape(organization.name if organization else "Organisation"), title_style),
        Paragraph("CONFIDENTIAL — EMPLOYEE PAYSLIP", styles["Heading2"]),
        Spacer(1, 5 * mm), table,
    ]
    from app.core.pdf_branding import organization_pdf_page
    page_brand = organization_pdf_page(db, membership.organization_id)
    document.build(story, onFirstPage=page_brand, onLaterPages=page_brand)
    output.seek(0)
    return StreamingResponse(
        output, media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="payslip-{slip.id}.pdf"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/statutory-filings/from-payroll/{run_id}",status_code=201)
def build_statutory_filing_package(run_id: int,payload: FilingPackageIn,
                                   membership=Depends(active_membership),user: User=Depends(current_user),
                                   db: Session=Depends(get_db)):
    require_permission(membership,"read")
    role=(membership.role or "").lower()
    if role not in {"org_admin","accountant","payroll_manager","payroll_approver"}:
        raise HTTPException(403,"Your role cannot prepare statutory filing packages")
    run_query=db.query(PayrollRun).filter_by(id=run_id,organization_id=membership.organization_id)
    allowed=branch_scope_ids(membership)
    if allowed is not None:
        run_query=run_query.filter(PayrollRun.branch_id.in_(allowed))
    run=run_query.first()
    if not run:
        raise HTTPException(404,"Payroll run not found")
    if run.status not in {"approved","paid"}:
        raise HTTPException(409,"Only approved or paid payroll runs can produce statutory filing packages")
    slips=db.query(PayrollPayslip).filter_by(organization_id=membership.organization_id,payroll_run_id=run.id).order_by(PayrollPayslip.employee_number).all()
    if not slips:
        raise HTTPException(409,"Payroll run has no persisted payslips")
    fields={
      "KRA":("paye","housing_levy_employee","housing_levy_employer"),
      "NSSF":("nssf_employee","nssf_employer"),
      "SHA":("shif_employee",),
    }[payload.authority]
    lines=[]
    totals={key:Decimal("0.00") for key in fields}
    for slip in slips:
        line={"employee_number":slip.employee_number,"employee_name":slip.employee_name}
        for key in fields:
            value=getattr(slip,key,None)
            line[key]=str(value or 0)
            totals[key]+=Decimal(str(value or 0))
        lines.append(line)
    package={"authority":payload.authority,"organization_id":membership.organization_id,
      "payroll_run_id":run.id,"period_start":run.period_start.date().isoformat(),
      "period_end":run.period_end.date().isoformat(),"currency":run.currency,
      "employee_count":len(lines),"totals":{k:str(v.quantize(Decimal("0.01"))) for k,v in totals.items()},
      "employee_lines":lines,"submission_mode":"manual_or_configured_provider",
      "provider_submission_status":"not_submitted"}
    row=HRWorkforceRecord(organization_id=membership.organization_id,branch_id=run.branch_id,
      record_type="statutory_filing",title=payload.authority+" statutory return "+run.period_start.strftime("%Y-%m"),
      status="draft",payload=package,employee_visible=False,created_by=user.id,updated_by=user.id)
    db.add(row); db.flush(); _audit(db,user,membership.organization_id,"statutory_filing.package_created","statutory_filing",row.id,
      "Generated from approved payroll run "+str(run.id))
    db.commit(); db.refresh(row); return _out(row)

@router.get("/self-service/leave")
def self_service_leave(membership=Depends(active_membership),user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_permission(membership,"read")
    employee=_employee_for_user(db,membership,user)
    rows=db.query(HRLeaveRequest).filter_by(organization_id=membership.organization_id,employee_id=employee.id).order_by(HRLeaveRequest.created_at.desc()).limit(100).all()
    return [{"id":r.id,"leave_type":r.leave_type,"start_date":r.start_date.date().isoformat(),
      "end_date":r.end_date.date().isoformat(),"days":str(r.days),"reason":r.reason,
      "status":r.status,"decision_note":r.decision_note} for r in rows]

def _leave_periods_overlap(existing_start, existing_end, requested_start, requested_end):
    """Inclusive date overlap; adjacent non-overlapping days remain valid."""
    return existing_start <= requested_end and existing_end >= requested_start


@router.post("/self-service/leave",status_code=201)
def self_service_submit_leave(payload: LeaveIn,membership=Depends(active_membership),user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_permission(membership,"read")
    employee=_employee_for_user(db,membership,user)
    # Serialize leave submissions for this employee before checking existing requests.
    locked_employee=db.query(HREmployee).filter_by(
        id=employee.id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not locked_employee or locked_employee.employment_status != "active":
        raise HTTPException(409,"An active employee profile is required to request leave")
    start=datetime.combine(payload.start_date,datetime.min.time(),tzinfo=timezone.utc)
    end=datetime.combine(payload.end_date,datetime.min.time(),tzinfo=timezone.utc)
    overlaps=db.query(HRLeaveRequest).filter(
        HRLeaveRequest.organization_id == membership.organization_id,
        HRLeaveRequest.employee_id == employee.id,
        HRLeaveRequest.status.in_(("pending","approved")),
        HRLeaveRequest.start_date <= end,
        HRLeaveRequest.end_date >= start,
    ).first()
    if overlaps:
        raise HTTPException(409,"This leave period overlaps an existing pending or approved request")
    row=HRLeaveRequest(organization_id=membership.organization_id,branch_id=employee.branch_id,
      employee_id=employee.id,leave_type=payload.leave_type,
      start_date=start,end_date=end,
      days=payload.days,reason=payload.reason,status="pending",requested_by=user.id)
    db.add(row); db.flush()
    _audit(db,user,membership.organization_id,"hr.leave.self_service_submitted","hr_leave_request",row.id,
      "employee_id="+str(employee.id)+"; period="+payload.start_date.isoformat()+".."+payload.end_date.isoformat())
    db.commit(); db.refresh(row)
    return {"id":row.id,"employee_id":employee.id,"leave_type":row.leave_type,
      "start_date":row.start_date.date().isoformat(),"end_date":row.end_date.date().isoformat(),
      "days":str(row.days),"status":row.status}

@router.get("/workforce/interviewers")
def list_candidate_interviewers(
    membership=Depends(active_membership),
    db: Session=Depends(get_db),
):
    require_hr_read(membership)
    eligible_roles = {"org_admin", "branch_admin", "hr_admin", "hr_manager"}
    rows = (
        db.query(Membership, User)
        .join(User, User.id == Membership.user_id)
        .filter(
            Membership.organization_id == membership.organization_id,
            Membership.is_active.is_(True),
            Membership.role.in_(eligible_roles),
            User.is_active.is_(True),
        )
        .order_by(User.full_name.asc(), User.id.asc())
        .all()
    )
    allowed_branches = branch_scope_ids(membership)
    if allowed_branches is not None:
        rows = [
            (member, person) for member, person in rows
            if any(can_access_branch(member, branch_id) for branch_id in allowed_branches)
        ]
    return [
        {"id": member.user_id, "user_id": member.user_id, "name": person.full_name, "role": member.role}
        for member, person in rows
    ]


@router.post("/workforce/onboarding/{record_id}/checklist", status_code=201)
def add_onboarding_checklist_item(
    record_id: int,
    payload: OnboardingChecklistItemIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_hr_write(membership)
    onboarding = _scope(db, membership, "onboarding", record_id).with_for_update().first()
    if onboarding is None:
        raise HTTPException(404, "Onboarding record not found")
    if onboarding.status in {"completed", "cancelled"}:
        raise HTTPException(409, "Closed onboarding records cannot accept checklist items")
    data = dict(onboarding.payload or {})
    checklist = data.get("checklist", [])
    if not isinstance(checklist, list) or any(not isinstance(entry, dict) for entry in checklist):
        raise HTTPException(409, "Onboarding checklist data is invalid")
    if payload.assigned_user_id is not None:
        assigned = db.query(Membership).join(
            User, User.id == Membership.user_id,
        ).filter(
            Membership.organization_id == membership.organization_id,
            Membership.user_id == payload.assigned_user_id,
            Membership.is_active.is_(True),
            User.is_active.is_(True),
        ).first()
        eligible_assignee_roles = {
            "org_admin", "branch_admin", "manager", "accountant", "hr_admin",
            "hr_manager", "payroll_manager", "payroll_approver", "payroll_payment",
        }
        if assigned is None or (assigned.role or "").lower() not in eligible_assignee_roles:
            raise HTTPException(422, "Checklist assignee must be an active tenant member with HR read and update access")
        if not can_access_branch(assigned, onboarding.branch_id):
            raise HTTPException(422, "Checklist assignee is not assigned to the onboarding branch")
    item = {
        "id": str(uuid4()), "title": payload.title, "assigned_user_id": payload.assigned_user_id,
        "due_date": payload.due_date.isoformat() if payload.due_date else None,
        "completed": False, "notes": "", "created_by": user.id,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    checklist.append(item)
    onboarding.payload = {**data, "checklist": checklist}
    onboarding.updated_by = user.id
    onboarding.updated_at = datetime.now(timezone.utc)
    _audit(db, user, membership.organization_id, "hr.onboarding.checklist_item_added",
           "onboarding", onboarding.id, f"item_id={item['id']};assigned_user_id={payload.assigned_user_id}")
    if payload.assigned_user_id is not None:
        from app.api.workflow_engine import _queue_notification
        _queue_notification(
            db, organization_id=membership.organization_id, branch_id=onboarding.branch_id,
            created_by=user.id, notification_type="hr_onboarding_checklist_assigned",
            title="Onboarding task assigned", message=f"{onboarding.title}: {payload.title}",
            recipient_user_ids=[payload.assigned_user_id], instance_id=None, module_key="hr",
        )
    db.commit()
    db.refresh(onboarding)
    return _out(onboarding)


@router.patch("/workforce/onboarding/{record_id}/checklist/{item_id}")
def update_onboarding_checklist_item(
    record_id: int,
    item_id: str,
    payload: OnboardingChecklistUpdateIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_permission(membership, "update")
    require_hr_read(membership)
    onboarding = _scope(db, membership, "onboarding", record_id).with_for_update().first()
    if onboarding is None:
        raise HTTPException(404, "Onboarding record not found")
    if onboarding.status in {"completed", "cancelled"}:
        raise HTTPException(409, "Closed onboarding records cannot be changed")
    data = dict(onboarding.payload or {})
    checklist = data.get("checklist", [])
    if not isinstance(checklist, list) or any(not isinstance(entry, dict) for entry in checklist):
        raise HTTPException(409, "Onboarding checklist data is invalid")
    item = next((entry for entry in checklist if entry.get("id") == item_id), None)
    if item is None:
        raise HTTPException(404, "Onboarding checklist item not found")
    privileged = (membership.role or "").lower() in {"org_admin", "branch_admin", "hr_admin", "hr_manager"}
    if item.get("assigned_user_id") != user.id and not privileged:
        raise HTTPException(403, "Only the assigned member or an HR administrator can update this checklist item")
    item["completed"] = payload.completed
    item["notes"] = payload.notes
    item["updated_by"] = user.id
    item["updated_at"] = datetime.now(timezone.utc).isoformat()
    onboarding.payload = {**data, "checklist": checklist}
    onboarding.updated_by = user.id
    onboarding.updated_at = datetime.now(timezone.utc)
    _audit(db, user, membership.organization_id, "hr.onboarding.checklist_item_updated",
           "onboarding", onboarding.id, f"item_id={item_id};completed={payload.completed}")
    db.commit()
    db.refresh(onboarding)
    return _out(onboarding)


@router.get("/workforce/assignees")
def list_workforce_assignees(
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Return active same-tenant members who can receive branch-scoped HR tasks."""
    require_hr_read(membership)
    rows = (
        db.query(Membership, User)
        .join(User, User.id == Membership.user_id)
        .filter(
            Membership.organization_id == membership.organization_id,
            Membership.is_active.is_(True),
            User.is_active.is_(True),
        )
        .order_by(User.full_name.asc(), User.id.asc())
        .all()
    )
    allowed_branches = branch_scope_ids(membership)
    if allowed_branches is not None:
        rows = [
            (member, person) for member, person in rows
            if any(can_access_branch(member, branch_id) for branch_id in allowed_branches)
        ]
    return [
        {"user_id": member.user_id, "name": person.full_name, "role": member.role,
         "branch_scope": member.branch_scope}
        for member, person in rows
    ]


@router.post("/workforce/candidates/{candidate_id}/interviews", status_code=201)
def schedule_candidate_interview(candidate_id: int, payload: InterviewIn,
    membership=Depends(active_membership), user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_hr_write(membership)
    candidate=_scope(db,membership,"candidate",candidate_id).with_for_update().first()
    if not candidate: raise HTTPException(404,"Candidate not found")
    if candidate.status not in {"shortlisted","interview"}:
        raise HTTPException(409,"Only shortlisted or interviewing candidates can be scheduled")
    if not can_access_branch(membership,candidate.branch_id): raise HTTPException(404,"Candidate not found")
    start=payload.starts_at.astimezone(timezone.utc); end=payload.ends_at.astimezone(timezone.utc)
    active={"scheduled","confirmed"}
    candidate_conflict=db.query(HRInterview).filter(
        HRInterview.organization_id==membership.organization_id,
        HRInterview.candidate_record_id==candidate.id, HRInterview.status.in_(active),
        HRInterview.starts_at < end, HRInterview.ends_at > start).first()
    if candidate_conflict: raise HTTPException(409,"Candidate already has an interview during this time")
    # Lock interviewer identities in deterministic order so overlapping bookings
    # across different candidates cannot race each other.
    locked_users=db.query(User).filter(User.id.in_(sorted(payload.interviewer_user_ids))).order_by(User.id).with_for_update().all()
    if len(locked_users) != len(payload.interviewer_user_ids) or any(not interviewer.is_active for interviewer in locked_users):
        raise HTTPException(422,"Every interviewer must be an active user")
    for interviewer_id in payload.interviewer_user_ids:
        member=db.query(Membership).filter_by(organization_id=membership.organization_id,user_id=interviewer_id,is_active=True).first()
        if not member: raise HTTPException(422,"Every interviewer must be an active member of this organization")
        if (member.role or "").lower() not in {"org_admin","branch_admin","hr_admin","hr_manager"}:
            raise HTTPException(422,"Every interviewer must have an authorized HR or organization role")
        conflict=(db.query(HRInterviewPanelist).join(HRInterview,HRInterview.id==HRInterviewPanelist.interview_id)
            .filter(HRInterviewPanelist.organization_id==membership.organization_id,
                HRInterviewPanelist.user_id==interviewer_id,HRInterview.status.in_(active),
                HRInterview.starts_at < end,HRInterview.ends_at > start).first())
        if conflict: raise HTTPException(409,"An interviewer already has an interview during this time")
        interviewer_scope=branch_scope_ids(member)
        if interviewer_scope is not None and (candidate.branch_id is None or candidate.branch_id not in interviewer_scope):
            raise HTTPException(422,"Interviewer is not assigned to the candidate's branch")
    interview=HRInterview(organization_id=membership.organization_id,branch_id=candidate.branch_id,
        candidate_record_id=candidate.id,stage=payload.stage,starts_at=start,ends_at=end,
        timezone_name=payload.timezone_name,location=payload.location.strip(),meeting_url=payload.meeting_url.strip(),
        status="scheduled",created_by=user.id,updated_by=user.id)
    db.add(interview); db.flush()
    for interviewer_id in payload.interviewer_user_ids:
        db.add(HRInterviewPanelist(organization_id=membership.organization_id,branch_id=candidate.branch_id,
            interview_id=interview.id,user_id=interviewer_id))
    if candidate.status=="shortlisted": candidate.status="interview"; candidate.updated_by=user.id
    _audit(db,user,membership.organization_id,"hr.interview.scheduled","hr_interview",interview.id,
        f"candidate_id={candidate.id};stage={payload.stage};panel={payload.interviewer_user_ids}")
    from app.api.workflow_engine import _queue_notification
    _queue_notification(db,organization_id=membership.organization_id,branch_id=candidate.branch_id,
        created_by=user.id,notification_type="hr_candidate_interview_scheduled",
        title="Candidate interview scheduled",
        message=f"{candidate.title}: interview scheduled for {start.isoformat()} to {end.isoformat()}",
        recipient_user_ids=payload.interviewer_user_ids,instance_id=None,module_key="hr")
    db.commit(); db.refresh(interview)
    return {"id":interview.id,"candidate_id":candidate.id,"stage":interview.stage,"starts_at":interview.starts_at.isoformat(),
        "ends_at":interview.ends_at.isoformat(),"timezone":interview.timezone_name,"status":interview.status,
        "interviewer_user_ids":payload.interviewer_user_ids}


@router.post("/workforce/candidates/{record_id}/interviews/{interview_id}/outcome")
def record_candidate_interview_outcome(
    record_id: int,
    interview_id: str,
    payload: CandidateInterviewOutcomeIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_hr_write(membership)
    candidate = _scope(db, membership, "candidate", record_id).with_for_update().first()
    if candidate is None:
        raise HTTPException(404, "Candidate not found")
    if candidate.status != "interview":
        raise HTTPException(409, "Candidate stage changed; interview outcome cannot be recorded")
    stored_interviews = (candidate.payload or {}).get("interviews", [])
    if not isinstance(stored_interviews, list):
        raise HTTPException(409, "Candidate interview history is invalid; ask an administrator to review the record")
    interviews = list(stored_interviews)
    interview = next((item for item in interviews if item.get("id") == interview_id), None)
    if interview is None:
        raise HTTPException(404, "Candidate interview not found")
    if interview.get("status") != "scheduled":
        raise HTTPException(409, "Only scheduled interviews can receive an outcome")
    if user.id not in interview.get("interviewer_user_ids", []) and (membership.role or "").lower() not in {"org_admin", "hr_admin", "hr_manager"}:
        raise HTTPException(403, "Only an assigned interviewer or HR administrator can record the outcome")
    interview["status"] = "completed"
    interview["outcome"] = payload.outcome
    interview["feedback"] = payload.feedback.strip()
    interview["completed_at"] = datetime.now(timezone.utc).isoformat()
    candidate.payload = {**(candidate.payload or {}), "interviews": interviews}
    # A panel may contain multiple scheduled interviews. Do not reject a
    # candidate while another scheduled interview is still outstanding.
    all_interviews_completed = bool(interviews) and all(
        item.get("status") == "completed" for item in interviews
    )
    if all_interviews_completed and any(
        item.get("outcome") == "failed" for item in interviews
    ):
        candidate.status = "rejected"
    candidate.updated_by = user.id
    candidate.updated_at = datetime.now(timezone.utc)
    _audit(db, user, membership.organization_id, "candidate.interview_outcome_recorded", "candidate", candidate.id,
           f"interview_id={interview_id};outcome={payload.outcome};feedback_length={len(payload.feedback.strip())}")
    from app.api.workflow_engine import _queue_notification
    _queue_notification(
        db, organization_id=membership.organization_id, branch_id=candidate.branch_id,
        created_by=user.id, notification_type="hr_candidate_interview_outcome",
        title="Candidate interview outcome recorded",
        message=f"{candidate.title}: interview outcome is {payload.outcome}",
        recipient_user_ids=[candidate.created_by], instance_id=None, module_key="hr",
    )
    db.commit()
    db.refresh(candidate)
    return _out(candidate)


@router.post("/workforce/candidates/{record_id}/hire",status_code=201)
def hire_candidate(record_id: int,payload: HireFromAcceptedOfferIn,membership=Depends(active_membership),
                   user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_hr_write(membership)
    if not _can_view_compensation(membership):
        raise HTTPException(403, "Hiring from an accepted offer requires authorized HR compensation access")
    candidate=_scope(db,membership,"candidate",record_id).with_for_update().first()
    if not candidate: raise HTTPException(404,"Candidate not found")
    if candidate.status != "offer_accepted":
        raise HTTPException(409,"Candidate must accept a valid offer before employee creation")
    accepted_offer=db.query(HROffer).filter_by(
        organization_id=membership.organization_id,candidate_record_id=candidate.id,status="accepted"
    ).with_for_update().first()
    if not accepted_offer:
        raise HTTPException(409,"An accepted offer record is required before hiring")
    if accepted_offer.valid_until < date.today():
        raise HTTPException(409,"Accepted offer has expired")
    if not payload.email:
        raise HTTPException(422,"A work email is required to link the employee self-service account")
    if payload.branch_id is not None and payload.branch_id != accepted_offer.branch_id:
        raise HTTPException(422,"Employee branch must match the accepted offer")
    branch_id=accepted_offer.branch_id
    allowed=branch_scope_ids(membership)
    if allowed is not None:
        if branch_id is None:
            if len(allowed)==1:
                branch_id=allowed[0]
            else:
                raise HTTPException(422,"The accepted offer must specify an authorized branch before hiring")
        elif branch_id not in allowed:
            raise HTTPException(404,"Branch not found")
    branch_or_404(db,membership,branch_id)
    offer_employment_type={"permanent":"permanent","fixed_term":"contract",
        "probationary":"contract","temporary":"contract","casual":"casual"}[accepted_offer.employment_type]
    manager_employee_id = accepted_offer.reporting_manager_employee_id
    _validate_employee_manager(db, membership.organization_id, branch_id, manager_employee_id)
    department_record = None
    if accepted_offer.department:
        department_candidates = db.query(Record).filter_by(
            organization_id=membership.organization_id, module_key="hr", record_type="department"
        ).all()
        department_record = next((
            item for item in department_candidates
            if (item.data or {}).get("is_active", True)
            and str((item.data or {}).get("name", "")).strip().casefold() == accepted_offer.department.strip().casefold()
            and item.branch_id in {None, branch_id}
        ), None)
    if department_record:
        _validate_employee_department(db, membership.organization_id, branch_id, department_record.id)
    employee=HREmployee(organization_id=membership.organization_id,branch_id=branch_id,
      employee_number=payload.employee_number,first_name=payload.first_name,last_name=payload.last_name,
      email=payload.email,phone=payload.phone,
      department=(department_record.data or {}).get("name", accepted_offer.department) if department_record else accepted_offer.department,
      department_record_id=department_record.id if department_record else None,
      manager_employee_id=manager_employee_id, job_title=accepted_offer.position,
      employment_type=offer_employment_type,hire_date=datetime.combine(payload.hire_date,datetime.min.time(),tzinfo=timezone.utc),
      base_salary=accepted_offer.salary,currency=accepted_offer.currency,
      recurring_allowances={k:str(v) for k,v in payload.recurring_allowances.items()},
      recurring_benefits={k:str(v) for k,v in payload.recurring_benefits.items()},
      pension_contribution=payload.pension_contribution,scheduled_minutes_per_day=payload.scheduled_minutes_per_day,
      overtime_multiplier=payload.overtime_multiplier,employment_status="pending_onboarding",created_by=user.id)
    db.add(employee)
    try:
        db.flush()
        candidate.employee_id=employee.id
        candidate.status="hired"
        candidate.updated_by=user.id
        candidate.updated_at=datetime.now(timezone.utc)
        onboarding=HRWorkforceRecord(organization_id=membership.organization_id,branch_id=branch_id,
          employee_id=employee.id,record_type="onboarding",
          title="Onboarding - "+payload.first_name+" "+payload.last_name,status="not_started",
          payload={"checklist":_default_onboarding_checklist(user.id)},
          employee_visible=True,created_by=user.id,updated_by=user.id)
        db.add(onboarding); db.flush()
        contract=HRWorkforceRecord(
          organization_id=membership.organization_id,branch_id=branch_id,employee_id=employee.id,
          record_type="contract",title="Employment contract - "+payload.first_name+" "+payload.last_name,
          status="draft",payload={
            "employee_number":payload.employee_number,"employment_type":accepted_offer.employment_type,
            "job_title":accepted_offer.position,"department":accepted_offer.department,
            "start_date":payload.hire_date.isoformat(),"agreed_salary":str(accepted_offer.salary),
            "currency":accepted_offer.currency,"signed_contract_url":"","source_candidate_id":candidate.id,
            "source_offer_id":accepted_offer.id,
          },employee_visible=False,created_by=user.id,updated_by=user.id,
        )
        db.add(contract); db.flush()
        onboarding_tasks=[
          ("employment_contract","Approve and accept employment contract"),
          ("identity_employment_documents","Verify identity and employment documents"),
          ("bank_payment_details","Verify bank and payment information"),
          ("tax_statutory_information","Verify tax and statutory information"),
          ("department_branch_manager_assignment","Confirm department, branch and reporting manager"),
          ("equipment_issuance","Record equipment issuance"),
          ("system_account_provisioning","Provision and verify employee system account"),
          ("policy_acknowledgement","Record policy acknowledgement"),
          ("induction_role_training","Complete induction and role training"),
        ]
        for task_code,title in onboarding_tasks:
            db.add(HROnboardingTask(organization_id=membership.organization_id,branch_id=branch_id,
                employee_id=employee.id,task_code=task_code,title=title,required=True,
                assigned_to_user_id=user.id,status="pending",created_by=user.id))
        _audit(db,user,membership.organization_id,"candidate.hired","candidate",candidate.id,
          "Created employee profile "+str(employee.id)+", onboarding record "+str(onboarding.id)+
          ", draft contract "+str(contract.id)+" and required onboarding tasks from accepted offer "+str(accepted_offer.id))
        _audit(db,user,membership.organization_id,"hr.employee.created_from_recruitment","hr_employee",employee.id,
          "Hired from applicant record "+str(candidate.id))
        _audit(db,user,membership.organization_id,"hr.contract.created_from_recruitment","contract",contract.id,
          "Draft contract uses accepted offer terms and requires review and signature before activation")
        db.commit()
    except Exception as exc:
        db.rollback()
        from sqlalchemy.exc import IntegrityError
        if isinstance(exc,IntegrityError):
            raise HTTPException(409,"Employee number already exists in this organization")
        raise
    db.refresh(employee)
    return {"candidate_id":candidate.id,"employee_id":employee.id,"employee_number":employee.employee_number,
      "employment_status":employee.employment_status,"onboarding_status":"pending",
      "message":"Employee profile created from the accepted offer; self-service access remains disabled until required onboarding tasks are completed and independently activated"}


@router.post("/workforce/candidates/{candidate_id}/offers", status_code=201)
def issue_candidate_offer(candidate_id: int, payload: OfferCreateIn,
    membership=Depends(active_membership), user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_hr_write(membership)
    if not _can_view_compensation(membership):
        raise HTTPException(403, "Issuing employment offers requires authorized HR compensation access")
    candidate=_scope(db,membership,"candidate",candidate_id).with_for_update().first()
    if not candidate: raise HTTPException(404,"Candidate not found")
    if candidate.status not in {"shortlisted","interview"}:
        raise HTTPException(409,"Only shortlisted or interviewed candidates may receive an offer")
    branch_id=payload.branch_id or candidate.branch_id
    if not can_access_branch(membership,branch_id): raise HTTPException(404,"Candidate not found")
    branch_or_404(db,membership,branch_id)
    if payload.reporting_manager_employee_id is not None:
        manager=db.query(HREmployee).filter_by(id=payload.reporting_manager_employee_id,
            organization_id=membership.organization_id,employment_status="active").first()
        if not manager or manager.branch_id not in {None, branch_id} or (
            manager.branch_id is not None and not can_access_branch(membership, manager.branch_id)
        ):
            raise HTTPException(404,"Reporting manager not found")
    pending=db.query(HROffer).filter_by(organization_id=membership.organization_id,
        candidate_record_id=candidate.id,status="pending_acceptance").first()
    if pending:
        raise HTTPException(409,"Candidate already has an outstanding offer")
    contract=None
    if payload.contract_file_id is not None:
        contract=db.query(ManagedFile).filter_by(id=payload.contract_file_id,
            organization_id=membership.organization_id,deleted_at=None,is_folder=False,scan_status="clean").first()
        if not contract or contract.classification not in {"confidential","restricted"} or contract.content_type!="application/pdf":
            raise HTTPException(422,"Attach a tenant-owned, malware-cleared confidential or restricted PDF contract")
    row=HROffer(organization_id=membership.organization_id,branch_id=branch_id,
        candidate_record_id=candidate.id,position=payload.position,department=payload.department,
        salary=payload.salary,currency=payload.currency,employment_type=payload.employment_type,
        valid_until=payload.valid_until,benefits=payload.benefits,
        reporting_manager_employee_id=payload.reporting_manager_employee_id,
        contract_file_id=contract.id if contract else None,
        contract_sha256=contract.sha256 if contract else "",
        terms_version=payload.terms_version or "",terms_text=payload.terms_text or "",
        status="pending_acceptance",issued_by=user.id)
    db.add(row);db.flush();candidate.status="offered";candidate.updated_by=user.id;candidate.updated_at=datetime.now(timezone.utc)
    _audit(db,user,membership.organization_id,"hr.candidate.offer_issued","hr_job_offer",row.id,
        "candidate_id="+str(candidate.id)+";valid_until="+payload.valid_until.isoformat())
    db.commit();db.refresh(row)
    return {"id":row.id,"candidate_record_id":row.candidate_record_id,"position":row.position,
        "department":row.department,"salary":str(row.salary),"currency":row.currency,
        "employment_type":row.employment_type,"valid_until":row.valid_until.isoformat(),"status":row.status}


@router.post("/workforce/offers/{offer_id}/contract")
def attach_offer_contract(offer_id: int, payload: OfferContractIn,
    membership=Depends(active_membership), user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_hr_write(membership)
    if not _can_view_compensation(membership):
        raise HTTPException(403, "Attaching employment contracts requires authorized HR compensation access")
    offer=db.query(HROffer).filter_by(id=offer_id, organization_id=membership.organization_id).with_for_update().first()
    if not offer or not can_access_branch(membership, offer.branch_id):
        raise HTTPException(404, "Offer not found")
    if offer.status != "pending_acceptance" or offer.accepted_at is not None:
        raise HTTPException(409, "A contract can only be attached to an outstanding offer")
    document=db.query(ManagedFile).filter_by(
        id=payload.contract_file_id, organization_id=membership.organization_id,
        deleted_at=None, is_folder=False, scan_status="clean",
    ).first()
    if not document or document.classification not in {"confidential", "restricted"} or document.content_type != "application/pdf":
        raise HTTPException(422, "Attach a tenant-owned, malware-cleared confidential or restricted PDF contract")
    offer.contract_file_id=document.id
    offer.contract_sha256=document.sha256
    offer.terms_version=payload.terms_version
    offer.terms_text=payload.terms_text.strip()
    offer.updated_at=datetime.now(timezone.utc)
    _audit(db,user,membership.organization_id,"hr.candidate.offer_contract_attached","hr_job_offer",offer.id,
        "terms_version="+payload.terms_version+";contract_sha256="+document.sha256)
    db.commit()
    return {"offer_id":offer.id,"contract_file_id":document.id,"terms_version":offer.terms_version,
        "contract_sha256":offer.contract_sha256,"status":"attached"}


@router.get("/self-service/offers")
def list_my_candidate_offers(membership=Depends(active_membership),user: User=Depends(current_user),
    db: Session=Depends(get_db)):
    require_permission(membership,"read")
    email=(user.email or "").strip().casefold()
    candidates=_scope(db,membership,"candidate").all()
    candidate_ids={row.id for row in candidates if (
        ((row.payload or {}).get("Candidate email") or (row.payload or {}).get("candidate_email") or
         (row.payload or {}).get("email") or "").strip().casefold()==email)}
    if not candidate_ids: return []
    query=db.query(HROffer).filter(
        HROffer.organization_id==membership.organization_id,
        HROffer.candidate_record_id.in_(candidate_ids),
        HROffer.status=="pending_acceptance")
    allowed=branch_scope_ids(membership)
    if allowed is not None: query=query.filter(HROffer.branch_id.in_(allowed))
    offers=query.order_by(HROffer.created_at.desc()).all()
    return [{"id":offer.id,"title":"Employment offer - "+offer.position,"position":offer.position,
        "department":offer.department,"salary":str(offer.salary),"currency":offer.currency,
        "employment_type":offer.employment_type,"valid_until":offer.valid_until.isoformat(),
        "benefits":offer.benefits or {},"status":offer.status,
        "contract_file_id":offer.contract_file_id,"contract_sha256":offer.contract_sha256,
        "terms_version":offer.terms_version,"terms_text":offer.terms_text} for offer in offers
        if offer.valid_until>=date.today()]


@router.get("/self-service/offers/{offer_id}/contract")
def download_my_offer_contract(offer_id: int, membership=Depends(active_membership),
    user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(membership, "read")
    offer=db.query(HROffer).filter_by(id=offer_id, organization_id=membership.organization_id,
        status="pending_acceptance").first()
    if not offer or not can_access_branch(membership, offer.branch_id):
        raise HTTPException(404, "Offer not found")
    candidate=_scope(db,membership,"candidate",offer.candidate_record_id).first()
    if not candidate:
        raise HTTPException(404, "Offer not found")
    applicant_email=((candidate.payload or {}).get("Candidate email") or
        (candidate.payload or {}).get("candidate_email") or (candidate.payload or {}).get("email") or "")
    if applicant_email.strip().casefold() != (user.email or "").strip().casefold():
        raise HTTPException(404, "Offer not found")
    document=db.query(ManagedFile).filter_by(id=offer.contract_file_id,
        organization_id=membership.organization_id, deleted_at=None, is_folder=False, scan_status="clean").first()
    if not document or document.sha256 != offer.contract_sha256 or document.content_type != "application/pdf":
        raise HTTPException(404, "Contract not found")
    try:
        url=_private_storage_client().generate_presigned_url("get_object", Params={
            "Bucket": settings.s3_bucket, "Key": document.object_key,
            "ResponseContentDisposition": 'attachment; filename="employment-contract.pdf"',
        }, ExpiresIn=300)
    except Exception:
        raise HTTPException(502, "Private contract storage could not issue a download link")
    return {"url":url,"expires_in":300,"terms_version":offer.terms_version}


@router.post("/workforce/offers/{offer_id}/accept")
@router.post("/self-service/offers/{offer_id}/accept")
def accept_candidate_offer(offer_id: int,payload: OfferAcceptanceIn,
    membership=Depends(active_membership),user: User=Depends(current_user),db: Session=Depends(get_db)):
    offer=db.query(HROffer).filter_by(id=offer_id,organization_id=membership.organization_id).with_for_update().first()
    if not offer or not can_access_branch(membership,offer.branch_id): raise HTTPException(404,"Offer not found")
    if offer.status!="pending_acceptance": raise HTTPException(409,"Offer is no longer awaiting acceptance")
    if not offer.contract_file_id or not offer.contract_sha256 or not offer.terms_version or not offer.terms_text:
        raise HTTPException(409, "HR has not attached a versioned employment contract to this offer")
    document=db.query(ManagedFile).filter_by(id=offer.contract_file_id,
        organization_id=membership.organization_id, deleted_at=None, is_folder=False, scan_status="clean").first()
    if not document or document.sha256 != offer.contract_sha256 or document.content_type != "application/pdf":
        raise HTTPException(409, "The attached employment contract is unavailable or changed")
    if payload.terms_accepted is not True or payload.terms_version != offer.terms_version:
        raise HTTPException(422, "You must accept the exact current employment terms before continuing")
    candidate=_scope(db,membership,"candidate",offer.candidate_record_id).with_for_update().first()
    if not candidate: raise HTTPException(404,"Candidate not found")
    applicant_email=(candidate.payload or {}).get("Candidate email") or (candidate.payload or {}).get("candidate_email") or (candidate.payload or {}).get("email")
    if not applicant_email or applicant_email.strip().casefold()!=(user.email or "").strip().casefold():
        raise HTTPException(403,"Only the applicant's authenticated account may accept this offer")
    if offer.valid_until < date.today():
        offer.status="expired";offer.updated_at=datetime.now(timezone.utc)
        _audit(db,user,membership.organization_id,"hr.candidate.offer_expired","hr_job_offer",offer.id)
        db.commit()
        raise HTTPException(409,"Offer has expired")
    offer.status="accepted";offer.accepted_by=user.id;offer.accepted_at=datetime.now(timezone.utc)
    offer.acceptance_note=payload.acceptance_note;offer.acceptance_reference=payload.acceptance_reference
    offer.accepted_terms_version=offer.terms_version
    offer.accepted_contract_sha256=offer.contract_sha256
    offer.updated_at=datetime.now(timezone.utc);candidate.status="offer_accepted";candidate.updated_by=user.id;candidate.updated_at=datetime.now(timezone.utc)
    _audit(db,user,membership.organization_id,"hr.candidate.offer_accepted","hr_job_offer",offer.id,
        "candidate_id="+str(candidate.id)+";terms_accepted=true;terms_version="+offer.accepted_terms_version+";contract_sha256="+offer.accepted_contract_sha256+";accepted_at="+offer.accepted_at.isoformat()+";acceptance_reference="+payload.acceptance_reference)
    db.commit();db.refresh(offer)
    return {"offer_id":offer.id,"candidate_id":candidate.id,"status":"accepted",
        "message":"Offer acceptance recorded; HR must complete hiring and onboarding separately"}


@router.post("/self-service/offers/{offer_id}/decline")
def decline_candidate_offer(offer_id:int,payload:OfferDecisionIn,
    membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    offer=db.query(HROffer).filter_by(id=offer_id,organization_id=membership.organization_id).with_for_update().first()
    if not offer or not can_access_branch(membership,offer.branch_id): raise HTTPException(404,"Offer not found")
    if offer.status!="pending_acceptance": raise HTTPException(409,"Offer is no longer awaiting a decision")
    candidate=_scope(db,membership,"candidate",offer.candidate_record_id).with_for_update().first()
    if not candidate: raise HTTPException(404,"Candidate not found")
    email=(candidate.payload or {}).get("Candidate email") or (candidate.payload or {}).get("candidate_email") or (candidate.payload or {}).get("email")
    if not email or email.strip().casefold()!=(user.email or "").strip().casefold():
        raise HTTPException(403,"Only the applicant's authenticated account may decline this offer")
    offer.status="rejected";offer.decision_reason=payload.reason.strip();offer.updated_at=datetime.now(timezone.utc)
    candidate.status="offer_declined";candidate.updated_by=user.id;candidate.updated_at=datetime.now(timezone.utc)
    _audit(db,user,membership.organization_id,"hr.candidate.offer_declined","hr_job_offer",offer.id,payload.reason.strip())
    db.commit()
    return {"offer_id":offer.id,"candidate_record_id":candidate.id,"status":"rejected"}


@router.post("/workforce/offers/{offer_id}/withdraw")
def withdraw_candidate_offer(offer_id:int,payload:OfferDecisionIn,
    membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_hr_write(membership)
    offer=db.query(HROffer).filter_by(id=offer_id,organization_id=membership.organization_id).with_for_update().first()
    if not offer or not can_access_branch(membership,offer.branch_id): raise HTTPException(404,"Offer not found")
    if offer.status!="pending_acceptance": raise HTTPException(409,"Only outstanding offers may be withdrawn")
    candidate=_scope(db,membership,"candidate",offer.candidate_record_id).with_for_update().first()
    if not candidate: raise HTTPException(404,"Candidate not found")
    offer.status="withdrawn";offer.decision_reason=payload.reason.strip();offer.updated_at=datetime.now(timezone.utc)
    candidate.status="offer_withdrawn";candidate.updated_by=user.id;candidate.updated_at=datetime.now(timezone.utc)
    _audit(db,user,membership.organization_id,"hr.candidate.offer_withdrawn","hr_job_offer",offer.id,payload.reason.strip())
    db.commit()
    return {"offer_id":offer.id,"candidate_record_id":candidate.id,"status":"withdrawn"}


@router.get("/workforce/candidates/{candidate_id}/interviews")
def list_candidate_interviews(candidate_id: int,membership=Depends(active_membership),db: Session=Depends(get_db)):
    require_hr_read(membership); require_permission(membership,"read")
    candidate=_scope(db,membership,"candidate",candidate_id).first()
    if not candidate: raise HTTPException(404,"Candidate not found")
    rows=db.query(HRInterview).filter_by(organization_id=membership.organization_id,candidate_record_id=candidate.id).order_by(HRInterview.starts_at.desc()).all()
    result=[]
    for row in rows:
        panel=db.query(HRInterviewPanelist).filter_by(organization_id=membership.organization_id,interview_id=row.id).all()
        result.append({"id":row.id,"stage":row.stage,"starts_at":row.starts_at.isoformat(),"ends_at":row.ends_at.isoformat(),
            "timezone":row.timezone_name,"location":row.location,"meeting_url":row.meeting_url,"status":row.status,
            "panel":[{"user_id":p.user_id,"invitation_status":p.invitation_status,"attendance_status":p.attendance_status,
                "conflict_of_interest":p.conflict_of_interest,"conflict_reason":p.conflict_reason} for p in panel]})
    return result


@router.post("/interviews/{interview_id}/panelists/{interviewer_user_id}/conflict")
def declare_interview_conflict(interview_id:int,interviewer_user_id:int,payload:InterviewConflictIn,
    membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    if interviewer_user_id==user.id:
        require_permission(membership,"read")
    else:
        require_hr_write(membership)
    interview=db.query(HRInterview).filter_by(
        id=interview_id,organization_id=membership.organization_id).with_for_update().first()
    if not interview or not can_access_branch(membership,interview.branch_id):
        raise HTTPException(404,"Interview not found")
    panelist=db.query(HRInterviewPanelist).filter_by(
        organization_id=membership.organization_id,interview_id=interview.id,user_id=interviewer_user_id
    ).with_for_update().first()
    if not panelist:
        raise HTTPException(404,"Interview panelist not found")
    if panelist.conflict_of_interest:
        raise HTTPException(409,"A conflict of interest has already been declared")
    panelist.conflict_of_interest=True
    panelist.conflict_reason=payload.reason.strip()
    _audit(db,user,membership.organization_id,"hr.interview.conflict_declared",
        "hr_interview_panelist",panelist.id,
        f"interview_id={interview.id};interviewer_user_id={interviewer_user_id};declared_by={user.id};reason={payload.reason.strip()}")
    db.commit()
    return {"interview_id":interview.id,"interviewer_user_id":interviewer_user_id,
        "conflict_of_interest":True,"status":"recused"}


@router.post("/interviews/{interview_id}/evaluations",status_code=201)
def submit_interview_evaluation(interview_id: int,payload: InterviewEvaluationIn,
    membership=Depends(active_membership),user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_permission(membership,"read")
    interview=db.query(HRInterview).filter_by(id=interview_id,organization_id=membership.organization_id).with_for_update().first()
    if not interview or not can_access_branch(membership,interview.branch_id): raise HTTPException(404,"Interview not found")
    panelist=db.query(HRInterviewPanelist).filter_by(organization_id=membership.organization_id,interview_id=interview.id,user_id=user.id).first()
    if not panelist: raise HTTPException(403,"Only an assigned interviewer may submit an evaluation")
    if panelist.conflict_of_interest:
        raise HTTPException(409,"An interviewer who declared a conflict of interest cannot submit an evaluation")
    existing=db.query(HRInterviewEvaluation).filter_by(organization_id=membership.organization_id,interview_id=interview.id,evaluator_user_id=user.id).first()
    if existing: raise HTTPException(409,"Your evaluation has already been submitted and is immutable")
    total_weight=sum((item.weight for item in payload.scores),Decimal("0"))
    if total_weight<=0: raise HTTPException(422,"Evaluation weights must total more than zero")
    overall=sum((item.weight*item.score for item in payload.scores),Decimal("0"))/total_weight
    evaluation=HRInterviewEvaluation(organization_id=membership.organization_id,branch_id=interview.branch_id,
        interview_id=interview.id,evaluator_user_id=user.id,overall_score=overall,
        recommendation=payload.recommendation,feedback=payload.feedback.strip(),strengths=payload.strengths.strip(),weaknesses=payload.weaknesses.strip())
    db.add(evaluation); db.flush()
    for item in payload.scores:
        db.add(HRInterviewEvaluationScore(organization_id=membership.organization_id,branch_id=interview.branch_id,
            evaluation_id=evaluation.id,criterion_code=item.criterion_code,criterion_label=item.criterion_label,
            weight=item.weight,score=item.score,evidence=item.evidence.strip()))
    _audit(db,user,membership.organization_id,"hr.interview.evaluation_submitted","hr_interview_evaluation",evaluation.id,
        f"interview_id={interview.id};weighted_score={overall};recommendation={payload.recommendation}")
    db.commit(); db.refresh(evaluation)
    return {"id":evaluation.id,"interview_id":interview.id,"overall_score":str(evaluation.overall_score),
        "recommendation":evaluation.recommendation,"submitted_at":evaluation.submitted_at.isoformat()}


@router.get("/interviews/{interview_id}/evaluations")
def list_interview_evaluations(interview_id: int,membership=Depends(active_membership),
    db: Session=Depends(get_db)):
    require_permission(membership,"read"); require_hr_read(membership)
    interview=db.query(HRInterview).filter_by(id=interview_id,organization_id=membership.organization_id).first()
    if not interview or not can_access_branch(membership,interview.branch_id):
        raise HTTPException(404,"Interview not found")
    rows=db.query(HRInterviewEvaluation).filter_by(
        organization_id=membership.organization_id,interview_id=interview.id
    ).order_by(HRInterviewEvaluation.submitted_at.asc()).all()
    result=[]
    for row in rows:
        scores=db.query(HRInterviewEvaluationScore).filter_by(
            organization_id=membership.organization_id,evaluation_id=row.id
        ).order_by(HRInterviewEvaluationScore.id.asc()).all()
        result.append({"id":row.id,"evaluator_user_id":row.evaluator_user_id,
            "overall_score":str(row.overall_score),"recommendation":row.recommendation,
            "feedback":row.feedback,"strengths":row.strengths,"weaknesses":row.weaknesses,
            "submitted_at":row.submitted_at.isoformat(),
            "scores":[{"criterion_code":x.criterion_code,"criterion_label":x.criterion_label,
                "weight":str(x.weight),"score":str(x.score),"evidence":x.evidence} for x in scores]})
    return result


@router.post("/interviews/{interview_id}/reschedule")
def reschedule_candidate_interview(interview_id: int,payload: InterviewRescheduleIn,
    membership=Depends(active_membership),user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_hr_write(membership)
    interview=db.query(HRInterview).filter_by(
        id=interview_id,organization_id=membership.organization_id
    ).with_for_update().first()
    if not interview or not can_access_branch(membership,interview.branch_id):
        raise HTTPException(404,"Interview not found")
    if interview.status not in {"scheduled","confirmed"}:
        raise HTTPException(409,"Only scheduled interviews can be rescheduled")
    candidate=_scope(db,membership,"candidate",interview.candidate_record_id).with_for_update().first()
    if not candidate: raise HTTPException(404,"Candidate not found")
    start=payload.starts_at.astimezone(timezone.utc); end=payload.ends_at.astimezone(timezone.utc)
    conflict=db.query(HRInterview).filter(
        HRInterview.organization_id==membership.organization_id,
        HRInterview.candidate_record_id==candidate.id,HRInterview.id!=interview.id,
        HRInterview.status.in_(("scheduled","confirmed")),
        HRInterview.starts_at<end,HRInterview.ends_at>start).first()
    if conflict: raise HTTPException(409,"Candidate already has another interview during this time")
    panel=db.query(HRInterviewPanelist).filter_by(
        organization_id=membership.organization_id,interview_id=interview.id
    ).order_by(HRInterviewPanelist.user_id.asc()).all()
    user_ids=[item.user_id for item in panel]
    locked=db.query(User).filter(User.id.in_(user_ids)).order_by(User.id).with_for_update().all() if user_ids else []
    if len(locked)!=len(user_ids) or any(not item.is_active for item in locked):
        raise HTTPException(409,"An assigned interviewer is no longer active")
    for panelist in panel:
        active_member=db.query(Membership).filter_by(
            organization_id=membership.organization_id,user_id=panelist.user_id,is_active=True
        ).first()
        if not active_member:
            raise HTTPException(409,"An assigned interviewer is no longer an active organization member")
        if (active_member.role or "").lower() not in {"org_admin","branch_admin","hr_admin","hr_manager"}:
            raise HTTPException(409,"An assigned interviewer no longer has an authorized HR role")
        interviewer_scope=branch_scope_ids(active_member)
        if interviewer_scope is not None and (interview.branch_id is None or interview.branch_id not in interviewer_scope):
            raise HTTPException(409,"An assigned interviewer no longer has access to this interview branch")
        overlap=(db.query(HRInterviewPanelist).join(HRInterview,HRInterview.id==HRInterviewPanelist.interview_id)
            .filter(HRInterviewPanelist.organization_id==membership.organization_id,
                HRInterviewPanelist.user_id==panelist.user_id,HRInterview.id!=interview.id,
                HRInterview.status.in_(("scheduled","confirmed")),
                HRInterview.starts_at<end,HRInterview.ends_at>start).first())
        if overlap: raise HTTPException(409,"An interviewer already has another interview during this time")
    previous=f"{interview.starts_at.isoformat()}..{interview.ends_at.isoformat()}"
    interview.starts_at=start; interview.ends_at=end; interview.timezone_name=payload.timezone_name
    interview.location=payload.location.strip(); interview.meeting_url=payload.meeting_url.strip()
    interview.updated_by=user.id; interview.updated_at=datetime.now(timezone.utc)
    _audit(db,user,membership.organization_id,"hr.interview.rescheduled","hr_interview",interview.id,
        f"previous={previous};new={start.isoformat()}..{end.isoformat()};reason={payload.reason.strip()}")
    db.commit(); db.refresh(interview)
    return {"id":interview.id,"starts_at":interview.starts_at.isoformat(),"ends_at":interview.ends_at.isoformat(),
        "timezone":interview.timezone_name,"status":interview.status}


@router.post("/interviews/{interview_id}/cancel")
def cancel_candidate_interview(interview_id: int,payload: InterviewCancelIn,
    membership=Depends(active_membership),user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_hr_write(membership)
    interview=db.query(HRInterview).filter_by(
        id=interview_id,organization_id=membership.organization_id
    ).with_for_update().first()
    if not interview or not can_access_branch(membership,interview.branch_id):
        raise HTTPException(404,"Interview not found")
    if interview.status not in {"scheduled","confirmed"}:
        raise HTTPException(409,"Only scheduled interviews can be cancelled")
    interview.status="cancelled"; interview.updated_by=user.id
    interview.updated_at=datetime.now(timezone.utc)
    _audit(db,user,membership.organization_id,"hr.interview.cancelled","hr_interview",interview.id,payload.reason.strip())
    db.commit(); db.refresh(interview)
    return {"id":interview.id,"status":interview.status}


@router.post("/interviews/{interview_id}/attendance")
def record_interview_attendance(interview_id: int,payload: InterviewAttendanceIn,
    membership=Depends(active_membership),user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_hr_write(membership)
    interview=db.query(HRInterview).filter_by(
        id=interview_id,organization_id=membership.organization_id
    ).with_for_update().first()
    if not interview or not can_access_branch(membership,interview.branch_id):
        raise HTTPException(404,"Interview not found")
    panelist=db.query(HRInterviewPanelist).filter_by(
        organization_id=membership.organization_id,interview_id=interview.id,
        user_id=payload.interviewer_user_id
    ).with_for_update().first()
    if not panelist: raise HTTPException(404,"Interview panelist not found")
    panelist.attendance_status=payload.attendance_status
    _audit(db,user,membership.organization_id,"hr.interview.attendance_recorded","hr_interview",interview.id,
        f"interviewer_user_id={panelist.user_id};attendance={payload.attendance_status}")
    db.commit()
    return {"interview_id":interview.id,"interviewer_user_id":panelist.user_id,
        "attendance_status":panelist.attendance_status}


@router.get("/employees/{employee_id}/onboarding/tasks")
def list_employee_onboarding_tasks(employee_id:int,membership=Depends(active_membership),
    db:Session=Depends(get_db)):
    require_hr_read(membership); require_permission(membership,"read")
    employee=db.query(HREmployee).filter_by(
        id=employee_id,organization_id=membership.organization_id
    ).first()
    if not employee or not can_access_branch(membership,employee.branch_id):
        raise HTTPException(404,"Employee not found")
    rows=db.query(HROnboardingTask).filter_by(
        organization_id=membership.organization_id,employee_id=employee.id
    ).order_by(HROnboardingTask.id.asc()).all()
    return [{"id":row.id,"task_code":row.task_code,"title":row.title,"required":row.required,
        "assigned_to_user_id":row.assigned_to_user_id,"due_date":row.due_date.isoformat() if row.due_date else None,
        "status":row.status,"completed_by":row.completed_by,
        "completed_at":row.completed_at.isoformat() if row.completed_at else None,
        "completion_note":row.completion_note,"evidence_reference":row.evidence_reference} for row in rows]


@router.post("/employees/{employee_id}/onboarding/tasks/{task_id}/complete")
def complete_employee_onboarding_task(employee_id:int,task_id:int,payload:OnboardingTaskCompleteIn,
    membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_hr_write(membership)
    employee=db.query(HREmployee).filter_by(
        id=employee_id,organization_id=membership.organization_id
    ).with_for_update().first()
    if not employee or not can_access_branch(membership,employee.branch_id):
        raise HTTPException(404,"Employee not found")
    if employee.employment_status!="pending_onboarding":
        raise HTTPException(409,"Onboarding tasks can only be completed before employee activation")
    task=db.query(HROnboardingTask).filter_by(
        id=task_id,organization_id=membership.organization_id,employee_id=employee.id
    ).with_for_update().first()
    if not task: raise HTTPException(404,"Onboarding task not found")
    if task.status=="completed": raise HTTPException(409,"Onboarding task is already completed")
    task.status="completed";task.completed_by=user.id;task.completed_at=datetime.now(timezone.utc)
    task.completion_note=payload.completion_note.strip()
    task.evidence_reference=payload.evidence_reference.strip()
    _audit(db,user,membership.organization_id,"hr.onboarding.task_completed","hr_onboarding_task",task.id,
        f"employee_id={employee.id};task_code={task.task_code};evidence={task.evidence_reference}")
    db.commit()
    return {"id":task.id,"employee_id":employee.id,"task_code":task.task_code,"status":task.status}


@router.post("/employees/{employee_id}/onboarding/activate")
def activate_employee_after_onboarding(employee_id:int,payload:OnboardingActivateIn,
    membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_hr_write(membership)
    employee=db.query(HREmployee).filter_by(
        id=employee_id,organization_id=membership.organization_id
    ).with_for_update().first()
    if not employee or not can_access_branch(membership,employee.branch_id):
        raise HTTPException(404,"Employee not found")
    if employee.employment_status!="pending_onboarding":
        raise HTTPException(409,"Only pending-onboarding employees can be activated")
    if employee.created_by==user.id:
        raise HTTPException(403,"An independent HR administrator must activate this employee")
    tasks=db.query(HROnboardingTask).filter_by(
        organization_id=membership.organization_id,employee_id=employee.id,required=True
    ).all()
    if not tasks or any(task.status!="completed" for task in tasks):
        raise HTTPException(409,"All required onboarding tasks must be completed before activation")
    onboarding_record = _onboarding_record_for_employee(db, membership.organization_id, employee.id, lock=True)
    onboarding_state = onboarding_record.payload or {} if onboarding_record else {}
    required_documents = ("national_id", "kra_pin_certificate", "sha_certificate", "nssf_certificate")
    latest_documents = _latest_onboarding_documents(db, membership.organization_id, employee.id)
    missing_documents = [kind for kind in required_documents
                         if not latest_documents.get(kind) or latest_documents[kind].status != "approved"]
    if missing_documents:
        raise HTTPException(409, {"message": "All statutory identity documents must be independently approved before activation",
                                   "missing_or_unapproved_documents": missing_documents})
    if not onboarding_state.get("employee_profile_encrypted"):
        raise HTTPException(409, "Employee personal onboarding details must be submitted before activation")
    if not onboarding_state.get("bank_details_encrypted") or onboarding_state.get("bank_verification_status") != "verified":
        raise HTTPException(409, "Verified bank details are required before activation and payroll readiness")
    duplicate=db.query(HREmployee).filter(
        HREmployee.organization_id==membership.organization_id,
        HREmployee.id!=employee.id,HREmployee.email.ilike(employee.email),
        HREmployee.employment_status=="active"
    ).first()
    if duplicate:
        raise HTTPException(409,"Another active employee already uses this work email")
    employee.employment_status="active";employee.updated_at=datetime.now(timezone.utc)
    onboarding=db.query(HRWorkforceRecord).filter_by(
        organization_id=membership.organization_id,employee_id=employee.id,record_type="onboarding"
    ).first()
    if onboarding:
        onboarding.status="completed";onboarding.updated_by=user.id;onboarding.updated_at=datetime.now(timezone.utc)
    _audit(db,user,membership.organization_id,"hr.employee.activated_after_onboarding","hr_employee",employee.id,
        f"reason={payload.reason.strip()};tasks_completed={len(tasks)}")
    db.commit()
    return {"employee_id":employee.id,"employment_status":employee.employment_status,
        "onboarding_status":"completed","access_enabled":True}


class OffboardingRequestIn(BaseModel):
    final_status: str = Field(pattern="^(resigned|terminated|retired)$")
    final_working_date: date
    reason: str = Field(min_length=5, max_length=1000)
    assets_to_return: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("assets_to_return")
    @classmethod
    def validate_asset_list(cls, values):
        cleaned = [value.strip() for value in values]
        if any(not value or len(value) > 180 for value in cleaned) or len(set(cleaned)) != len(cleaned):
            raise ValueError("Asset return items must be unique, non-empty descriptions")
        return cleaned


class EmployeeResignationIn(BaseModel):
    final_working_date: date
    reason: str = Field(min_length=5, max_length=1000)


class OffboardingDecisionIn(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: str = Field(min_length=5, max_length=500)


class OffboardingCompletionIn(BaseModel):
    final_payroll_run_id: int = Field(gt=0)
    leave_balance_reviewed: bool
    leave_balance_note: str = Field(min_length=5, max_length=500)
    assets_returned: bool
    asset_return_note: str = Field(default="", max_length=500)
    final_documents_reference: str = Field(min_length=3, max_length=500)


@router.get("/self-service/offboarding")
def self_service_offboarding(membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_permission(membership, "read")
    employee = _employee_for_user(db, membership, user)
    rows = db.query(HRWorkforceRecord).filter_by(
        organization_id=membership.organization_id, employee_id=employee.id,
        record_type="offboarding",
    ).order_by(HRWorkforceRecord.id.desc()).limit(30).all()
    return [{"id": row.id, "status": row.status, "payload": row.payload or {},
             "created_at": row.created_at.isoformat() if row.created_at else None} for row in rows]


@router.post("/self-service/offboarding", status_code=201)
def self_service_submit_resignation(payload: EmployeeResignationIn,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_permission(membership, "read")
    employee = _employee_for_user(db, membership, user)
    locked = db.query(HREmployee).filter_by(
        id=employee.id, organization_id=membership.organization_id,
    ).with_for_update().first()
    if not locked or locked.employment_status not in {"active", "on_probation", "on_leave"}:
        raise HTTPException(409, "An active employee profile is required to submit a resignation")
    if payload.final_working_date < locked.hire_date.date():
        raise HTTPException(422, "Final working date cannot precede hire date")
    existing = db.query(HRWorkforceRecord).filter(
        HRWorkforceRecord.organization_id == membership.organization_id,
        HRWorkforceRecord.employee_id == locked.id,
        HRWorkforceRecord.record_type == "offboarding",
        HRWorkforceRecord.status.in_(("pending_approval", "approved")),
    ).first()
    if existing:
        raise HTTPException(409, "An active offboarding request already exists")
    data = {"final_status": "resigned", "final_working_date": payload.final_working_date.isoformat(),
            "reason": payload.reason.strip(), "assets_to_return": [], "submitted_by_employee": True}
    row = HRWorkforceRecord(
        organization_id=membership.organization_id, branch_id=locked.branch_id,
        employee_id=locked.id, record_type="offboarding",
        title=f"Employee resignation: {locked.employee_number}",
        status="pending_approval", payload=data, employee_visible=True,
        created_by=user.id, updated_by=user.id,
    )
    db.add(row); db.flush()
    _audit(db, user, membership.organization_id, "hr.employee.resignation_submitted",
           "hr_offboarding", row.id, f"employee_id={locked.id};final_date={payload.final_working_date.isoformat()}")
    db.commit(); db.refresh(row)
    return {"id": row.id, "status": row.status, "final_working_date": payload.final_working_date.isoformat()}


@router.get("/offboarding")
def list_offboarding_requests(membership=Depends(active_membership), db: Session=Depends(get_db)):
    require_hr_read(membership)
    query = db.query(HRWorkforceRecord).filter_by(
        organization_id=membership.organization_id, record_type="offboarding",
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(HRWorkforceRecord.branch_id.in_(allowed or ["__none__"]))
    rows = query.order_by(HRWorkforceRecord.id.desc()).limit(300).all()
    return [{
        "id": row.id, "employee_id": row.employee_id, "branch_id": row.branch_id,
        "title": row.title, "status": row.status, "payload": row.payload or {},
        "created_by": row.created_by, "updated_by": row.updated_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]


@router.post("/employees/{employee_id}/offboarding", status_code=201)
def create_offboarding_request(employee_id: int, payload: OffboardingRequestIn,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_hr_write(membership)
    employee = db.query(HREmployee).filter_by(
        id=employee_id, organization_id=membership.organization_id,
    ).with_for_update().first()
    if not employee or not can_access_branch(membership, employee.branch_id):
        raise HTTPException(404, "Employee not found")
    if employee.employment_status not in {"active", "on_probation", "on_leave", "suspended"}:
        raise HTTPException(409, "Only active or currently employed staff can enter offboarding")
    if payload.final_working_date < employee.hire_date.date():
        raise HTTPException(422, "Final working date cannot precede hire date")
    existing = db.query(HRWorkforceRecord).filter(
        HRWorkforceRecord.organization_id == membership.organization_id,
        HRWorkforceRecord.employee_id == employee.id,
        HRWorkforceRecord.record_type == "offboarding",
        HRWorkforceRecord.status.in_(("pending_approval", "approved")),
    ).first()
    if existing:
        raise HTTPException(409, "An active offboarding request already exists for this employee")
    row = HRWorkforceRecord(
        organization_id=membership.organization_id, branch_id=employee.branch_id,
        employee_id=employee.id, record_type="offboarding",
        title=f"Offboarding: {employee.employee_number}",
        status="pending_approval", payload=payload.model_dump(mode="json"),
        employee_visible=True, created_by=user.id, updated_by=user.id,
    )
    db.add(row); db.flush()
    _audit(db, user, membership.organization_id, "hr.employee.offboarding_submitted",
           "hr_offboarding", row.id, f"employee_id={employee.id};final_status={payload.final_status}")
    db.commit(); db.refresh(row)
    return {"id": row.id, "employee_id": employee.id, "status": row.status, "payload": row.payload}


@router.post("/offboarding/{record_id}/decision")
def decide_offboarding(record_id: int, payload: OffboardingDecisionIn,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_hr_write(membership)
    row = db.query(HRWorkforceRecord).filter_by(
        id=record_id, organization_id=membership.organization_id,
        record_type="offboarding",
    ).with_for_update().first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Offboarding request not found")
    if row.status != "pending_approval":
        raise HTTPException(409, "Only pending offboarding requests can be decided")
    if row.created_by == user.id:
        raise HTTPException(403, "The offboarding requester cannot approve their own request")
    employee = db.query(HREmployee).filter_by(
        id=row.employee_id, organization_id=membership.organization_id,
    ).with_for_update().first()
    if not employee:
        raise HTTPException(404, "Employee not found")
    request_data = row.payload or {}
    if payload.decision == "approved":
        final_date = date.fromisoformat(request_data["final_working_date"])
        employee.planned_termination_date = datetime.combine(final_date, datetime.max.time(), tzinfo=timezone.utc)
        employee.planned_termination_status = request_data["final_status"]
    else:
        employee.planned_termination_date = None
        employee.planned_termination_status = None
    row.status = payload.decision
    row.payload = {**(row.payload or {}), "decision_note": payload.note.strip(),
                   "decided_by": user.id, "decided_at": datetime.now(timezone.utc).isoformat()}
    row.updated_by = user.id
    _audit(db, user, membership.organization_id, f"hr.employee.offboarding_{payload.decision}",
           "hr_offboarding", row.id, payload.note.strip())
    db.commit()
    return {"id": row.id, "status": row.status, "employee_id": row.employee_id}


@router.post("/offboarding/{record_id}/complete")
def complete_offboarding(record_id: int, payload: OffboardingCompletionIn,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_hr_write(membership)
    row = db.query(HRWorkforceRecord).filter_by(
        id=record_id, organization_id=membership.organization_id,
        record_type="offboarding",
    ).with_for_update().first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Offboarding request not found")
    if row.status != "approved":
        raise HTTPException(409, "Only approved offboarding requests can be completed")
    employee = db.query(HREmployee).filter_by(
        id=row.employee_id, organization_id=membership.organization_id,
    ).with_for_update().first()
    if not employee or not can_access_branch(membership, employee.branch_id):
        raise HTTPException(404, "Employee not found")
    request_data = row.payload or {}
    final_date = date.fromisoformat(request_data["final_working_date"])
    if final_date > datetime.now(timezone.utc).date():
        raise HTTPException(409, "Offboarding cannot be finalized before the approved final working date")
    if not payload.leave_balance_reviewed:
        raise HTTPException(422, "Outstanding leave balance must be reviewed before offboarding")
    from app.core.hr_leave_models import HRLeaveLedgerEntry
    leave_balances = db.query(
        HRLeaveLedgerEntry.leave_type,
        func.coalesce(func.sum(HRLeaveLedgerEntry.days_delta), 0).label("balance_days"),
    ).filter(
        HRLeaveLedgerEntry.organization_id == membership.organization_id,
        HRLeaveLedgerEntry.employee_id == employee.id,
        HRLeaveLedgerEntry.effective_date <= final_date,
    ).group_by(HRLeaveLedgerEntry.leave_type).all()
    final_leave_balances = {
        item.leave_type: str(Decimal(str(item.balance_days or 0)).quantize(Decimal("0.01")))
        for item in leave_balances
    }
    outstanding_leave = {
        leave_type: balance for leave_type, balance in final_leave_balances.items()
        if Decimal(balance) != 0
    }
    if outstanding_leave:
        raise HTTPException(
            409,
            {"message": "Offboarding is blocked until every leave balance is settled through an approved, auditable leave-ledger adjustment.",
             "outstanding_leave_balances": outstanding_leave},
        )
    assets = request_data.get("assets_to_return") or []
    if assets and (not payload.assets_returned or not payload.asset_return_note.strip()):
        raise HTTPException(409, "All listed assets must be returned or formally cleared with evidence")
    run = db.query(PayrollRun).filter_by(
        id=payload.final_payroll_run_id, organization_id=membership.organization_id,
    ).first()
    if not run or run.period_end.date() < final_date:
        raise HTTPException(409, "A final payroll run covering the employee's final working date is required")
    slip = db.query(PayrollPayslip).filter_by(
        organization_id=membership.organization_id, payroll_run_id=run.id,
        employee_id=employee.id,
    ).first()
    if not slip:
        raise HTTPException(409, "Final payroll run does not contain this employee's payslip")
    if Decimal(str(slip.net_pay)) > 0:
        payment_item = db.query(PayrollPaymentBatchItem).filter_by(
            organization_id=membership.organization_id, payroll_run_id=run.id,
            status="paid",
        ).with_for_update().first()
        payment_statement = db.query(PayrollBankStatementLine).filter_by(
            organization_id=membership.organization_id,
            batch_item_id=payment_item.id if payment_item else -1,
            status="matched",
        ).first()
        payment_journal = db.query(AccountingJournal).filter_by(
            id=payment_item.settlement_journal_id,
            organization_id=membership.organization_id,
            status="posted",
        ).first() if payment_item and payment_item.settlement_journal_id else None
        payment_mapping = db.query(PayrollAccountingMapping).filter_by(
            organization_id=membership.organization_id,
        ).first()
        payment_lines = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id,
            journal_id=payment_journal.id if payment_journal else -1,
        ).all()
        payment_debits = sum((Decimal(str(x.debit or 0)) for x in payment_lines), Decimal("0"))
        payment_credits = sum((Decimal(str(x.credit or 0)) for x in payment_lines), Decimal("0"))
        payment_branch_valid = bool(payment_lines) and all(
            x.branch_id == payment_journal.branch_id == run.branch_id for x in payment_lines
        )
        payment_account_ids = {
            payment_mapping.net_payable_account_id, payment_mapping.bank_account_id
        } if payment_mapping else set()
        payment_account_rows = db.query(AccountingAccount).filter(
            AccountingAccount.organization_id == membership.organization_id,
            AccountingAccount.id.in_(payment_account_ids or {-1}),
        ).all()
        payment_accounts_by_id = {x.id: x for x in payment_account_rows}
        payment_accounts_valid = bool(payment_mapping and payment_journal
            and payment_accounts_by_id.get(payment_mapping.net_payable_account_id)
            and payment_accounts_by_id[payment_mapping.net_payable_account_id].account_type == "liability"
            and payment_accounts_by_id.get(payment_mapping.bank_account_id)
            and payment_accounts_by_id[payment_mapping.bank_account_id].account_type == "asset"
            and any(
                x.account_id == payment_mapping.net_payable_account_id
                and Decimal(str(x.debit or 0)) == Decimal(str(payment_item.amount))
                for x in payment_lines
            ) and any(
                x.account_id == payment_mapping.bank_account_id
                and Decimal(str(x.credit or 0)) == Decimal(str(payment_item.amount))
                for x in payment_lines
            ))
        if not (
            run.status == "paid" and payment_item and payment_item.paid_at
            and payment_item.amount == run.net_total and payment_item.currency == run.currency
            and payment_item.payment_reference and payment_statement
            and payment_statement.reference == payment_item.payment_reference
            and payment_statement.amount == payment_item.amount
            and payment_statement.currency == payment_item.currency
            and payment_mapping and payment_statement.bank_account_id == payment_mapping.bank_account_id
            and payment_statement.matched_by and payment_statement.matched_at
            and payment_journal and payment_journal.reference == f"PAYROLL-BATCH-{payment_item.batch_id}-RUN-{run.id}"
            and payment_journal.branch_id == run.branch_id
            and payment_debits == payment_credits == Decimal(str(payment_item.amount))
            and payment_branch_valid and payment_accounts_valid
        ):
            raise HTTPException(409, "Final net pay must be reconciled to an exact matched bank statement and posted settlement journal before offboarding")
    if run.period_start.date() > final_date or run.period_end.date() < final_date:
        raise HTTPException(409, "Final payroll period must include the approved final working date")
    if run.branch_id is not None and run.branch_id != employee.branch_id:
        raise HTTPException(409, "Final payroll run belongs to a different employee branch")
    if run.status not in {"approved", "posted", "paid"}:
        raise HTTPException(409, "Final payroll run must be approved before offboarding can complete")
    linked_users = []
    deactivated_memberships = 0
    employee_email = (employee.email or "").strip()
    if employee_email:
        linked_users = db.query(User).filter(func.lower(User.email) == employee_email.lower()).all()
        if len(linked_users) > 1:
            raise HTTPException(409, "Multiple login accounts match this employee email; resolve the identity link before offboarding")
    for linked_user in linked_users:
        memberships = db.query(Membership).filter_by(
            user_id=linked_user.id, organization_id=membership.organization_id, is_active=True,
        ).with_for_update().all()
        for member in memberships:
            if (member.role or "").lower() == "org_admin":
                other_admins = db.query(Membership).filter(
                    Membership.organization_id == membership.organization_id,
                    Membership.is_active.is_(True), Membership.role == "org_admin",
                    Membership.user_id != linked_user.id,
                ).count()
                if other_admins < 1:
                    raise HTTPException(409, "Assign another active organization administrator before deactivating this employee account")
            member.is_active = False
            deactivated_memberships += 1
        if memberships:
            _audit(db, user, membership.organization_id, "hr.employee.access_deactivated",
                   "membership", memberships[0].id, f"employee_id={employee.id};final_date={final_date.isoformat()}")
    employee.employment_status = request_data["final_status"]
    employee.termination_date = datetime.combine(final_date, datetime.max.time(), tzinfo=timezone.utc)
    employee.planned_termination_date = None
    employee.planned_termination_status = None
    row.status = "completed"
    row.payload = {
        **request_data,
        "completion": payload.model_dump(mode="json"),
        "completed_by": user.id,
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "employee_access_deactivated": deactivated_memberships > 0,
        "final_leave_balances": final_leave_balances,
    }
    row.updated_by = user.id
    _audit(db, user, membership.organization_id, "hr.employee.offboarding_completed",
           "hr_employee", employee.id,
           f"final_status={employee.employment_status};final_date={final_date.isoformat()};payroll_run={run.id}")
    db.commit()
    return {"id": row.id, "employee_id": employee.id, "employment_status": employee.employment_status,
            "termination_date": employee.termination_date.isoformat(),
            "final_payroll_run_id": run.id, "employee_access_deactivated": deactivated_memberships > 0, "deactivated_membership_count": deactivated_memberships}




# --- Employee bank details, document review and payroll-readiness lifecycle ---

class EmployeeBankDetailsIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    bank_name: str = Field(min_length=2, max_length=120)
    branch_name: str = Field(min_length=2, max_length=120)
    account_number: str = Field(min_length=4, max_length=40, pattern=r"^[A-Za-z0-9 -]+$")
    account_holder_name: str = Field(min_length=2, max_length=160)
    bank_email: str = Field(min_length=5, max_length=254)
    payslip_email_enabled: bool = False
    payslip_email: str = Field(min_length=5, max_length=254)

    @field_validator("bank_email", "payslip_email")
    @classmethod
    def valid_email(cls, value):
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@") or len(value) > 254:
            raise ValueError("Enter a valid email address")
        return value


class OnboardingDocumentReviewIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    decision: Literal["approved", "rejected"]
    note: str = Field(min_length=5, max_length=1000)


class BankDetailsVerificationIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    decision: Literal["verified", "rejected"]
    evidence_reference: str = Field(min_length=5, max_length=500)
    note: str = Field(min_length=5, max_length=1000)


def _self_service_onboarding_employee_for_user(db, membership, user):
    """Resolve one pending or active employee by the authenticated account email."""
    email = (user.email or "").strip().casefold()
    if not email:
        raise HTTPException(404, "No employee onboarding profile is linked to this account")
    query = db.query(HREmployee).filter(
        HREmployee.organization_id == membership.organization_id,
        HREmployee.employment_status.in_(("pending_onboarding", "active", "on_probation", "on_leave")),
        func.lower(HREmployee.email) == email,
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(or_(HREmployee.branch_id.is_(None), HREmployee.branch_id.in_(allowed)))
    rows = query.limit(2).all()
    if not rows:
        raise HTTPException(404, "No employee onboarding profile is linked to this account")
    if len(rows) > 1:
        raise HTTPException(409, "More than one employee profile uses this account email; contact HR")
    return rows[0]


def _onboarding_record_for_employee(db, organization_id: int, employee_id: int, *, lock=False):
    query = db.query(HRWorkforceRecord).filter_by(
        organization_id=organization_id, employee_id=employee_id, record_type="onboarding"
    )
    return (query.with_for_update() if lock else query).first()


def _latest_onboarding_documents(db, organization_id: int, employee_id: int):
    rows = db.query(HREmployeeOnboardingDocument).filter_by(
        organization_id=organization_id, employee_id=employee_id
    ).order_by(HREmployeeOnboardingDocument.created_at.desc(), HREmployeeOnboardingDocument.id.desc()).all()
    latest = {}
    for row in rows:
        latest.setdefault(row.document_type, row)
    return latest


@router.get("/self-service/onboarding/bank-details")
def get_employee_onboarding_bank_details(membership=Depends(active_membership),
        user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(membership, "read")
    employee = _self_service_onboarding_employee_for_user(db, membership, user)
    record = _onboarding_record_for_employee(db, membership.organization_id, employee.id)
    payload = record.payload or {} if record else {}
    encrypted = payload.get("bank_details_encrypted", "")
    details = _decrypt_hr_onboarding_profile(encrypted) if encrypted else {}
    # The account number is shown only to the authenticated employee who submitted it.
    return {"details": details, "verification_status": payload.get("bank_verification_status", "not_submitted"),
            "verification_note": payload.get("bank_verification_note", ""),
            "payslip_email_enabled": bool(details.get("payslip_email_enabled", False))}


@router.put("/self-service/onboarding/bank-details")
def save_employee_onboarding_bank_details(payload: EmployeeBankDetailsIn,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_permission(membership, "read")
    employee = _self_service_onboarding_employee_for_user(db, membership, user)
    # Payslip delivery is restricted to the signed-in account email. The bank's
    # contact email is stored separately and is never treated as a payslip recipient.
    account_email = (user.email or "").strip().lower()
    if payload.payslip_email != account_email:
        raise HTTPException(422, "Payslip email must match the signed-in account email")
    record = _onboarding_record_for_employee(db, membership.organization_id, employee.id, lock=True)
    if not record:
        raise HTTPException(409, "The employee onboarding workflow has not been initialized by HR")
    details = payload.model_dump()
    previous = record.payload or {}
    record.payload = {
        **previous,
        "bank_details_encrypted": _encrypt_hr_onboarding_profile(details),
        "bank_details_submitted_by": user.id,
        "bank_details_submitted_at": datetime.now(timezone.utc).isoformat(),
        "bank_verification_status": "pending_review",
        "bank_verification_note": "",
        "bank_verification_evidence": "",
        "bank_verification_by": None,
        "bank_verification_at": None,
    }
    record.updated_by = user.id
    record.updated_at = datetime.now(timezone.utc)
    _audit(db, user, membership.organization_id, "hr.employee.bank_details_submitted",
           "employee", employee.id, "Encrypted bank details submitted; verification pending")
    db.commit()
    return {"employee_id": employee.id, "status": "pending_review",
            "payslip_email_enabled": payload.payslip_email_enabled}


@router.get("/employees/onboarding/documents")
def list_onboarding_documents_for_review(status: str = Query(default="pending_review"),
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_hr_read(membership)
    require_permission(membership, "read")
    if status not in {"pending_review", "approved", "rejected"}:
        raise HTTPException(422, "Unsupported document review status")
    query = db.query(HREmployeeOnboardingDocument).filter_by(
        organization_id=membership.organization_id, status=status
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(HREmployeeOnboardingDocument.branch_id.in_(allowed))
    rows = query.order_by(HREmployeeOnboardingDocument.created_at.asc()).limit(500).all()
    return [{"id": row.id, "employee_id": row.employee_id, "branch_id": row.branch_id,
             "document_type": row.document_type, "status": row.status,
             "uploaded_by": row.uploaded_by, "uploaded_at": row.created_at.isoformat(),
             "review_note": row.review_note} for row in rows]


@router.get("/employees/{employee_id}/onboarding/documents/{document_id}/private-download")
def get_onboarding_document_review_download(employee_id: int, document_id: int,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_hr_read(membership)
    require_permission(membership, "read")
    employee = db.query(HREmployee).filter_by(
        id=employee_id, organization_id=membership.organization_id
    ).first()
    if not employee or not can_access_branch(membership, employee.branch_id):
        raise HTTPException(404, "Employee not found")
    evidence = db.query(HREmployeeOnboardingDocument).filter_by(
        id=document_id, organization_id=membership.organization_id,
        employee_id=employee.id, branch_id=employee.branch_id
    ).first()
    if not evidence:
        raise HTTPException(404, "Onboarding document not found")
    managed = db.query(ManagedFile).filter_by(
        id=evidence.file_id, organization_id=membership.organization_id,
        classification="restricted", scan_status="clean", is_folder=False
    ).first()
    if not managed:
        raise HTTPException(404, "Private document not found")
    try:
        safe_name = "".join(ch if (ch.isalnum() or ch in "._ -") else "_" for ch in (managed.name or "document")).strip()[:150] or "document"
        url = _private_storage_client().generate_presigned_url(
            "get_object",
            Params={
                "Bucket": settings.s3_bucket,
                "Key": managed.object_key,
                "ResponseContentDisposition": f'attachment; filename="{safe_name}"',
                "ResponseContentType": "application/octet-stream",
            },
            ExpiresIn=120,
        )
    except Exception as exc:
        raise HTTPException(502, "Private document download could not be prepared") from exc
    _audit(db, user, membership.organization_id, "hr.employee.onboarding_document_accessed",
           "employee_onboarding_document", evidence.id, "Authorized HR review; private URL expires in 120 seconds")
    db.commit()
    return {"url": url, "expires_in_seconds": 120, "document_type": evidence.document_type}


@router.post("/employees/{employee_id}/onboarding/documents/{document_id}/review")
def review_employee_onboarding_document(employee_id: int, document_id: int,
        payload: OnboardingDocumentReviewIn, membership=Depends(active_membership),
        user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_hr_write(membership)
    employee = db.query(HREmployee).filter_by(
        id=employee_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not employee or not can_access_branch(membership, employee.branch_id):
        raise HTTPException(404, "Employee not found")
    evidence = db.query(HREmployeeOnboardingDocument).filter_by(
        id=document_id, organization_id=membership.organization_id,
        employee_id=employee.id, branch_id=employee.branch_id
    ).with_for_update().first()
    if not evidence or evidence.status != "pending_review":
        raise HTTPException(404, "Pending onboarding document not found")
    if evidence.uploaded_by == user.id:
        raise HTTPException(409, "The document uploader cannot review their own evidence")
    evidence.status = payload.decision
    evidence.reviewed_by = user.id
    evidence.reviewed_at = datetime.now(timezone.utc)
    evidence.review_note = payload.note.strip()
    _audit(db, user, membership.organization_id, "hr.employee.onboarding_document_reviewed",
           "employee_onboarding_document", evidence.id,
           f"employee_id={employee.id};document_type={evidence.document_type};decision={payload.decision}")
    db.commit()
    return {"document_id": evidence.id, "status": evidence.status,
            "reviewed_by": evidence.reviewed_by, "reviewed_at": evidence.reviewed_at.isoformat()}


@router.get("/employees/{employee_id}/onboarding/bank-details")
def get_employee_bank_details_for_verification(employee_id: int,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_hr_read(membership)
    require_permission(membership, "read")
    role = (membership.role or "").lower()
    if role not in {"org_admin", "hr_admin", "hr_manager", "payroll_manager"}:
        raise HTTPException(403, "Bank account details require an authorized HR or payroll role")
    employee = db.query(HREmployee).filter_by(
        id=employee_id, organization_id=membership.organization_id
    ).first()
    if not employee or not can_access_branch(membership, employee.branch_id):
        raise HTTPException(404, "Employee not found")
    record = _onboarding_record_for_employee(db, membership.organization_id, employee.id)
    state = record.payload or {} if record else {}
    encrypted = state.get("bank_details_encrypted", "")
    if not encrypted:
        raise HTTPException(404, "Employee bank details have not been submitted")
    details = _decrypt_hr_onboarding_profile(encrypted)
    _audit(db, user, membership.organization_id, "hr.employee.bank_details_accessed",
           "employee", employee.id, "Sensitive bank details accessed by authorized payroll reviewer")
    db.commit()
    return {"employee_id": employee.id, "bank_name": details.get("bank_name"),
            "branch_name": details.get("branch_name"), "account_number": details.get("account_number"),
            "account_holder_name": details.get("account_holder_name"),
            "bank_email": details.get("bank_email"),
            "verification_status": state.get("bank_verification_status", "pending_review"),
            "verification_note": state.get("bank_verification_note", ""),
            "submitted_by": state.get("bank_details_submitted_by")}


@router.post("/employees/{employee_id}/onboarding/bank-details/verify")
def verify_employee_bank_details(employee_id: int, payload: BankDetailsVerificationIn,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_hr_write(membership)
    employee = db.query(HREmployee).filter_by(
        id=employee_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not employee or not can_access_branch(membership, employee.branch_id):
        raise HTTPException(404, "Employee not found")
    record = _onboarding_record_for_employee(db, membership.organization_id, employee.id, lock=True)
    if not record:
        raise HTTPException(409, "Employee onboarding record not found")
    state = dict(record.payload or {})
    if not state.get("bank_details_encrypted"):
        raise HTTPException(409, "Employee has not submitted bank details")
    if state.get("bank_details_submitted_by") == user.id:
        raise HTTPException(409, "The bank-details submitter cannot verify their own submission")
    state["bank_verification_status"] = payload.decision
    state["bank_verification_note"] = payload.note.strip()
    state["bank_verification_evidence"] = payload.evidence_reference.strip()
    state["bank_verification_by"] = user.id
    state["bank_verification_at"] = datetime.now(timezone.utc).isoformat()
    record.payload = state
    record.updated_by = user.id
    record.updated_at = datetime.now(timezone.utc)
    _audit(db, user, membership.organization_id, "hr.employee.bank_details_reviewed",
           "employee", employee.id, f"decision={payload.decision};evidence={payload.evidence_reference.strip()}")
    db.commit()
    return {"employee_id": employee.id, "verification_status": payload.decision}


@router.get("/employees/{employee_id}/onboarding/readiness")
def get_employee_payroll_readiness(employee_id: int, membership=Depends(active_membership),
        user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_hr_read(membership)
    require_permission(membership, "read")
    employee = db.query(HREmployee).filter_by(
        id=employee_id, organization_id=membership.organization_id
    ).first()
    if not employee or not can_access_branch(membership, employee.branch_id):
        raise HTTPException(404, "Employee not found")
    record = _onboarding_record_for_employee(db, membership.organization_id, employee.id)
    state = record.payload or {} if record else {}
    latest = _latest_onboarding_documents(db, membership.organization_id, employee.id)
    required = ("national_id", "kra_pin_certificate", "sha_certificate", "nssf_certificate")
    document_checks = {kind: bool(latest.get(kind) and latest[kind].status == "approved") for kind in required}
    tasks = db.query(HROnboardingTask).filter_by(
        organization_id=membership.organization_id, employee_id=employee.id, required=True
    ).all()
    bank_ready = state.get("bank_verification_status") == "verified"
    profile_ready = bool(state.get("employee_profile_encrypted"))
    checks = {"personal_profile": profile_ready, "documents": document_checks,
              "bank_details_verified": bank_ready,
              "required_tasks": bool(tasks) and all(task.status == "completed" for task in tasks)}
    ready = all([checks["personal_profile"], all(document_checks.values()), bank_ready, checks["required_tasks"]])
    return {"employee_id": employee.id, "organization_id": membership.organization_id,
            "branch_id": employee.branch_id, "ready_for_activation_and_payroll": ready,
            "checks": checks, "bank_verification_note": state.get("bank_verification_note", "")}
