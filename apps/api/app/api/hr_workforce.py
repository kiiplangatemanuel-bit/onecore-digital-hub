"""Recruitment, employment lifecycle, workforce, development and statutory workflows."""
from datetime import date, datetime, timezone
from typing import Literal
from uuid import uuid4
from urllib.parse import urlsplit
from decimal import Decimal
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session
from sqlalchemy import String, cast, or_
from app.core.database import get_db
from app.core.authorization import require_permission, branch_scope_ids, can_access_branch
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.models import AuditEvent, User, Organization, Membership
from app.core.hr_payroll_models import HREmployee, HRLeaveRequest, PayrollRun, PayrollPayslip
from app.api.hr_payroll import LeaveIn, EmployeeIn
from app.core.hr_workforce_models import HRWorkforceRecord
from app.api.hr_payroll import require_hr_read, require_hr_write, branch_or_404, is_single_member_organization

router = APIRouter(prefix="/api/v1/hr", tags=["HR workforce lifecycle"])
KINDS = {
    "candidates": ("candidate", {"draft","applied","screening","shortlisted","interview","offered","hired","rejected","withdrawn"}),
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

def _out(r):
    return {"id":r.id,"branch_id":r.branch_id,"employee_id":r.employee_id,"type":r.record_type,
            "title":r.title,"status":r.status,"payload":r.payload,"employee_visible":r.employee_visible,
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
        HREmployee.employment_status == "active",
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
    if status is not None and status not in states:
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
        _out(row) for row in query.order_by(HRWorkforceRecord.updated_at.desc())
        .offset(offset).limit(limit).all()
    ]

@router.post("/workforce/{collection}",status_code=201)
def create_workforce_record(collection: str,payload: RecordIn,membership=Depends(active_membership),
                            user: User=Depends(current_user),db: Session=Depends(get_db)):
    if collection not in KINDS: raise HTTPException(404,"Unknown HR workflow")
    require_hr_write(membership)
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
    db.commit(); db.refresh(row); return _out(row)

@router.post("/workforce/{collection}/{record_id}/transition")
def transition_workforce_record(collection: str,record_id: int,payload: TransitionIn,
                                membership=Depends(active_membership),user: User=Depends(current_user),
                                db: Session=Depends(get_db)):
    if collection not in KINDS: raise HTTPException(404,"Unknown HR workflow")
    require_hr_write(membership)
    kind,states=KINDS[collection]
    if payload.status not in states: raise HTTPException(422,"Invalid lifecycle status for this workflow")
    row=_scope(db,membership,kind,record_id).with_for_update().first()
    if not row: raise HTTPException(404,"HR record not found")
    # Explicit transition graph prevents arbitrary lifecycle jumps.
    graph={
      "candidate":{"draft":{"applied","withdrawn"},"applied":{"screening","withdrawn"},"screening":{"shortlisted","rejected"},"shortlisted":{"interview","rejected"},"interview":{"offered","rejected"},"offered":{"rejected"},"hired":set(),"rejected":set(),"withdrawn":set()},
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
    if kind == "payment_instruction" and payload.status in {"queued","sent","confirmed","failed","reversed"}:
        if role not in {"org_admin","payroll_payment"}:
            raise HTTPException(403,"Only an authorized payroll payment operator may process payment instructions")
    row.status=payload.status
    if kind == "contract" and payload.status == "active":
        # Only the signed, approved contract is released to employee self-service.
        row.employee_visible = True
    row.updated_by=user.id; row.updated_at=datetime.now(timezone.utc)
    _audit(db,user,membership.organization_id,kind+".status_changed",kind,row.id,payload.reason + ("; sole-member organisation-admin exception" if sole_admin_exception else ""))
    db.commit(); db.refresh(row); return _out(row)

@router.post("/workforce/contracts/{record_id}/signature")
def record_contract_signature(
    record_id: int,
    payload: ContractSignatureIn,
    membership=Depends(active_membership),
    user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_hr_write(membership)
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
        title=f"Employee payslip {slip.id}", author="OneCore Technologies Ltd.",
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
        Paragraph(escape(organization.name if organization else "OneCore organisation"), title_style),
        Paragraph("CONFIDENTIAL — EMPLOYEE PAYSLIP", styles["Heading2"]),
        Spacer(1, 5 * mm), table,
    ]
    document.build(story)
    output.seek(0)
    return StreamingResponse(
        output, media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="onecore-payslip-{slip.id}.pdf"',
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


@router.post("/workforce/candidates/{record_id}/interviews", status_code=201)
def schedule_candidate_interview(
    record_id: int,
    payload: CandidateInterviewIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_hr_write(membership)
    candidate = _scope(db, membership, "candidate", record_id).with_for_update().first()
    if candidate is None:
        raise HTTPException(404, "Candidate not found")
    if candidate.status not in {"shortlisted", "interview"}:
        raise HTTPException(409, "Only shortlisted or interviewing candidates can be scheduled")
    eligible_roles = {"org_admin", "branch_admin", "hr_admin", "hr_manager"}
    interviewer_rows = db.query(Membership, User).join(
        User, User.id == Membership.user_id,
    ).filter(
        Membership.organization_id == membership.organization_id,
        Membership.user_id.in_(payload.interviewer_user_ids),
        Membership.is_active.is_(True),
        Membership.role.in_(eligible_roles),
        User.is_active.is_(True),
    ).order_by(Membership.user_id.asc()).with_for_update().all()
    interviewers = [member for member, _person in interviewer_rows]
    if {item.user_id for item in interviewers} != set(payload.interviewer_user_ids):
        raise HTTPException(422, "Every interviewer must be an active authorized member of this organization")
    for interviewer in interviewers:
        if candidate.branch_id is not None and not can_access_branch(interviewer, candidate.branch_id):
            raise HTTPException(422, "An interviewer is not assigned to the candidate's branch")
    scheduled_at_utc = payload.scheduled_at.astimezone(timezone.utc)
    # Check the tenant's interview calendar across branches without returning or
    # exposing any other candidate record to the caller.
    other_candidates = db.query(HRWorkforceRecord).filter_by(
        organization_id=membership.organization_id, record_type="candidate",
    ).all()
    for other_candidate in other_candidates:
        other_payload = other_candidate.payload
        if not isinstance(other_payload, dict):
            continue
        existing_interviews = other_payload.get("interviews", [])
        if not isinstance(existing_interviews, list):
            continue
        for existing in existing_interviews:
            if not isinstance(existing, dict) or existing.get("status") != "scheduled":
                continue
            if not set(existing.get("interviewer_user_ids", [])) & set(payload.interviewer_user_ids):
                continue
            try:
                existing_time = datetime.fromisoformat(str(existing.get("scheduled_at", "")).replace("Z", "+00:00"))
            except ValueError:
                continue
            if existing_time.tzinfo is not None and existing_time.astimezone(timezone.utc) == scheduled_at_utc:
                raise HTTPException(409, "An assigned interviewer already has an interview at this time")
    if candidate.payload is not None and not isinstance(candidate.payload, dict):
        raise HTTPException(409, "Candidate profile data is invalid; ask an administrator to review the record")
    stored_interviews = (candidate.payload or {}).get("interviews", [])
    if not isinstance(stored_interviews, list):
        raise HTTPException(409, "Candidate interview history is invalid; ask an administrator to review the record")
    interviews = list(stored_interviews)
    interview = {
        "id": str(uuid4()),
        "scheduled_at": scheduled_at_utc.isoformat(),
        "interviewer_user_ids": sorted(payload.interviewer_user_ids),
        "interview_type": payload.interview_type,
        "location": payload.location.strip(),
        "meeting_url": str(payload.meeting_url or "").strip(),
        "notes": payload.notes.strip(),
        "status": "scheduled",
        "outcome": None,
        "feedback": "",
        "created_by": user.id,
    }
    interviews.append(interview)
    candidate.payload = {**(candidate.payload or {}), "interviews": interviews}
    if candidate.status == "shortlisted":
        candidate.status = "interview"
    candidate.updated_by = user.id
    candidate.updated_at = datetime.now(timezone.utc)
    _audit(db, user, membership.organization_id, "candidate.interview_scheduled", "candidate", candidate.id,
           f"interview_id={interview['id']};interviewers={payload.interviewer_user_ids}")
    from app.api.workflow_engine import _queue_notification
    _queue_notification(
        db, organization_id=membership.organization_id, branch_id=candidate.branch_id,
        created_by=user.id, notification_type="hr_candidate_interview_scheduled",
        title="Candidate interview scheduled",
        message=f"{candidate.title}: interview scheduled for {interview['scheduled_at']}",
        recipient_user_ids=payload.interviewer_user_ids, instance_id=None, module_key="hr",
    )
    db.commit()
    db.refresh(candidate)
    return _out(candidate)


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
def hire_candidate(record_id: int,payload: EmployeeIn,membership=Depends(active_membership),
                   user: User=Depends(current_user),db: Session=Depends(get_db)):
    require_hr_write(membership)
    candidate=_scope(db,membership,"candidate",record_id).with_for_update().first()
    if not candidate: raise HTTPException(404,"Candidate not found")
    if candidate.status != "offered": raise HTTPException(409,"Only an offered candidate can be hired")
    if not payload.email:
        raise HTTPException(422,"A work email is required to link the employee self-service account")
    allowed=branch_scope_ids(membership)
    if allowed is not None and payload.branch_id is not None and payload.branch_id not in allowed:
        raise HTTPException(404,"Branch not found")
    if candidate.branch_id is not None and payload.branch_id is not None and payload.branch_id != candidate.branch_id:
        raise HTTPException(422, "Employee branch must match the candidate's assigned branch")
    branch_id=candidate.branch_id or payload.branch_id
    if allowed is not None and branch_id is None:
        if len(allowed) == 1:
            branch_id = allowed[0]
        else:
            raise HTTPException(422, "Select an authorized branch before hiring this candidate")
    branch_or_404(db,membership,branch_id)
    employee=HREmployee(organization_id=membership.organization_id,branch_id=branch_id,
      employee_number=payload.employee_number,first_name=payload.first_name,last_name=payload.last_name,
      email=payload.email,phone=payload.phone,department=payload.department,job_title=payload.job_title,
      employment_type=payload.employment_type,hire_date=datetime.combine(payload.hire_date,datetime.min.time(),tzinfo=timezone.utc),
      base_salary=payload.base_salary,currency=payload.currency,
      recurring_allowances={k:str(v) for k,v in payload.recurring_allowances.items()},
      recurring_benefits={k:str(v) for k,v in payload.recurring_benefits.items()},
      pension_contribution=payload.pension_contribution,scheduled_minutes_per_day=payload.scheduled_minutes_per_day,
      overtime_multiplier=payload.overtime_multiplier,created_by=user.id)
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
          payload={"checklist": _default_onboarding_checklist(user.id)},
          employee_visible=True,created_by=user.id,updated_by=user.id)
        db.add(onboarding); db.flush()
        # Hiring creates a draft contract for review and signature; it is never
        # activated automatically and remains hidden from employee self-service.
        contract = HRWorkforceRecord(
          organization_id=membership.organization_id, branch_id=branch_id, employee_id=employee.id,
          record_type="contract", title="Employment contract - "+payload.first_name+" "+payload.last_name,
          status="draft", payload={
            "employee_number": payload.employee_number, "employment_type": payload.employment_type,
            "job_title": payload.job_title, "department": payload.department,
            "start_date": payload.hire_date.isoformat(), "agreed_salary": str(payload.base_salary),
            "currency": payload.currency, "signed_contract_url": "", "source_candidate_id": candidate.id,
          }, employee_visible=False, created_by=user.id, updated_by=user.id,
        )
        db.add(contract); db.flush()
        _audit(db,user,membership.organization_id,"candidate.hired","candidate",candidate.id,
          "Created employee profile "+str(employee.id)+", onboarding record "+str(onboarding.id)+
          " and draft contract "+str(contract.id))
        _audit(db,user,membership.organization_id,"hr.employee.created_from_recruitment","hr_employee",employee.id,
          "Hired from applicant record "+str(candidate.id))
        _audit(db,user,membership.organization_id,"hr.contract.created_from_recruitment","contract",contract.id,
          "Draft contract requires review and signature before activation")
        db.commit()
    except Exception as exc:
        db.rollback()
        from sqlalchemy.exc import IntegrityError
        if isinstance(exc,IntegrityError):
            raise HTTPException(409,"Employee number already exists in this organization")
        raise
    db.refresh(employee)
    return {"candidate_id":candidate.id,"employee_id":employee.id,"employee_number":employee.employee_number,
      "employment_status":employee.employment_status,"message":"Candidate hired and employee profile created"}
