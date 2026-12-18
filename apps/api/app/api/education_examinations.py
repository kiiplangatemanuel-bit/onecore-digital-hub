"""University examination registration, eligibility, marking, moderation and publication."""
from datetime import datetime, timezone
from io import BytesIO, StringIO
import csv
import hashlib
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch
from app.core.models import AuditEvent, User
from app.core.education_models import EducationStudent
from app.core.education_academic_models import EducationSemester, EducationUnit, EducationCourseRegistration, EducationLecturerAssignment, EducationAttendanceSession, EducationAttendanceRecord
from app.core.education_exam_models import EducationExam, EducationExamRegistration, EducationAssessment, EducationAssessmentMark, EducationPublishedResult

router = APIRouter(prefix="/api/v1/education/examinations", tags=["education-examinations"])
REGISTRY = {"org_admin", "branch_admin", "registrar", "university_admin"}
MODERATORS = REGISTRY | {"exam_moderator"}

def _role(m): return (m.role or "").lower()
def _branch_ok(m, branch_id):
    return branch_id is None or can_access_branch(m, branch_id)
def _row(db, model, m, rid, label):
    row = db.query(model).filter_by(id=rid, organization_id=m.organization_id).first()
    if not row or not _branch_ok(m, getattr(row, "branch_id", None)):
        raise HTTPException(404, f"{label} not found")
    return row
def _audit(db, m, u, action, kind, rid, detail=""):
    db.add(AuditEvent(organization_id=m.organization_id, actor_user_id=u.id, action=action, resource_type=kind, resource_id=str(rid), detail=detail[:1000]))
def _commit(db):
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A duplicate or invalid examination record already exists")
def _out(row):
    result = {}
    for c in row.__table__.columns:
        value = getattr(row, c.name)
        result[c.name] = value.isoformat() if isinstance(value, datetime) else float(value) if isinstance(value, Decimal) else value
    return result
def _assigned(db, m, user_id, exam):
    return db.query(EducationLecturerAssignment).filter_by(organization_id=m.organization_id, semester_id=exam.semester_id, unit_id=exam.unit_id, lecturer_user_id=user_id).first() is not None
def _student_for_user(db, m, u):
    return db.query(EducationStudent).filter_by(organization_id=m.organization_id, user_id=u.id).first()

class ExamCreate(BaseModel):
    semester_id: int = Field(gt=0)
    unit_id: int = Field(gt=0)
    code: str = Field(min_length=2, max_length=48)
    name: str = Field(min_length=2, max_length=180)
    exam_date: datetime | None = None
    registration_opens_at: datetime | None = None
    registration_closes_at: datetime | None = None
    minimum_attendance_percent: int = Field(default=75, ge=0, le=100)
    @model_validator(mode="after")
    def dates_ordered(self):
        if self.registration_opens_at and self.registration_closes_at and self.registration_closes_at <= self.registration_opens_at:
            raise ValueError("Registration closing must follow opening")
        return self
class ExamStatus(BaseModel):
    status: str = Field(pattern="^(registration_open|registration_closed|in_progress|marking|moderation|cancelled)$")
class ExamRegistrationCreate(BaseModel):
    student_id: int | None = Field(default=None, gt=0)
    override_reason: str = Field(default="", max_length=1200)
class AssessmentCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    maximum_score: Decimal = Field(gt=0, le=100000)
    weight_percent: Decimal = Field(gt=0, le=100)
class MarkInput(BaseModel):
    student_id: int = Field(gt=0)
    score: Decimal = Field(ge=0)
    feedback: str = Field(default="", max_length=1200)
class MarksBatch(BaseModel):
    marks: list[MarkInput] = Field(min_length=1, max_length=1000)
    @model_validator(mode="after")
    def unique_students(self):
        ids = [x.student_id for x in self.marks]
        if len(ids) != len(set(ids)): raise ValueError("Each student may be marked only once per batch")
        return self
class ModerationDecision(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    reason: str = Field(min_length=3, max_length=1200)

@router.get("")
def list_examinations(semester_id: int | None = Query(default=None, gt=0), unit_id: int | None = Query(default=None, gt=0), m=Depends(active_membership), u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m, "read")
    q = db.query(EducationExam).filter_by(organization_id=m.organization_id)
    if semester_id: q=q.filter_by(semester_id=semester_id)
    if unit_id: q=q.filter_by(unit_id=unit_id)
    rows=q.order_by(EducationExam.created_at.desc()).all()
    role=_role(m)
    if role=="student":
        own=_student_for_user(db,m,u)
        if not own: return []
        ids={x.exam_id for x in db.query(EducationExamRegistration).filter_by(organization_id=m.organization_id,student_id=own.id).all()}
        rows=[x for x in rows if x.id in ids]
    elif role=="lecturer":
        rows=[x for x in rows if _assigned(db,m,u.id,x)]
    elif role not in REGISTRY: raise HTTPException(403,"Examinations are restricted to students, assigned lecturers and registry staff")
    return [_out(x) for x in rows if _branch_ok(m,x.branch_id)]

@router.post("", status_code=201)
def create_examination(p: ExamCreate, m=Depends(active_membership), u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in REGISTRY: raise HTTPException(403,"Only registry staff can schedule examinations")
    sem=_row(db,EducationSemester,m,p.semester_id,"Semester")
    unit=_row(db,EducationUnit,m,p.unit_id,"Unit")
    if sem.branch_id and unit.branch_id and sem.branch_id!=unit.branch_id: raise HTTPException(422,"Semester and unit branches do not match")
    if sem.status=="closed": raise HTTPException(409,"Cannot schedule an examination in a closed semester")
    if p.exam_date and not (datetime.combine(sem.start_date, datetime.min.time(), tzinfo=p.exam_date.tzinfo) <= p.exam_date <= datetime.combine(sem.end_date, datetime.max.time(), tzinfo=p.exam_date.tzinfo)):
        raise HTTPException(422,"Examination date must fall within the selected semester")
    x=EducationExam(organization_id=m.organization_id,branch_id=sem.branch_id or unit.branch_id,semester_id=sem.id,unit_id=unit.id,code=p.code.strip().upper(),name=p.name.strip(),exam_date=p.exam_date,registration_opens_at=p.registration_opens_at,registration_closes_at=p.registration_closes_at,minimum_attendance_percent=p.minimum_attendance_percent,status="draft",created_by=u.id)
    db.add(x);db.flush();_audit(db,m,u,"education.exam.created","education_exam",x.id,x.code);_commit(db);db.refresh(x);return _out(x)

@router.patch("/{exam_id}/status")
def update_exam_status(exam_id:int,p:ExamStatus,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in REGISTRY: raise HTTPException(403,"Only registry staff can manage examination lifecycle")
    exam=_row(db,EducationExam,m,exam_id,"Examination")
    allowed={"draft":{"registration_open","cancelled"},"registration_open":{"registration_closed","cancelled"},"registration_closed":{"in_progress","cancelled"},"in_progress":{"marking","cancelled"},"marking":{"moderation","cancelled"},"moderation":{"marking"},"published":set(),"cancelled":set()}
    if p.status not in allowed.get(exam.status,set()): raise HTTPException(409,f"Invalid examination transition: {exam.status} to {p.status}")
    if p.status=="registration_open":
        semester=_row(db,EducationSemester,m,exam.semester_id,"Semester")
        if semester.status!="open": raise HTTPException(409,"Examination registration requires an open semester")
    if p.status=="moderation":
        assessments=db.query(EducationAssessment).filter_by(organization_id=m.organization_id,exam_id=exam.id).all()
        if not assessments or any(a.status not in {"marking_closed","moderation","approved"} for a in assessments):
            raise HTTPException(409,"All assessment marking must be closed before moderation")
    exam.status=p.status
    _audit(db,m,u,"education.exam.status_changed","education_exam",exam.id,p.status);_commit(db);db.refresh(exam);return _out(exam)

def _eligibility(db,m,exam,student):
    if student.status!="active": return 0,"Student is not active"
    if not _branch_ok(m,student.branch_id): return 0,"Student is outside branch scope"
    registration=db.query(EducationCourseRegistration).filter_by(organization_id=m.organization_id,student_id=student.id,semester_id=exam.semester_id,unit_id=exam.unit_id,status="registered").first()
    if not registration: return 0,"Student is not registered for this unit and semester"
    session_query=db.query(EducationAttendanceSession).filter_by(organization_id=m.organization_id,semester_id=exam.semester_id,unit_id=exam.unit_id)
    if exam.branch_id is not None: session_query=session_query.filter_by(branch_id=exam.branch_id)
    sessions=session_query.all()
    if not sessions: return 0,"Attendance has not been recorded for this unit"
    session_ids=[x.id for x in sessions]
    records=db.query(EducationAttendanceRecord).filter(EducationAttendanceRecord.organization_id==m.organization_id,EducationAttendanceRecord.student_id==student.id,EducationAttendanceRecord.session_id.in_(session_ids)).all()
    attended=sum(1 for x in records if x.status in {"present","late"})
    percent=int((attended*100)/len(sessions))
    if percent < exam.minimum_attendance_percent: return percent,f"Attendance {percent}% is below required {exam.minimum_attendance_percent}%"
    return percent,"Eligible: active student, registered unit and attendance requirement met"

@router.post("/{exam_id}/registrations",status_code=201)
def register_exam_candidate(exam_id:int,p:ExamRegistrationCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    exam=_row(db,EducationExam,m,exam_id,"Examination")
    if exam.status!="registration_open": raise HTTPException(409,"Examination registration is not open")
    now=datetime.now(timezone.utc)
    if exam.registration_opens_at and now<exam.registration_opens_at: raise HTTPException(409,"Registration window has not opened")
    if exam.registration_closes_at and now>exam.registration_closes_at: raise HTTPException(409,"Registration window has closed")
    role=_role(m)
    if role=="student":
        own=_student_for_user(db,m,u)
        if not own or (p.student_id is not None and p.student_id!=own.id): raise HTTPException(404,"Student record not found")
        student=own
        if p.override_reason.strip(): raise HTTPException(403,"Students cannot override examination eligibility")
    elif role in REGISTRY:
        require_permission(m,"manage")
        if p.student_id is None: raise HTTPException(422,"student_id is required for registry registration")
        student=_row(db,EducationStudent,m,p.student_id,"Student")
    else: raise HTTPException(403,"Only students and registry staff can register examination candidates")
    percent,reason=_eligibility(db,m,exam,student)
    status="eligible" if reason.startswith("Eligible:") else "ineligible"
    override=p.override_reason.strip()
    if status=="ineligible" and override:
        if role not in REGISTRY: raise HTTPException(403,"Only registry staff can approve eligibility overrides")
        status="approved_override"
    elif override:
        raise HTTPException(422,"An override reason is only accepted for an ineligible candidate")
    row=EducationExamRegistration(organization_id=m.organization_id,branch_id=student.branch_id,exam_id=exam.id,student_id=student.id,status=status,eligibility_reason=reason,attendance_percent=percent,override_reason=override,registered_by=u.id)
    db.add(row);db.flush();_audit(db,m,u,"education.exam.candidate_registered","education_exam_registration",row.id,f"exam_id={exam.id};student_id={student.id};status={status}");_commit(db);db.refresh(row);return _out(row)

@router.get("/{exam_id}/registrations")
def list_exam_registrations(exam_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read");exam=_row(db,EducationExam,m,exam_id,"Examination")
    role=_role(m);q=db.query(EducationExamRegistration).filter_by(organization_id=m.organization_id,exam_id=exam.id)
    if role=="student":
        own=_student_for_user(db,m,u)
        if not own:return []
        q=q.filter_by(student_id=own.id)
    elif role=="lecturer":
        if not _assigned(db,m,u.id,exam):raise HTTPException(403,"You are not assigned to this examination unit")
    elif role not in REGISTRY:raise HTTPException(403,"Candidate lists are restricted")
    return [_out(x) for x in q.all() if _branch_ok(m,x.branch_id)]

@router.post("/{exam_id}/assessments",status_code=201)
def create_assessment(exam_id:int,p:AssessmentCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create");exam=_row(db,EducationExam,m,exam_id,"Examination")
    if _role(m)=="lecturer":
        if not _assigned(db,m,u.id,exam):raise HTTPException(403,"You are not assigned to this examination unit")
    elif _role(m) not in REGISTRY:raise HTTPException(403,"Assessment creation is restricted to assigned lecturers and registry staff")
    if exam.status not in {"registration_closed","in_progress","marking"}:raise HTTPException(409,"Assessments can only be configured after candidate registration closes")
    if exam.status=="marking" and _role(m) not in REGISTRY:raise HTTPException(403,"Registry must authorise assessment changes during marking")
    total=db.query(EducationAssessment).filter_by(organization_id=m.organization_id,exam_id=exam.id).all()
    if sum((Decimal(str(x.weight_percent)) for x in total),Decimal("0"))+p.weight_percent>100:raise HTTPException(422,"Assessment weights cannot exceed 100 percent")
    x=EducationAssessment(organization_id=m.organization_id,branch_id=exam.branch_id,exam_id=exam.id,code=p.code.strip().upper(),name=p.name.strip(),maximum_score=p.maximum_score,weight_percent=p.weight_percent,status="open",created_by=u.id)
    db.add(x);db.flush();_audit(db,m,u,"education.assessment.created","education_assessment",x.id,x.code);_commit(db);db.refresh(x);return _out(x)

@router.get("/{exam_id}/assessments")
def list_assessments(exam_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read");exam=_row(db,EducationExam,m,exam_id,"Examination")
    role=_role(m)
    if role=="lecturer" and not _assigned(db,m,u.id,exam):raise HTTPException(403,"You are not assigned to this examination unit")
    if role=="student":
        own=_student_for_user(db,m,u)
        candidate=db.query(EducationExamRegistration).filter(EducationExamRegistration.organization_id==m.organization_id,EducationExamRegistration.exam_id==exam.id,EducationExamRegistration.student_id==(own.id if own else -1),EducationExamRegistration.status.in_(["eligible","approved_override"])).first()
        if not candidate:raise HTTPException(404,"Examination not found")
    elif role not in REGISTRY|{"lecturer"}:raise HTTPException(403,"Assessment access is restricted")
    return [_out(x) for x in db.query(EducationAssessment).filter_by(organization_id=m.organization_id,exam_id=exam.id).all()]

@router.post("/assessments/{assessment_id}/marks",status_code=200)
def save_assessment_marks(assessment_id:int,p:MarksBatch,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create");assessment=_row(db,EducationAssessment,m,assessment_id,"Assessment")
    exam=_row(db,EducationExam,m,assessment.exam_id,"Examination")
    if assessment.status!="open" or exam.status not in {"in_progress","marking"}:raise HTTPException(409,"Assessment marking is not open")
    if _role(m)=="lecturer":
        if not _assigned(db,m,u.id,exam):raise HTTPException(403,"You are not assigned to this examination unit")
    elif _role(m) not in REGISTRY:raise HTTPException(403,"Only assigned lecturers and registry staff can enter marks")
    saved=0
    for item in p.marks:
        if item.score>Decimal(str(assessment.maximum_score)):raise HTTPException(422,"A mark cannot exceed the assessment maximum")
        candidate=db.query(EducationExamRegistration).filter_by(organization_id=m.organization_id,exam_id=exam.id,student_id=item.student_id).filter(EducationExamRegistration.status.in_(["eligible","approved_override"])).first()
        if not candidate:raise HTTPException(422,f"Student {item.student_id} is not an eligible examination candidate")
        row=db.query(EducationAssessmentMark).filter_by(organization_id=m.organization_id,assessment_id=assessment.id,student_id=item.student_id).with_for_update().first()
        if row and row.moderation_status=="approved":raise HTTPException(409,"An approved mark cannot be edited; request a formal result amendment")
        if row:
            row.score=item.score;row.feedback=item.feedback.strip();row.marked_by=u.id;row.moderation_status="pending";row.moderated_by=None;row.moderation_reason=""
        else:
            row=EducationAssessmentMark(organization_id=m.organization_id,branch_id=exam.branch_id,assessment_id=assessment.id,student_id=item.student_id,score=item.score,feedback=item.feedback.strip(),marked_by=u.id)
            db.add(row)
        saved+=1
    _audit(db,m,u,"education.assessment.marks_saved","education_assessment",assessment.id,f"count={saved}");_commit(db)
    return {"assessment_id":assessment.id,"marks_saved":saved}


@router.post("/assessments/{assessment_id}/marks/upload", status_code=200)
async def upload_assessment_marks_csv(
    assessment_id: int,
    file: UploadFile = File(...),
    m=Depends(active_membership),
    u: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(m, "create")
    assessment = _row(db, EducationAssessment, m, assessment_id, "Assessment")
    exam = _row(db, EducationExam, m, assessment.exam_id, "Examination")
    role = _role(m)
    if role == "lecturer":
        if not _assigned(db, m, u.id, exam):
            raise HTTPException(403, "Lecturers can upload marks only for units assigned to them")
    elif role not in REGISTRY:
        raise HTTPException(403, "Only assigned lecturers and authorised registry staff can upload marks")
    if assessment.status != "open" or exam.status not in {"in_progress", "marking"}:
        raise HTTPException(409, "Assessment marking is not open")
    if (file.content_type or "").lower() not in {"text/csv", "application/vnd.ms-excel", "application/csv"}:
        raise HTTPException(422, "Upload must be a CSV file")
    content = await file.read(5 * 1024 * 1024)
    if len(content) == 5 * 1024 * 1024:
        raise HTTPException(413, "Marks CSV exceeds the 5 MB upload limit")
    try:
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(StringIO(text))
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "Marks CSV must be UTF-8 encoded") from exc
    reader.fieldnames = [name.strip() if name else "" for name in reader.fieldnames or []]
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise HTTPException(422, "Marks CSV headers must be unique")
    required = {"student_id", "score"}
    if not reader.fieldnames or not required.issubset(reader.fieldnames):
        raise HTTPException(422, "Marks CSV headers must include student_id and score")
    marks = []
    seen = set()
    for line, row in enumerate(reader, start=2):
        try:
            student_id = int(str(row.get("student_id", "")).strip())
            score = Decimal(str(row.get("score", "")).strip())
            feedback = str(row.get("feedback", "")).strip()[:1200]
        except Exception as exc:
            raise HTTPException(422, f"Invalid marks CSV row {line}") from exc
        if student_id in seen:
            raise HTTPException(422, f"Duplicate student_id at CSV row {line}")
        seen.add(student_id)
        if score < 0 or score > Decimal(str(assessment.maximum_score)):
            raise HTTPException(422, f"Invalid score at CSV row {line}")
        marks.append(MarksBatch(
            marks=[MarkInput(student_id=student_id, score=score, feedback=feedback)]
        ).marks[0])
    if not marks:
        raise HTTPException(422, "Marks CSV contains no student rows")
    payload = MarksBatch(marks=marks)
    return save_assessment_marks(assessment_id, payload, m, u, db)


@router.get("/assessments/{assessment_id}/marks/export.csv")
def export_assessment_marks_csv(
    assessment_id: int,
    m=Depends(active_membership),
    u: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(m, "read")
    assessment = _row(db, EducationAssessment, m, assessment_id, "Assessment")
    exam = _row(db, EducationExam, m, assessment.exam_id, "Examination")
    role = _role(m)
    if role == "lecturer" and not _assigned(db, m, u.id, exam):
        raise HTTPException(403, "Lecturers can export marks only for units assigned to them")
    if role not in REGISTRY | {"lecturer", "exam_moderator"}:
        raise HTTPException(403, "Marks export is restricted to assigned lecturers and authorised academic staff")
    marks = db.query(EducationAssessmentMark).filter_by(
        organization_id=m.organization_id,
        assessment_id=assessment.id,
    ).order_by(EducationAssessmentMark.student_id).all()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["student_id", "student_number", "score", "maximum_score", "feedback", "moderation_status"])
    for mark in marks:
        if not _branch_ok(m, mark.branch_id):
            continue
        student = db.query(EducationStudent).filter_by(
            id=mark.student_id,
            organization_id=m.organization_id,
        ).first()
        writer.writerow([
            mark.student_id,
            student.student_number if student else "",
            str(mark.score),
            str(assessment.maximum_score),
            mark.feedback,
            mark.moderation_status,
        ])
    content = output.getvalue()
    _audit(db, m, u, "education.assessment.marks_exported", "education_assessment", assessment.id,
           f"rows={len(marks)}")
    _commit(db)
    return StreamingResponse(
        iter([content.encode("utf-8")]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="assessment-{assessment.id}-marks.csv"',
            "Cache-Control": "no-store, private",
        },
    )

@router.post("/assessments/{assessment_id}/close-marking")
def close_assessment_marking(assessment_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage");assessment=_row(db,EducationAssessment,m,assessment_id,"Assessment")
    exam=_row(db,EducationExam,m,assessment.exam_id,"Examination")
    if _role(m) not in REGISTRY:raise HTTPException(403,"Only registry staff can close marking")
    if assessment.status!="open":raise HTTPException(409,"Only an open assessment can be closed for marking")
    candidates=db.query(EducationExamRegistration).filter(EducationExamRegistration.organization_id==m.organization_id,EducationExamRegistration.exam_id==exam.id,EducationExamRegistration.status.in_(["eligible","approved_override"])).count()
    marks=db.query(EducationAssessmentMark).filter_by(organization_id=m.organization_id,assessment_id=assessment.id).count()
    if marks<candidates:raise HTTPException(409,"Every eligible candidate must have a mark before marking can close")
    assessment.status="marking_closed";_audit(db,m,u,"education.assessment.marking_closed","education_assessment",assessment.id);_commit(db);db.refresh(assessment);return _out(assessment)

@router.post("/assessments/{assessment_id}/reopen")
def reopen_assessment_marking(assessment_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in REGISTRY:raise HTTPException(403,"Only registry staff can reopen assessment marking")
    assessment=_row(db,EducationAssessment,m,assessment_id,"Assessment")
    exam=_row(db,EducationExam,m,assessment.exam_id,"Examination")
    rejected=db.query(EducationAssessmentMark).filter_by(organization_id=m.organization_id,assessment_id=assessment.id,moderation_status="rejected").count()
    if assessment.status not in {"marking_closed","moderation"} or rejected==0:raise HTTPException(409,"Only an assessment with rejected marks can be reopened")
    if exam.status not in {"marking","moderation"}:raise HTTPException(409,"Examination is not in a mark-correction stage")
    assessment.status="open"
    if exam.status=="moderation":exam.status="marking"
    _audit(db,m,u,"education.assessment.reopened","education_assessment",assessment.id,f"rejected_marks={rejected}")
    _commit(db);db.refresh(assessment);return _out(assessment)

@router.post("/assessments/{assessment_id}/moderation/{mark_id}")
def moderate_assessment_mark(assessment_id:int,mark_id:int,p:ModerationDecision,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in MODERATORS:raise HTTPException(403,"Only registry staff or appointed exam moderators can moderate marks")
    assessment=_row(db,EducationAssessment,m,assessment_id,"Assessment")
    mark=db.query(EducationAssessmentMark).filter_by(id=mark_id,organization_id=m.organization_id,assessment_id=assessment.id).first()
    if not mark or not _branch_ok(m,mark.branch_id):raise HTTPException(404,"Mark not found")
    if mark.marked_by==u.id:raise HTTPException(403,"A marker cannot moderate their own mark")
    if assessment.status not in {"marking_closed","moderation"}:raise HTTPException(409,"Marking must be closed before moderation")
    mark.moderation_status="approved" if p.decision=="approve" else "rejected"
    mark.moderation_reason=p.reason.strip();mark.moderated_by=u.id;mark.moderated_at=datetime.now(timezone.utc)
    assessment.status="moderation"
    _audit(db,m,u,f"education.assessment.mark.{p.decision}","education_assessment_mark",mark.id,p.reason);_commit(db);db.refresh(mark);return _out(mark)

@router.post("/assessments/{assessment_id}/approve")
def approve_assessment(assessment_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in MODERATORS:raise HTTPException(403,"Only exam moderators and registry staff can approve an assessment")
    assessment=_row(db,EducationAssessment,m,assessment_id,"Assessment")
    marks=db.query(EducationAssessmentMark).filter_by(organization_id=m.organization_id,assessment_id=assessment.id).all()
    if not marks or any(x.moderation_status!="approved" for x in marks):raise HTTPException(409,"All marks must be moderated and approved")
    if any(x.marked_by==u.id for x in marks):raise HTTPException(403,"A marker cannot approve their own assessment")
    assessment.status="approved";assessment.approved_by=u.id
    _audit(db,m,u,"education.assessment.approved","education_assessment",assessment.id);_commit(db);db.refresh(assessment);return _out(assessment)

def _grade(score):
    if score>=70:return "A","Distinction"
    if score>=60:return "B","Credit"
    if score>=50:return "C","Pass"
    if score>=40:return "D","Pass"
    return "F","Fail"

@router.post("/{exam_id}/publish")
def publish_examination_results(exam_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in {"registrar","university_admin","org_admin"}:raise HTTPException(403,"Only the registry results authority can publish results")
    exam=_row(db,EducationExam,m,exam_id,"Examination")
    if exam.status!="moderation":raise HTTPException(409,"Examination must be in moderation before publication")
    assessments=db.query(EducationAssessment).filter_by(organization_id=m.organization_id,exam_id=exam.id).all()
    if not assessments or any(x.status!="approved" for x in assessments):raise HTTPException(409,"Every assessment must be approved before publication")
    marker_ids={x[0] for x in db.query(EducationAssessmentMark.marked_by).join(EducationAssessment,EducationAssessment.id==EducationAssessmentMark.assessment_id).filter(EducationAssessment.organization_id==m.organization_id,EducationAssessment.exam_id==exam.id).distinct().all()}
    if u.id in marker_ids:raise HTTPException(403,"A marker cannot publish results for the same examination")
    weight=sum((Decimal(str(x.weight_percent)) for x in assessments),Decimal("0"))
    if weight!=Decimal("100"):raise HTTPException(409,"Approved assessment weights must total exactly 100 percent")
    candidates=db.query(EducationExamRegistration).filter(EducationExamRegistration.organization_id==m.organization_id,EducationExamRegistration.exam_id==exam.id,EducationExamRegistration.status.in_(["eligible","approved_override"])).all()
    if not candidates:raise HTTPException(409,"There are no eligible examination candidates")
    for candidate in candidates:
        weighted=Decimal("0")
        for assessment in assessments:
            mark=db.query(EducationAssessmentMark).filter_by(organization_id=m.organization_id,assessment_id=assessment.id,student_id=candidate.student_id,moderation_status="approved").first()
            if not mark:raise HTTPException(409,f"Missing approved mark for student {candidate.student_id}")
            weighted += (Decimal(str(mark.score))/Decimal(str(assessment.maximum_score)))*Decimal(str(assessment.weight_percent))
        total=weighted.quantize(Decimal("0.01"));grade,remarks=_grade(total)
        old=db.query(EducationPublishedResult).filter_by(organization_id=m.organization_id,exam_id=exam.id,student_id=candidate.student_id).with_for_update().first()
        if old: old.total_score=total;old.grade=grade;old.remarks=remarks;old.status="published";old.published_by=u.id;old.published_at=datetime.now(timezone.utc)
        else: db.add(EducationPublishedResult(organization_id=m.organization_id,branch_id=exam.branch_id,exam_id=exam.id,student_id=candidate.student_id,total_score=total,grade=grade,remarks=remarks,published_by=u.id))
    exam.status="published";exam.published_by=u.id;exam.published_at=datetime.now(timezone.utc)
    _audit(db,m,u,"education.exam.results_published","education_exam",exam.id,f"candidates={len(candidates)}");_commit(db)
    return {"exam_id":exam.id,"results_published":len(candidates),"status":"published"}

@router.get("/results")
def list_published_results(exam_id:int|None=Query(default=None,gt=0),student_id:int|None=Query(default=None,gt=0),m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read");q=db.query(EducationPublishedResult).filter_by(organization_id=m.organization_id,status="published")
    if _role(m)=="student":
        own=_student_for_user(db,m,u)
        if not own:return []
        q=q.filter_by(student_id=own.id)
    elif _role(m) not in REGISTRY|{"lecturer"}:raise HTTPException(403,"Results access is restricted")
    elif student_id:q=q.filter_by(student_id=student_id)
    if exam_id:q=q.filter_by(exam_id=exam_id)
    rows=q.order_by(EducationPublishedResult.published_at.desc()).all()
    if _role(m)=="lecturer":
        allowed={x.id for x in db.query(EducationExam).filter_by(organization_id=m.organization_id).all() if _assigned(db,m,u.id,x)}
        rows=[x for x in rows if x.exam_id in allowed]
    return [_out(x) for x in rows if _branch_ok(m,x.branch_id)]


@router.get("/{exam_id}/exam-card.pdf")
def download_exam_card(exam_id: int, m=Depends(active_membership), u: User=Depends(current_user), db: Session=Depends(get_db)):
    if _role(m) != "student":
        raise HTTPException(403, "Only students can download their own examination card")
    require_permission(m, "read")
    student = _student_for_user(db, m, u)
    if not student:
        raise HTTPException(404, "Student record not found")
    exam = _row(db, EducationExam, m, exam_id, "Examination")
    candidate = db.query(EducationExamRegistration).filter_by(
        organization_id=m.organization_id,
        exam_id=exam.id,
        student_id=student.id,
    ).filter(EducationExamRegistration.status.in_(["eligible", "approved_override"])).first()
    if not candidate:
        raise HTTPException(409, "The student is not an eligible examination candidate")
    semester = _row(db, EducationSemester, m, exam.semester_id, "Semester")
    unit = _row(db, EducationUnit, m, exam.unit_id, "Unit")

    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    width, height = A4
    pdf.setTitle(f"Examination Card - {student.student_number}")
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawCentredString(width / 2, height - 60, "OFFICIAL EXAMINATION CARD")
    pdf.setFont("Helvetica", 11)
    lines = [
        f"Student: {student.first_name} {student.middle_name or ''} {student.last_name}".replace("  ", " "),
        f"Student Number: {student.student_number}",
        f"Examination: {exam.code} - {exam.name}",
        f"Unit: {unit.code} - {unit.name}",
        f"Semester: {semester.name}",
        f"Exam Date: {exam.exam_date.strftime('%d %B %Y %H:%M') if exam.exam_date else 'To be announced'}",
        f"Attendance Requirement: {exam.minimum_attendance_percent}%",
        f"Eligibility Status: {candidate.status}",
    ]
    y = height - 110
    for line in lines:
        pdf.drawString(72, y, line)
        y -= 26
    pdf.setStrokeColorRGB(0.2, 0.2, 0.2)
    pdf.rect(72, 120, width - 144, 100)
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(82, 198, "REGISTRAR'S AUTHENTICATION")
    pdf.setFont("Helvetica", 9)
    pdf.drawString(82, 175, "Document generated by OneCore. Verify candidate eligibility in the institutional registry.")
    pdf.drawString(82, 150, f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    pdf.showPage()
    pdf.save()
    content = output.getvalue()
    digest = hashlib.sha256(content).hexdigest()
    return StreamingResponse(
        iter([content]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="exam-card-{student.student_number}-{exam.code}.pdf"',
            "X-Exam-Card-Algorithm": "SHA-256",
            "X-Exam-Card-Digest": digest,
            "Cache-Control": "no-store, private",
        },
    )


@router.get("/{exam_id}/students/{student_id}/exam-card.pdf")
def download_student_exam_card(
    exam_id: int,
    student_id: int,
    m=Depends(active_membership),
    u: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(m, "read")
    if _role(m) not in REGISTRY:
        raise HTTPException(403, "Exam cards are restricted to the student or authorised registry staff")
    exam = _row(db, EducationExam, m, exam_id, "Examination")
    student = _row(db, EducationStudent, m, student_id, "Student")
    candidate = db.query(EducationExamRegistration).filter_by(
        organization_id=m.organization_id,
        exam_id=exam.id,
        student_id=student.id,
    ).filter(EducationExamRegistration.status.in_(["eligible", "approved_override"])).first()
    if not candidate:
        raise HTTPException(409, "The student is not an eligible examination candidate")
    semester = _row(db, EducationSemester, m, exam.semester_id, "Semester")
    unit = _row(db, EducationUnit, m, exam.unit_id, "Unit")

    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    width, height = A4
    pdf.setTitle(f"Examination Card - {student.student_number}")
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawCentredString(width / 2, height - 60, "OFFICIAL EXAMINATION CARD")
    pdf.setFont("Helvetica", 11)
    lines = [
        f"Student: {student.first_name} {student.middle_name or ''} {student.last_name}".replace("  ", " "),
        f"Student Number: {student.student_number}",
        f"Examination: {exam.code} - {exam.name}",
        f"Unit: {unit.code} - {unit.name}",
        f"Semester: {semester.name}",
        f"Exam Date: {exam.exam_date.strftime('%d %B %Y %H:%M') if exam.exam_date else 'To be announced'}",
        f"Eligibility Status: {candidate.status}",
    ]
    y = height - 110
    for line in lines:
        pdf.drawString(72, y, line)
        y -= 26
    pdf.setStrokeColorRGB(0.2, 0.2, 0.2)
    pdf.rect(72, 120, width - 144, 100)
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(82, 198, "REGISTRAR'S AUTHENTICATION")
    pdf.setFont("Helvetica", 9)
    pdf.drawString(82, 175, "Document generated for authorised registry use.")
    pdf.drawString(82, 150, f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | User: {u.id}")
    pdf.showPage()
    pdf.save()
    content = output.getvalue()
    digest = hashlib.sha256(content).hexdigest()
    return StreamingResponse(
        iter([content]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="exam-card-{student.student_number}-{exam.code}.pdf"',
            "X-Exam-Card-Algorithm": "SHA-256",
            "X-Exam-Card-Digest": digest,
            "Cache-Control": "no-store, private",
        },
    )
