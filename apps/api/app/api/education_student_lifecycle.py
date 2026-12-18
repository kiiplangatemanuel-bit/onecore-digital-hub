"""University student services, departmental approvals, graduation and transcript APIs."""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import hmac
import json
import secrets
from io import BytesIO
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import settings
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch
from app.core.models import AuditEvent, AccountingInvoice, Membership, User
from app.core.education_models import EducationStudent, EducationProgramme, EducationDepartment
from app.core.education_academic_models import EducationAcademicYear, EducationCurriculum, EducationCurriculumUnit, EducationUnit
from app.core.education_exam_models import EducationExam, EducationPublishedResult
from app.core.education_student_lifecycle_models import (
    EducationStudentServiceRequest, EducationDepartmentalClearance,
    EducationGraduationApplication, EducationTranscript, EducationFinanceClearance,
)

router = APIRouter(prefix="/api/v1/education", tags=["education-student-lifecycle"])
REGISTRY = {"org_admin", "registrar", "university_admin"}
DEPARTMENT_APPROVERS = REGISTRY | {"department_head", "hod", "dean", "faculty_dean"}
FINANCE_ROLES = {"org_admin", "branch_admin", "accountant", "education_finance", "education_finance_approver", "finance_controller", "university_admin"}

def _role(m):
    return str(getattr(m, "role", "") or "").lower()

def _branch(m, branch_id):
    return branch_id is None or can_access_branch(m, branch_id)

def _student(db, m, u, student_id=None):
    q = db.query(EducationStudent).filter_by(organization_id=m.organization_id)
    if _role(m) == "student":
        q = q.filter_by(user_id=u.id)
    elif student_id is not None:
        q = q.filter_by(id=student_id)
    else:
        raise HTTPException(422, "student_id is required")
    row = q.first()
    if not row or not _branch(m, row.branch_id):
        raise HTTPException(404, "Student not found")
    return row

def _row(db, model, m, row_id, label):
    row = db.query(model).filter_by(id=row_id, organization_id=m.organization_id).first()
    if not row or not _branch(m, getattr(row, "branch_id", None)):
        raise HTTPException(404, f"{label} not found")
    return row

def _audit(db, m, u, action, kind, row_id, detail=""):
    db.add(AuditEvent(organization_id=m.organization_id, actor_user_id=u.id, action=action, resource_type=kind, resource_id=str(row_id), detail=str(detail)[:1000]))

def _commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "The requested record conflicts with an existing lifecycle record")

def _snapshot_digest(snapshot):
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hmac.new(settings.secret_key.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()

def _out(row):
    return {c.name: (getattr(row, c.name).isoformat() if isinstance(getattr(row, c.name), datetime) else getattr(row, c.name)) for c in row.__table__.columns}

class ServiceRequestIn(BaseModel):
    department_id: int = Field(gt=0)
    category: str = Field(min_length=2, max_length=40)
    subject: str = Field(min_length=4, max_length=180)
    description: str = Field(min_length=10, max_length=5000)

class ServiceRequestAction(BaseModel):
    status: str = Field(pattern="^(assigned|in_review|awaiting_student|approved|rejected|resolved)$")
    resolution: str = Field(default="", max_length=4000)
    assigned_to: int | None = Field(default=None, gt=0)

class ClearanceCreate(BaseModel):
    student_id: int = Field(gt=0)
    clearance_type: str = Field(default="departmental", pattern="^(departmental|graduation)$")

class ClearanceDecision(BaseModel):
    decision: str = Field(pattern="^(approve|reject|waive)$")
    reason: str = Field(min_length=3, max_length=1200)

class FinanceClearanceIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1200)


class GraduationSubmit(BaseModel):
    academic_year_id: int = Field(gt=0)

class GraduationDecision(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    reason: str = Field(min_length=3, max_length=1200)

@router.post("/students/me/service-requests", status_code=201)
def create_student_service_request(p: ServiceRequestIn, m=Depends(active_membership), u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m, "read")
    if _role(m) != "student": raise HTTPException(403,"Only students can submit their own service requests")
    student = _student(db, m, u)
    department = db.query(EducationDepartment).filter_by(id=p.department_id, organization_id=m.organization_id, is_active=True).first()
    if not department or not _branch(m, department.branch_id) or (department.branch_id is not None and department.branch_id != student.branch_id):
        raise HTTPException(404, "Department not found")
    row = EducationStudentServiceRequest(organization_id=m.organization_id, branch_id=student.branch_id, student_id=student.id, department_id=department.id, category=p.category.strip().lower(), subject=p.subject.strip(), description=p.description.strip(), created_by=u.id)
    db.add(row); db.flush()
    _audit(db,m,u,"education.student_service.submitted","education_student_service_request",row.id)
    _commit(db); db.refresh(row)
    return _out(row)

@router.get("/service-requests")
def list_student_service_requests(student_id: int | None=Query(default=None,gt=0), status: str | None=None, m=Depends(active_membership), u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m,"read")
    q=db.query(EducationStudentServiceRequest).filter_by(organization_id=m.organization_id)
    if _role(m)=="student":
        own=_student(db,m,u); q=q.filter_by(student_id=own.id)
    elif student_id:
        q=q.filter_by(student_id=student_id)
    elif _role(m) not in DEPARTMENT_APPROVERS:
        raise HTTPException(403,"Student or authorised department staff access required")
    if status: q=q.filter_by(status=status)
    if _role(m) in DEPARTMENT_APPROVERS and _role(m) not in REGISTRY:
        department_ids=[x.id for x in db.query(EducationDepartment).filter_by(organization_id=m.organization_id,head_user_id=u.id).all()]
        q=q.filter(EducationStudentServiceRequest.department_id.in_(department_ids))
    return [_out(x) for x in q.order_by(EducationStudentServiceRequest.created_at.desc()).all() if _branch(m,x.branch_id)]

@router.patch("/service-requests/{request_id}")
def action_student_service_request(request_id:int,p:ServiceRequestAction,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in DEPARTMENT_APPROVERS: raise HTTPException(403,"Department or registry approval role required")
    row=_row(db,EducationStudentServiceRequest,m,request_id,"Service request")
    department=db.query(EducationDepartment).filter_by(id=row.department_id,organization_id=m.organization_id).first()
    if _role(m) not in REGISTRY and (not department or department.head_user_id != u.id): raise HTTPException(403,"Only the assigned head of this department may process its requests")
    if p.assigned_to and not db.query(Membership).filter_by(organization_id=m.organization_id,user_id=p.assigned_to,is_active=True).first(): raise HTTPException(404,"Active organisation assignee not found")
    if p.status=="approved" and _role(m) in REGISTRY: raise HTTPException(403,"The assigned department head must approve the service request before registry review")
    if p.status in {"approved","rejected","resolved"} and row.created_by==u.id: raise HTTPException(403,"A request creator cannot approve or resolve their own request")
    allowed={"submitted":{"assigned","in_review","rejected"},"assigned":{"in_review","awaiting_student","approved","rejected"},"in_review":{"awaiting_student","approved","rejected","resolved"},"awaiting_student":{"in_review","resolved","rejected"},"approved":{"resolved"},"rejected":set(),"resolved":set(),"withdrawn":set()}
    if p.status not in allowed.get(row.status,set()): raise HTTPException(409,f"Invalid request transition: {row.status} to {p.status}")
    row.status=p.status
    if p.assigned_to is not None: row.assigned_to=p.assigned_to
    if p.resolution: row.resolution=p.resolution.strip()
    if p.status in {"resolved","rejected"}: row.resolved_by=u.id
    _audit(db,m,u,"education.student_service."+p.status,"education_student_service_request",row.id,p.resolution)
    _commit(db);db.refresh(row);return _out(row)

@router.post("/clearances",status_code=201)
def create_departmental_clearances(p:ClearanceCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in REGISTRY: raise HTTPException(403,"Only registry staff can open clearance")
    student=_student(db,m,u,p.student_id)
    departments=db.query(EducationDepartment).filter_by(organization_id=m.organization_id,is_active=True).all()
    if not departments: raise HTTPException(409,"No active departments are configured")
    created=[]
    for department in departments:
        if department.branch_id is not None and department.branch_id != student.branch_id: continue
        if not _branch(m,department.branch_id): continue
        existing=db.query(EducationDepartmentalClearance).filter_by(organization_id=m.organization_id,student_id=student.id,department_id=department.id,clearance_type=p.clearance_type).first()
        if existing:
            if existing.status=="rejected": existing.status="pending";existing.reason="";existing.reviewed_by=None;existing.decided_at=None
            created.append(existing)
        else:
            row=EducationDepartmentalClearance(organization_id=m.organization_id,branch_id=student.branch_id,student_id=student.id,department_id=department.id,clearance_type=p.clearance_type,requested_by=u.id)
            db.add(row);created.append(row)
    _audit(db,m,u,"education.clearance.opened","education_student",student.id,p.clearance_type)
    _commit(db)
    return [_out(x) for x in created]

@router.get("/clearances")
def list_departmental_clearances(student_id:int|None=Query(default=None,gt=0),m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    q=db.query(EducationDepartmentalClearance).filter_by(organization_id=m.organization_id)
    if _role(m)=="student": q=q.filter_by(student_id=_student(db,m,u).id)
    elif student_id: q=q.filter_by(student_id=student_id)
    elif _role(m) not in DEPARTMENT_APPROVERS: raise HTTPException(403,"Clearance access denied")
    elif _role(m) not in REGISTRY:
        department_ids=[x.id for x in db.query(EducationDepartment).filter_by(organization_id=m.organization_id,head_user_id=u.id).all()]
        q=q.filter(EducationDepartmentalClearance.department_id.in_(department_ids))
    return [_out(x) for x in q.order_by(EducationDepartmentalClearance.created_at).all() if _branch(m,x.branch_id)]

@router.post("/clearances/{clearance_id}/decision")
def decide_departmental_clearance(clearance_id:int,p:ClearanceDecision,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in DEPARTMENT_APPROVERS: raise HTTPException(403,"Departmental approver role required")
    row=_row(db,EducationDepartmentalClearance,m,clearance_id,"Clearance")
    department=db.query(EducationDepartment).filter_by(id=row.department_id,organization_id=m.organization_id).first()
    if _role(m) not in REGISTRY and (not department or department.head_user_id != u.id): raise HTTPException(403,"Only the assigned head of this department may decide its clearance")
    if p.decision=="approve" and _role(m) in REGISTRY: raise HTTPException(403,"The assigned department head must approve the clearance before registry completion")
    if row.requested_by==u.id: raise HTTPException(403,"A clearance requester cannot approve their own clearance")
    if row.status not in {"pending","rejected"}: raise HTTPException(409,"Clearance has already been decided")
    row.status={"approve":"approved","reject":"rejected","waive":"waived"}[p.decision]
    row.reason=p.reason.strip();row.reviewed_by=u.id;row.decided_at=datetime.now(timezone.utc);row.registry_completed_by=None;row.registry_completed_at=None
    _audit(db,m,u,"education.clearance."+row.status,"education_departmental_clearance",row.id,row.reason)
    _commit(db);db.refresh(row);return _out(row)

def _student_outstanding_balance(db,m,student):
    invoices=db.query(AccountingInvoice).filter_by(organization_id=m.organization_id,education_student_id=student.id,invoice_type="receivable").filter(AccountingInvoice.status.in_(("posted", "partially_paid", "paid"))).all()
    return sum((Decimal(str(x.total or 0))-Decimal(str(x.amount_paid or 0)) for x in invoices),Decimal("0"))


@router.post("/students/{student_id}/finance-clearance")
def record_student_finance_clearance(student_id:int,p:FinanceClearanceIn,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"update")
    if _role(m) not in FINANCE_ROLES: raise HTTPException(403,"An authorised finance officer is required")
    student=_student(db,m,u,student_id)
    outstanding=_student_outstanding_balance(db,m,student)
    required=db.query(EducationDepartment).filter_by(organization_id=m.organization_id,is_active=True)
    if student.branch_id is not None: required=required.filter((EducationDepartment.branch_id==None)|(EducationDepartment.branch_id==student.branch_id))
    required_ids={x.id for x in required.all()}
    completed=db.query(EducationDepartmentalClearance).filter_by(organization_id=m.organization_id,student_id=student.id,clearance_type="graduation").all()
    completed_ids={x.department_id for x in completed if x.status in {"approved","waived"} and x.registry_completed_by is not None and x.registry_completed_at is not None}
    if not required_ids or not required_ids.issubset(completed_ids): raise HTTPException(409,"Registry must complete all required departmental clearances before Finance can attest")
    if outstanding>Decimal("0.00"):
        raise HTTPException(409,detail={"message":"Finance clearance is blocked while an outstanding balance remains","outstanding_balance":str(outstanding)})
    row=db.query(EducationFinanceClearance).filter_by(organization_id=m.organization_id,student_id=student.id).first()
    if row:
        row.status="cleared";row.balance_snapshot=outstanding;row.verified_by=u.id;row.reason=p.reason.strip();row.verified_at=datetime.now(timezone.utc)
    else:
        row=EducationFinanceClearance(organization_id=m.organization_id,branch_id=student.branch_id,student_id=student.id,status="cleared",balance_snapshot=outstanding,verified_by=u.id,reason=p.reason.strip(),verified_at=datetime.now(timezone.utc))
        db.add(row)
    db.flush()
    _audit(db,m,u,"education.finance_clearance.recorded","education_finance_clearance",row.id,p.reason)
    _commit(db);db.refresh(row);return _out(row)

@router.post("/clearances/{clearance_id}/registry-completion")
def complete_registry_clearance(clearance_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in REGISTRY: raise HTTPException(403,"Only registry staff can complete the final clearance verification")
    row=_row(db,EducationDepartmentalClearance,m,clearance_id,"Clearance")
    if row.status not in {"approved","waived"}: raise HTTPException(409,"Department approval or waiver is required before registry completion")
    if not row.reviewed_by or row.reviewed_by==u.id: raise HTTPException(403,"Registry completion must be performed by a different officer from the department reviewer")
    if row.registry_completed_at: raise HTTPException(409,"Registry clearance has already been completed")
    row.registry_completed_by=u.id;row.registry_completed_at=datetime.now(timezone.utc)
    _audit(db,m,u,"education.clearance.registry_completed","education_departmental_clearance",row.id,row.reason)
    _commit(db);db.refresh(row);return _out(row)

def _graduation_eligibility(db,m,student):
    programme=db.query(EducationProgramme).filter_by(id=student.programme_id,organization_id=m.organization_id).first()
    if not programme: raise HTTPException(409,"Student programme is missing")
    curricula = db.query(EducationCurriculum).filter_by(
        organization_id=m.organization_id,
        programme_id=student.programme_id,
        is_active=True,
    ).filter(EducationCurriculum.level <= student.current_level).all()
    curricula = [row for row in curricula if _branch(m, row.branch_id)]
    curriculum_levels = [row.level for row in curricula]
    expected_levels = set(range(1, student.current_level + 1))
    curricula_unambiguous = (
        len(curriculum_levels) == len(set(curriculum_levels))
        and set(curriculum_levels) == expected_levels
    )
    curriculum = next(
        (row for row in curricula if row.id == student.curriculum_id and row.level == student.current_level),
        None,
    )
    curriculum_ids = {row.id for row in curricula}
    curriculum_unit_rows = db.query(EducationCurriculumUnit).filter_by(
        organization_id=m.organization_id,
    ).filter(EducationCurriculumUnit.curriculum_id.in_(curriculum_ids)).all() if curriculum_ids else []
    curriculum_unit_rows = [row for row in curriculum_unit_rows if row.curriculum_id in curriculum_ids]
    curriculum_unit_ids = {row.unit_id for row in curriculum_unit_rows}
    required_unit_ids = {row.unit_id for row in curriculum_unit_rows if row.is_compulsory}
    curriculum_complete = curricula_unambiguous and curriculum is not None and bool(curriculum_unit_rows)
    results=(db.query(EducationPublishedResult,EducationExam,EducationUnit)
        .join(EducationExam,EducationExam.id==EducationPublishedResult.exam_id)
        .join(EducationUnit,EducationUnit.id==EducationExam.unit_id)
        .filter(EducationPublishedResult.organization_id==m.organization_id,EducationPublishedResult.student_id==student.id,EducationPublishedResult.status=="published",EducationPublishedResult.grade!="F").all())
    passed_units={exam.unit_id for result,exam,unit in results if unit.id in curriculum_unit_ids}
    credits_by_unit={unit.id:int(unit.credit_value) for result,exam,unit in results if unit.id in curriculum_unit_ids}
    earned=sum(credits_by_unit.get(unit_id, 0) for unit_id in passed_units)
    compulsory_units_met = bool(required_unit_ids) and required_unit_ids.issubset(passed_units)
    invoices=db.query(AccountingInvoice).filter_by(organization_id=m.organization_id,education_student_id=student.id,invoice_type="receivable").filter(AccountingInvoice.status.in_(("posted", "partially_paid", "paid"))).all()
    outstanding=sum((Decimal(str(x.total or 0))-Decimal(str(x.amount_paid or 0)) for x in invoices),Decimal("0"))
    clearances=db.query(EducationDepartmentalClearance).filter_by(organization_id=m.organization_id,student_id=student.id,clearance_type="graduation").all()
    if student.branch_id is not None: clearances=[x for x in clearances if x.branch_id is None or x.branch_id==student.branch_id]
    required_departments_q=db.query(EducationDepartment).filter_by(organization_id=m.organization_id,is_active=True)
    if student.branch_id is not None: required_departments_q=required_departments_q.filter((EducationDepartment.branch_id==None)|(EducationDepartment.branch_id==student.branch_id))
    required_departments=required_departments_q.count()
    finance_attestation = None
    if outstanding <= Decimal("0.00"):
        finance_attestation = db.query(EducationFinanceClearance).filter_by(
            organization_id=m.organization_id,
            student_id=student.id,
            status="cleared",
        ).first()
    checks={
      "student_active": student.status in {"active","completed"},
      "curriculum_assigned": curriculum_complete and bool(curriculum_unit_ids),
      "compulsory_units_met": compulsory_units_met,
      "academic_credits_met": curriculum_complete and compulsory_units_met and programme.total_credits is not None and Decimal(earned)>=Decimal(str(programme.total_credits)),
      "finance_cleared": outstanding<=Decimal("0.00") and finance_attestation is not None and finance_attestation.verified_by is not None and finance_attestation.verified_at is not None and Decimal(str(finance_attestation.balance_snapshot or 0))<=Decimal("0.00"),
      "departmental_clearance": required_departments>0 and len(clearances)>=required_departments and all(
          getattr(x, "status", None) in {"approved","waived"}
          and getattr(x, "registry_completed_by", None) is not None
          and getattr(x, "registry_completed_at", None) is not None
          for x in clearances
      ),
    }
    return {"eligible":all(checks.values()),"checks":checks,"curriculum_id":curriculum.id if curriculum else None,"curriculum_levels_assigned":len(set(curriculum_levels)),"curriculum_levels_required":student.current_level,"compulsory_units_required":len(required_unit_ids),"compulsory_units_passed":len(required_unit_ids.intersection(passed_units)),"earned_credits":earned,"required_credits":float(programme.total_credits) if programme.total_credits is not None else None,"outstanding_balance":str(outstanding),"passed_units":len(passed_units),"clearances_approved":sum(x.status in {"approved","waived"} for x in clearances),"clearances_required":required_departments}

@router.get("/students/{student_id}/graduation-eligibility")
def get_graduation_eligibility(student_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    student=_student(db,m,u,student_id)
    if _role(m) not in REGISTRY|{"student"}: raise HTTPException(403,"Graduation eligibility is restricted")
    return {"student_id":student.id,**_graduation_eligibility(db,m,student)}

@router.post("/students/me/graduation-applications",status_code=201)
def submit_graduation_application(p:GraduationSubmit,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m, "read")
    if _role(m)!="student": raise HTTPException(403,"Only the student can submit their graduation application")
    student=_student(db,m,u)
    year=db.query(EducationAcademicYear).filter_by(id=p.academic_year_id,organization_id=m.organization_id).first()
    if not year or not _branch(m,year.branch_id): raise HTTPException(404,"Academic year not found")
    eligibility=_graduation_eligibility(db,m,student)
    if not eligibility["eligible"]: raise HTTPException(409,detail={"message":"Student is not yet eligible to apply for graduation","eligibility":eligibility})
    row=EducationGraduationApplication(organization_id=m.organization_id,branch_id=student.branch_id,student_id=student.id,academic_year_id=year.id,status="submitted",eligibility_snapshot=eligibility,requested_by=u.id)
    db.add(row);db.flush();_audit(db,m,u,"education.graduation.submitted","education_graduation_application",row.id)
    _commit(db);db.refresh(row);return _out(row)

@router.get("/graduation-applications")
def list_graduation_applications(student_id:int|None=Query(default=None,gt=0),m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    q=db.query(EducationGraduationApplication).filter_by(organization_id=m.organization_id)
    if _role(m)=="student": q=q.filter_by(student_id=_student(db,m,u).id)
    elif student_id: q=q.filter_by(student_id=student_id)
    elif _role(m) not in REGISTRY: raise HTTPException(403,"Graduation registry access denied")
    return [_out(x) for x in q.order_by(EducationGraduationApplication.submitted_at.desc()).all() if _branch(m,x.branch_id)]

@router.post("/graduation-applications/{application_id}/decision")
def decide_graduation_application(application_id:int,p:GraduationDecision,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in REGISTRY: raise HTTPException(403,"Only registry staff can approve graduation applications")
    row=_row(db,EducationGraduationApplication,m,application_id,"Graduation application")
    if row.requested_by==u.id: raise HTTPException(403,"The application creator cannot approve the application")
    if row.status not in {"submitted","eligibility_review","awaiting_clearance"}: raise HTTPException(409,"Application has already been decided")
    student=_student(db,m,u,row.student_id)
    eligibility=_graduation_eligibility(db,m,student)
    if p.decision=="approve" and not eligibility["eligible"]: raise HTTPException(409,detail={"message":"Eligibility changed; approval blocked","eligibility":eligibility})
    row.status="approved" if p.decision=="approve" else "rejected";row.decision_reason=p.reason.strip();row.reviewed_by=u.id;row.decided_at=datetime.now(timezone.utc)
    _audit(db,m,u,"education.graduation."+row.status,"education_graduation_application",row.id,row.decision_reason)
    _commit(db);db.refresh(row);return _out(row)

@router.post("/graduation-applications/{application_id}/award-approval")
def approve_graduation_award(application_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in {"university_admin","org_admin","registrar"}: raise HTTPException(403,"Award approval authority required")
    row=_row(db,EducationGraduationApplication,m,application_id,"Graduation application")
    if row.status!="approved": raise HTTPException(409,"The graduation application must be independently approved first")
    if row.reviewed_by==u.id or row.requested_by==u.id: raise HTTPException(403,"Award approval requires an independent approver")
    student=_student(db,m,u,row.student_id)
    eligibility=_graduation_eligibility(db,m,student)
    if not eligibility["eligible"]: raise HTTPException(409,detail={"message":"Eligibility changed; award approval blocked","eligibility":eligibility})
    row.status="awarded";row.award_approved_by=u.id
    student.status="graduated"
    _audit(db,m,u,"education.graduation.award_approved","education_graduation_application",row.id)
    _commit(db);db.refresh(row);return _out(row)

@router.post("/graduation-applications/{application_id}/transcripts",status_code=201)
def issue_graduation_transcript(application_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in {"registrar","university_admin","org_admin"}: raise HTTPException(403,"Transcript issuance is restricted to registry")
    application=_row(db,EducationGraduationApplication,m,application_id,"Graduation application")
    if application.status!="awarded" or not application.award_approved_by: raise HTTPException(409,"An independently approved award is required before transcript issuance")
    if application.award_approved_by==u.id: raise HTTPException(403,"The award approver cannot issue the transcript for the same award")
    student=_student(db,m,u,application.student_id)
    existing=db.query(EducationTranscript).filter_by(organization_id=m.organization_id,graduation_application_id=application.id,student_id=student.id).first()
    if existing: raise HTTPException(409,"A transcript has already been issued for this award")
    results=(db.query(EducationPublishedResult,EducationExam,EducationUnit).join(EducationExam,EducationExam.id==EducationPublishedResult.exam_id).join(EducationUnit,EducationUnit.id==EducationExam.unit_id).filter(EducationPublishedResult.organization_id==m.organization_id,EducationPublishedResult.student_id==student.id,EducationPublishedResult.status=="published").order_by(EducationExam.semester_id,EducationUnit.code).all())
    snapshot={"student_number":student.student_number,"student_name":" ".join(x for x in [student.first_name,student.middle_name,student.last_name] if x),"programme_id":student.programme_id,"department_id":student.department_id,"academic_records":[{"exam_id":exam.id,"unit_id":unit.id,"unit_code":unit.code,"unit_name":unit.name,"credits":unit.credit_value,"score":str(result.total_score),"grade":result.grade,"remarks":result.remarks} for result,exam,unit in results],"graduation_application_id":application.id,"award_approved_by":application.award_approved_by}
    serial="TR-"+datetime.now(timezone.utc).strftime("%Y%m%d")+"-"+secrets.token_hex(5).upper()
    row=EducationTranscript(organization_id=m.organization_id,branch_id=student.branch_id,student_id=student.id,graduation_application_id=application.id,serial_number=serial,status="issued",academic_snapshot=snapshot,snapshot_sha256=hashlib.sha256(json.dumps(snapshot,sort_keys=True,separators=(",",":"),default=str).encode("utf-8")).hexdigest(),snapshot_hmac_sha256=_snapshot_digest(snapshot),issued_by=u.id)
    db.add(row);db.flush();_audit(db,m,u,"education.transcript.issued","education_transcript",row.id,serial)
    _commit(db);db.refresh(row);return _out(row)

@router.get("/students/me/transcripts")
def list_my_transcripts(m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    student=_student(db,m,u)
    rows=db.query(EducationTranscript).filter_by(organization_id=m.organization_id,student_id=student.id,status="issued").order_by(EducationTranscript.issued_at.desc()).all()
    return [_out(x) for x in rows if _branch(m,x.branch_id)]


@router.get("/transcripts/verify/{serial_number}")
def verify_transcript(serial_number:str,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    row=db.query(EducationTranscript).filter_by(organization_id=m.organization_id,serial_number=serial_number).first()
    if not row or not _branch(m,row.branch_id): raise HTTPException(404,"Transcript not found")
    if _role(m)=="student":
        student=_student(db,m,u)
        if row.student_id!=student.id: raise HTTPException(404,"Transcript not found")
    elif _role(m) not in REGISTRY:
        raise HTTPException(403,"Transcript verification is restricted to the student or registry")
    actual=_snapshot_digest(row.academic_snapshot)
    valid=row.status=="issued" and bool(row.snapshot_hmac_sha256) and hmac.compare_digest(actual,row.snapshot_hmac_sha256)
    return {"serial_number":row.serial_number,"status":row.status,"authentic":valid,"issued_at":row.issued_at.isoformat() if row.issued_at else None,"issued_by":row.issued_by}

@router.post("/students/me/transcripts/{transcript_id}/verify")
def verify_my_transcript(transcript_id: int, m=Depends(active_membership), u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m, "read")
    if _role(m) != "student":
        raise HTTPException(403, "Only the transcript holder can acknowledge transcript verification")
    student = _student(db, m, u)
    transcript = db.query(EducationTranscript).filter_by(
        id=transcript_id,
        organization_id=m.organization_id,
        student_id=student.id,
    ).first()
    if not transcript or not _branch(m, transcript.branch_id):
        raise HTTPException(404, "Transcript not found")
    if transcript.status != "issued":
        raise HTTPException(409, "Only an issued transcript can be verified")
    actual_digest = _snapshot_digest(transcript.academic_snapshot)
    if not hmac.compare_digest(str(transcript.snapshot_hmac_sha256 or ""), actual_digest):
        _audit(db, m, u, "education.transcript.integrity_failed", "education_transcript", transcript.id, transcript.serial_number)
        _commit(db)
        raise HTTPException(409, "Transcript integrity verification failed; contact the registry")
    if transcript.student_verified_at is None:
        transcript.student_verified_at = datetime.now(timezone.utc)
        transcript.student_verified_by = u.id
        _audit(db, m, u, "education.transcript.student_verified", "education_transcript", transcript.id, transcript.serial_number)
        _commit(db)
        db.refresh(transcript)
    return {
        "transcript_id": transcript.id,
        "serial_number": transcript.serial_number,
        "integrity_valid": True,
        "student_verified": transcript.student_verified_at is not None,
        "student_verified_at": transcript.student_verified_at.isoformat() if transcript.student_verified_at else None,
    }


@router.get("/students/me/transcripts/{transcript_id}/pdf")
def download_my_transcript(transcript_id: int, m=Depends(active_membership), u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m, "read")
    if _role(m) != "student":
        raise HTTPException(403, "Only students can download their own transcript")
    student = _student(db, m, u)
    transcript = db.query(EducationTranscript).filter_by(
        id=transcript_id,
        organization_id=m.organization_id,
        student_id=student.id,
        status="issued",
    ).first()
    if not transcript or not _branch(m, transcript.branch_id):
        raise HTTPException(404, "Issued transcript not found")
    snapshot = transcript.academic_snapshot or {}
    actual = _snapshot_digest(snapshot)
    if not hmac.compare_digest(str(transcript.snapshot_hmac_sha256 or ""), actual):
        raise HTTPException(409, "Transcript integrity verification failed; contact the registry")

    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    width, height = A4
    pdf.setTitle(f"Academic Transcript - {transcript.serial_number}")
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawCentredString(width / 2, height - 60, "OFFICIAL ACADEMIC TRANSCRIPT")
    pdf.setFont("Helvetica", 10)
    lines = [
        f"Student: {snapshot.get('student_name') or ' '.join(x for x in [student.first_name, student.middle_name, student.last_name] if x)}",
        f"Student Number: {snapshot.get('student_number') or student.student_number}",
        f"Serial Number: {transcript.serial_number}",
        f"Issued: {transcript.issued_at.strftime('%d %B %Y') if transcript.issued_at else 'N/A'}",
        "",
        "ACADEMIC RECORD",
    ]
    y = height - 105
    for line in lines:
        pdf.drawString(72, y, line)
        y -= 22
    records = snapshot.get("academic_records") or []
    for record in records:
        if not isinstance(record, dict):
            continue
        pdf.drawString(
            72,
            y,
            f"{record.get('unit_code', '')}  {record.get('unit_name', '')}  "
            f"{record.get('credits', '')} cr  {record.get('score', '')}  Grade {record.get('grade', '')}",
        )
        y -= 18
        if y < 100:
            pdf.showPage()
            y = height - 60
    if not records:
        pdf.drawString(72, y, "No published academic records are included.")
        y -= 18
    pdf.setStrokeColorRGB(0.2, 0.2, 0.2)
    pdf.line(72, 82, width - 72, 82)
    pdf.setFont("Helvetica", 8)
    pdf.drawString(72, 64, "Integrity-protected OneCore education record. Verify the serial number with the institution registry.")
    pdf.showPage()
    pdf.save()
    content = output.getvalue()
    digest = hashlib.sha256(content).hexdigest()
    safe_serial = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in transcript.serial_number)
    return StreamingResponse(
        iter([content]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="transcript-{safe_serial}.pdf"',
            "X-Transcript-Algorithm": "SHA-256",
            "X-Transcript-Digest": digest,
            "Cache-Control": "no-store, private",
        },
    )


@router.get("/transcripts/{transcript_id}/pdf")
def download_authorised_transcript(transcript_id: int, m=Depends(active_membership), u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m, "read")
    role = _role(m)
    if role not in REGISTRY | {"student"}:
        raise HTTPException(403, "Transcript downloads are restricted to the student or authorised registry staff")
    transcript = db.query(EducationTranscript).filter_by(
        id=transcript_id,
        organization_id=m.organization_id,
        status="issued",
    ).first()
    if not transcript or not _branch(m, transcript.branch_id):
        raise HTTPException(404, "Issued transcript not found")
    student = _student(db, m, u, transcript.student_id)
    if role == "student" and transcript.student_id != student.id:
        raise HTTPException(404, "Issued transcript not found")
    snapshot = transcript.academic_snapshot or {}
    actual = _snapshot_digest(snapshot)
    if not hmac.compare_digest(str(transcript.snapshot_hmac_sha256 or ""), actual):
        raise HTTPException(409, "Transcript integrity verification failed")

    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    width, height = A4
    pdf.setTitle(f"Academic Transcript - {transcript.serial_number}")
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawCentredString(width / 2, height - 60, "OFFICIAL ACADEMIC TRANSCRIPT")
    pdf.setFont("Helvetica", 10)
    lines = [
        f"Student: {' '.join(x for x in [student.first_name, student.middle_name, student.last_name] if x)}",
        f"Student Number: {student.student_number}",
        f"Serial Number: {transcript.serial_number}",
        f"Issued: {transcript.issued_at.strftime('%d %B %Y') if transcript.issued_at else 'N/A'}",
    ]
    y = height - 105
    for line in lines:
        pdf.drawString(72, y, line)
        y -= 22
    for record in snapshot.get("academic_records") or []:
        if isinstance(record, dict):
            pdf.drawString(
                72,
                y,
                f"{record.get('unit_code', '')}  {record.get('unit_name', '')}  "
                f"{record.get('credits', '')} cr  {record.get('score', '')}  Grade {record.get('grade', '')}",
            )
            y -= 18
    pdf.setStrokeColorRGB(0.2, 0.2, 0.2)
    pdf.line(72, 82, width - 72, 82)
    pdf.setFont("Helvetica", 8)
    pdf.drawString(72, 64, f"Integrity-protected OneCore transcript | Serial {transcript.serial_number}")
    pdf.showPage()
    pdf.save()
    content = output.getvalue()
    digest = hashlib.sha256(content).hexdigest()
    safe_serial = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in transcript.serial_number)
    return StreamingResponse(
        iter([content]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="transcript-{safe_serial}.pdf"',
            "X-Transcript-Algorithm": "SHA-256",
            "X-Transcript-Digest": digest,
            "Cache-Control": "no-store, private",
        },
    )
