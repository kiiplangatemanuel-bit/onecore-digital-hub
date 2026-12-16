"""University Academic Management APIs using OneCore identity, tenant scope and audit."""
from datetime import date
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch
from app.core.models import AuditEvent, Branch, Membership, User
from app.core.education_models import EducationDepartment, EducationProgramme, EducationStudent
from app.core.education_academic_models import (
    EducationAcademicYear, EducationSemester, EducationUnit, EducationCurriculum,
    EducationCurriculumUnit, EducationUnitPrerequisite, EducationLecturerAssignment,
    EducationCourseRegistration, EducationAttendanceSession, EducationAttendanceRecord,
    EducationProgressionRecord,
)
router=APIRouter(prefix="/api/v1/education",tags=["education-academics"])
STAFF={"org_admin","branch_admin","school_admin","registrar","university_admin"}
REGISTRY={"org_admin","branch_admin","school_admin","registrar","university_admin"}

def _role(m): return (m.role or "").lower()
def _branch(db,m,bid):
    if bid is None:
        if m.branch_scope != "*": raise HTTPException(403,"Organisation-wide records require unrestricted branch scope")
        return
    if not can_access_branch(m,bid): raise HTTPException(403,"Branch is outside your access scope")
    if not db.query(Branch).filter_by(id=bid,organization_id=m.organization_id,is_active=True).first():
        raise HTTPException(404,"Branch not found")
def _row(db,model,m,rid,label):
    row=db.query(model).filter_by(id=rid,organization_id=m.organization_id).first()
    if not row or not can_access_branch(m,getattr(row,"branch_id",None)): raise HTTPException(404,f"{label} not found")
    return row
def _audit(db,m,u,action,kind,rid,detail=""):
    db.add(AuditEvent(organization_id=m.organization_id,actor_user_id=u.id,action=action,resource_type=kind,resource_id=str(rid),detail=detail[:1000]))
def _commit(db):
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409,"A duplicate or invalid academic record already exists")
def _out(row):
    return {c.name:(getattr(row,c.name).isoformat() if isinstance(getattr(row,c.name),date) else getattr(row,c.name)) for c in row.__table__.columns if c.name not in {"created_by","assigned_by","registered_by","proposed_by","decided_by","marked_by"}}

class AcademicYearCreate(BaseModel):
    code:str=Field(min_length=2,max_length=32)
    name:str=Field(min_length=2,max_length=120)
    start_date:date
    end_date:date
    branch_id:str|None=Field(default=None,max_length=36)
    status:str=Field(default="planned",pattern="^(planned|active|closed)$")
    @model_validator(mode="after")
    def valid_dates(self):
        if self.end_date <= self.start_date: raise ValueError("Academic year end must follow its start")
        return self
class AcademicYearStatusUpdate(BaseModel):
    status:str=Field(pattern="^(planned|active|closed)$")
class SemesterStatusUpdate(BaseModel):
    status:str=Field(pattern="^(planned|open|closed)$")
class SemesterCreate(BaseModel):
    academic_year_id:int=Field(gt=0)
    code:str=Field(min_length=2,max_length=32)
    name:str=Field(min_length=2,max_length=120)
    start_date:date
    end_date:date
    status:str=Field(default="planned",pattern="^(planned|open|closed)$")
    @model_validator(mode="after")
    def valid_dates(self):
        if self.end_date <= self.start_date: raise ValueError("Semester end must follow its start")
        return self
class UnitCreate(BaseModel):
    department_id:int=Field(gt=0)
    code:str=Field(min_length=2,max_length=40)
    name:str=Field(min_length=2,max_length=220)
    description:str=Field(default="",max_length=5000)
    credit_value:int=Field(gt=0,le=100)
    branch_id:str|None=Field(default=None,max_length=36)
class CurriculumCreate(BaseModel):
    programme_id:int=Field(gt=0)
    code:str=Field(min_length=2,max_length=40)
    name:str=Field(min_length=2,max_length=180)
    level:int=Field(ge=1,le=30)
    branch_id:str|None=Field(default=None,max_length=36)
class CurriculumUnitCreate(BaseModel):
    unit_id:int=Field(gt=0)
    semester_number:int=Field(ge=1,le=20)
    is_compulsory:bool=True
class PrerequisiteCreate(BaseModel):
    prerequisite_unit_id:int=Field(gt=0)
class LecturerAssignmentCreate(BaseModel):
    semester_id:int=Field(gt=0)
    unit_id:int=Field(gt=0)
    lecturer_user_id:int=Field(gt=0)
class RegistrationCreate(BaseModel):
    student_id:int=Field(gt=0)
    semester_id:int=Field(gt=0)
    unit_id:int=Field(gt=0)
class RegistrationStatus(BaseModel):
    status:str=Field(pattern="^(registered|dropped|completed|failed)$")
class AttendanceSessionCreate(BaseModel):
    semester_id:int=Field(gt=0)
    unit_id:int=Field(gt=0)
    session_date:date
    session_code:str=Field(min_length=1,max_length=32)
    topic:str=Field(default="",max_length=240)
class AttendanceMark(BaseModel):
    student_id:int=Field(gt=0)
    status:str=Field(pattern="^(present|absent|late|excused)$")
class AttendanceBatch(BaseModel):
    records:list[AttendanceMark]=Field(min_length=1,max_length=500)
    @model_validator(mode="after")
    def unique_students(self):
        ids=[item.student_id for item in self.records]
        if len(ids)!=len(set(ids)): raise ValueError("Each student may appear only once in an attendance batch")
        return self
class ProgressionCreate(BaseModel):
    student_id:int=Field(gt=0)
    to_level:int=Field(ge=2,le=30)
    reason:str=Field(min_length=3,max_length=1200)
class ProgressionDecision(BaseModel):
    decision:str=Field(pattern="^(approve|reject)$")
    reason:str=Field(min_length=3,max_length=1200)

@router.get("/academic-years")
def list_academic_years(m=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(m,"read")
    return [_out(x) for x in db.query(EducationAcademicYear).filter_by(organization_id=m.organization_id).order_by(EducationAcademicYear.start_date.desc()).all() if can_access_branch(m,x.branch_id)]

@router.post("/academic-years",status_code=201)
def create_academic_year(p:AcademicYearCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if p.end_date<=p.start_date: raise HTTPException(422,"Academic year end must follow its start")
    _branch(db,m,p.branch_id)
    x=EducationAcademicYear(organization_id=m.organization_id,branch_id=p.branch_id,code=p.code.strip().upper(),name=p.name.strip(),start_date=p.start_date,end_date=p.end_date,status=p.status,created_by=u.id)
    db.add(x);db.flush();_audit(db,m,u,"education.academic_year.created","education_academic_year",x.id,x.code);_commit(db);db.refresh(x);return _out(x)

@router.patch("/academic-years/{academic_year_id}/status")
def update_academic_year_status(academic_year_id:int,p:AcademicYearStatusUpdate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in REGISTRY: raise HTTPException(403,"Academic year lifecycle is restricted to registry staff")
    year=_row(db,EducationAcademicYear,m,academic_year_id,"Academic year")
    if p.status=="closed":
        open_semester=db.query(EducationSemester).filter_by(organization_id=m.organization_id,academic_year_id=year.id,status="open").first()
        if open_semester: raise HTTPException(409,"Close all open semesters before closing the academic year")
    year.status=p.status
    _audit(db,m,u,"education.academic_year.status_changed","education_academic_year",year.id,p.status)
    _commit(db);db.refresh(year);return _out(year)

@router.patch("/semesters/{semester_id}/status")
def update_semester_status(semester_id:int,p:SemesterStatusUpdate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in REGISTRY: raise HTTPException(403,"Semester lifecycle is restricted to registry staff")
    semester=_row(db,EducationSemester,m,semester_id,"Semester")
    year=_row(db,EducationAcademicYear,m,semester.academic_year_id,"Academic year")
    if p.status=="open" and year.status!="active": raise HTTPException(409,"An open semester requires an active academic year")
    semester.status=p.status
    _audit(db,m,u,"education.semester.status_changed","education_semester",semester.id,p.status)
    _commit(db);db.refresh(semester);return _out(semester)

@router.get("/semesters")
def list_semesters(academic_year_id:int|None=Query(default=None,gt=0),m=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(m,"read")
    q=db.query(EducationSemester).filter_by(organization_id=m.organization_id)
    if academic_year_id: _row(db,EducationAcademicYear,m,academic_year_id,"Academic year");q=q.filter_by(academic_year_id=academic_year_id)
    return [_out(x) for x in q.order_by(EducationSemester.start_date).all() if can_access_branch(m,x.branch_id)]

@router.post("/semesters",status_code=201)
def create_semester(p:SemesterCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    year=_row(db,EducationAcademicYear,m,p.academic_year_id)
    if p.end_date<=p.start_date or p.start_date<year.start_date or p.end_date>year.end_date: raise HTTPException(422,"Semester dates must fall within the selected academic year")
    x=EducationSemester(organization_id=m.organization_id,branch_id=year.branch_id,academic_year_id=year.id,code=p.code.strip().upper(),name=p.name.strip(),start_date=p.start_date,end_date=p.end_date,status=p.status,created_by=u.id)
    db.add(x);db.flush();_audit(db,m,u,"education.semester.created","education_semester",x.id,x.code);_commit(db);db.refresh(x);return _out(x)

@router.get("/units")
def list_units(department_id:int|None=Query(default=None,gt=0),m=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(m,"read")
    q=db.query(EducationUnit).filter_by(organization_id=m.organization_id,is_active=True)
    if department_id: q=q.filter_by(department_id=department_id)
    return [_out(x) for x in q.order_by(EducationUnit.code).all() if can_access_branch(m,x.branch_id)]

@router.post("/units",status_code=201)
def create_unit(p:UnitCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    dept=db.query(EducationDepartment).filter_by(id=p.department_id,organization_id=m.organization_id,is_active=True).first()
    if not dept or not can_access_branch(m,dept.branch_id): raise HTTPException(404,"Department not found")
    bid=p.branch_id or dept.branch_id;_branch(db,m,bid)
    if dept.branch_id and bid!=dept.branch_id: raise HTTPException(422,"Unit branch must match its department")
    x=EducationUnit(organization_id=m.organization_id,branch_id=bid,department_id=dept.id,code=p.code.strip().upper(),name=p.name.strip(),description=p.description.strip(),credit_value=p.credit_value,created_by=u.id)
    db.add(x);db.flush();_audit(db,m,u,"education.unit.created","education_unit",x.id,x.code);_commit(db);db.refresh(x);return _out(x)

@router.get("/curricula")
def list_curricula(programme_id:int|None=Query(default=None,gt=0),m=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(m,"read")
    q=db.query(EducationCurriculum).filter_by(organization_id=m.organization_id,is_active=True)
    if programme_id:q=q.filter_by(programme_id=programme_id)
    return [_out(x) for x in q.order_by(EducationCurriculum.level,EducationCurriculum.code).all() if can_access_branch(m,x.branch_id)]

@router.post("/curricula",status_code=201)
def create_curriculum(p:CurriculumCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    programme=db.query(EducationProgramme).filter_by(id=p.programme_id,organization_id=m.organization_id,is_active=True).first()
    if not programme or not can_access_branch(m,programme.branch_id):raise HTTPException(404,"Programme not found")
    bid=p.branch_id or programme.branch_id;_branch(db,m,bid)
    if programme.branch_id and bid!=programme.branch_id: raise HTTPException(422,"Curriculum branch must match its programme")
    x=EducationCurriculum(organization_id=m.organization_id,branch_id=bid,programme_id=programme.id,code=p.code.strip().upper(),name=p.name.strip(),level=p.level,created_by=u.id)
    db.add(x);db.flush();_audit(db,m,u,"education.curriculum.created","education_curriculum",x.id,x.code);_commit(db);db.refresh(x);return _out(x)

@router.post("/curricula/{curriculum_id}/units",status_code=201)
def add_curriculum_unit(curriculum_id:int,p:CurriculumUnitCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage");curr=_row(db,EducationCurriculum,m,curriculum_id,"Curriculum")
    unit=_row(db,EducationUnit,m,p.unit_id,"Unit")
    if curr.branch_id and unit.branch_id and curr.branch_id!=unit.branch_id:raise HTTPException(422,"Curriculum and unit branches do not match")
    x=EducationCurriculumUnit(organization_id=m.organization_id,branch_id=curr.branch_id or unit.branch_id,curriculum_id=curr.id,unit_id=unit.id,semester_number=p.semester_number,is_compulsory=p.is_compulsory,created_by=u.id)
    db.add(x);db.flush();_audit(db,m,u,"education.curriculum.unit_added","education_curriculum",curr.id,f"unit_id={unit.id}");_commit(db);db.refresh(x);return _out(x)

@router.post("/units/{unit_id}/prerequisites",status_code=201)
def add_prerequisite(unit_id:int,p:PrerequisiteCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage");unit=_row(db,EducationUnit,m,unit_id,"Unit");pre=_row(db,EducationUnit,m,p.prerequisite_unit_id,"Prerequisite unit")
    if unit.branch_id and pre.branch_id and unit.branch_id!=pre.branch_id: raise HTTPException(422,"Prerequisite and unit branches do not match")
    graph={}
    for edge in db.query(EducationUnitPrerequisite).filter_by(organization_id=m.organization_id).all():
        graph.setdefault(edge.unit_id,[]).append(edge.prerequisite_unit_id)
    pending=[pre.id];seen=set()
    while pending:
        current=pending.pop()
        if current==unit.id: raise HTTPException(422,"This prerequisite would create a circular unit dependency")
        if current not in seen:
            seen.add(current);pending.extend(graph.get(current,[]))
    x=EducationUnitPrerequisite(organization_id=m.organization_id,unit_id=unit.id,prerequisite_unit_id=pre.id)
    db.add(x);db.flush();_audit(db,m,u,"education.unit.prerequisite_added","education_unit",unit.id,f"prerequisite_unit_id={pre.id}");_commit(db);db.refresh(x);return _out(x)

@router.get("/lecturer-assignments")
def list_lecturer_assignments(semester_id:int|None=Query(default=None,gt=0),m=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(m,"read")
    q=db.query(EducationLecturerAssignment).filter_by(organization_id=m.organization_id)
    if _role(m)=="lecturer":q=q.filter_by(lecturer_user_id=m.user_id)
    elif _role(m) not in REGISTRY: raise HTTPException(403,"Lecturer assignments are restricted to lecturers and registry staff")
    if semester_id:q=q.filter_by(semester_id=semester_id)
    return [_out(x) for x in q.all() if can_access_branch(m,x.branch_id)]

@router.post("/lecturer-assignments",status_code=201)
def assign_lecturer(p:LecturerAssignmentCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in REGISTRY:raise HTTPException(403,"Only registry administrators can assign lecturers")
    sem=_row(db,EducationSemester,m,p.semester_id,"Semester");unit=_row(db,EducationUnit,m,p.unit_id,"Unit")
    lecturer=db.query(User).filter_by(id=p.lecturer_user_id,is_active=True).first()
    member=db.query(Membership).filter_by(user_id=p.lecturer_user_id,organization_id=m.organization_id,is_active=True,role="lecturer").first()
    if not lecturer or not member or not can_access_branch(member,unit.branch_id):raise HTTPException(422,"Lecturer must have an active lecturer membership with matching branch access")
    if sem.branch_id and unit.branch_id and sem.branch_id!=unit.branch_id: raise HTTPException(422,"Semester and unit branches do not match")
    x=EducationLecturerAssignment(organization_id=m.organization_id,branch_id=sem.branch_id or unit.branch_id,semester_id=sem.id,unit_id=unit.id,lecturer_user_id=lecturer.id,assigned_by=u.id)
    db.add(x);db.flush();_audit(db,m,u,"education.lecturer.assigned","education_lecturer_assignment",x.id,f"lecturer_user_id={lecturer.id};unit_id={unit.id}");_commit(db);db.refresh(x);return _out(x)

@router.get("/course-registrations")
def list_course_registrations(student_id:int|None=Query(default=None,gt=0),semester_id:int|None=Query(default=None,gt=0),m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read");q=db.query(EducationCourseRegistration).filter_by(organization_id=m.organization_id)
    if _role(m)=="student":
        student=db.query(EducationStudent).filter_by(organization_id=m.organization_id,user_id=u.id).first()
        if not student: return []
        q=q.filter_by(student_id=student.id)
    elif _role(m)=="lecturer":
        assigned=db.query(EducationLecturerAssignment).filter_by(organization_id=m.organization_id,lecturer_user_id=u.id).all()
        pairs={(x.unit_id,x.semester_id) for x in assigned}
        rows=q.all()
        rows=[x for x in rows if (x.unit_id,x.semester_id) in pairs and can_access_branch(m,x.branch_id)]
        if student_id: rows=[x for x in rows if x.student_id==student_id]
        if semester_id: rows=[x for x in rows if x.semester_id==semester_id]
        return [_out(x) for x in rows]
    elif _role(m) not in REGISTRY:raise HTTPException(403,"Course registrations are restricted to students and authorised staff")
    elif student_id:q=q.filter_by(student_id=student_id)
    if semester_id:q=q.filter_by(semester_id=semester_id)
    return [_out(x) for x in q.all() if can_access_branch(m,x.branch_id)]

@router.post("/course-registrations",status_code=201)
def register_course(p:RegistrationCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    role=_role(m)
    if role=="student":
        student=db.query(EducationStudent).filter_by(organization_id=m.organization_id,user_id=u.id,id=p.student_id,status="active").first()
    elif role in REGISTRY:
        require_permission(m,"manage");student=_row(db,EducationStudent,m,p.student_id,"Student")
    else:raise HTTPException(403,"Only the student or authorised registry staff can register a course")
    if not student or not can_access_branch(m,student.branch_id):raise HTTPException(404,"Student not found")
    sem=_row(db,EducationSemester,m,p.semester_id,"Semester");unit=_row(db,EducationUnit,m,p.unit_id,"Unit")
    if sem.branch_id and unit.branch_id and sem.branch_id!=unit.branch_id: raise HTTPException(422,"Semester and unit branches do not match")
    if sem.branch_id and student.branch_id and sem.branch_id!=student.branch_id: raise HTTPException(422,"Student and semester branches do not match")
    if unit.branch_id and student.branch_id and unit.branch_id!=student.branch_id: raise HTTPException(422,"Student and unit branches do not match")
    year=_row(db,EducationAcademicYear,m,sem.academic_year_id,"Academic year")
    if year.status!="active":raise HTTPException(409,"Course registration requires an active academic year")
    if sem.status!="open":raise HTTPException(409,"Course registration is only available during an open semester")
    curriculum=db.query(EducationCurriculum).filter_by(organization_id=m.organization_id,programme_id=student.programme_id,level=student.current_level,is_active=True).first()
    if not curriculum or not db.query(EducationCurriculumUnit).filter_by(organization_id=m.organization_id,curriculum_id=curriculum.id,unit_id=unit.id).first():
        raise HTTPException(422,"Unit is not part of the student's active programme curriculum and level")
    prerequisites=db.query(EducationUnitPrerequisite).filter_by(organization_id=m.organization_id,unit_id=unit.id).all()
    for pre in prerequisites:
        passed=db.query(EducationCourseRegistration).filter_by(organization_id=m.organization_id,student_id=student.id,unit_id=pre.prerequisite_unit_id,status="completed").first()
        if not passed:raise HTTPException(409,"Required prerequisite unit has not been completed")
    x=EducationCourseRegistration(organization_id=m.organization_id,branch_id=student.branch_id,student_id=student.id,semester_id=sem.id,unit_id=unit.id,status="registered",registered_by=u.id)
    db.add(x);db.flush();_audit(db,m,u,"education.course.registered","education_course_registration",x.id,f"student_id={student.id};unit_id={unit.id}");_commit(db);db.refresh(x);return _out(x)

@router.patch("/course-registrations/{registration_id}")
def update_course_registration(registration_id:int,p:RegistrationStatus,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    role=_role(m)
    x=_row(db,EducationCourseRegistration,m,registration_id,"Course registration")
    if role=="student":
        own=db.query(EducationStudent).filter_by(organization_id=m.organization_id,user_id=u.id).first()
        if not own or x.student_id!=own.id: raise HTTPException(404,"Course registration not found")
        if p.status!="dropped" or x.status!="registered": raise HTTPException(403,"Students may only drop an active course registration")
        semester=_row(db,EducationSemester,m,x.semester_id,"Semester")
        if semester.status!="open": raise HTTPException(409,"Courses can only be dropped while the semester is open")
    else:
        require_permission(m,"manage")
        if role not in REGISTRY:raise HTTPException(403,"Only registry staff can change course registration outcomes")
    x.status=p.status;_audit(db,m,u,"education.course_registration.updated","education_course_registration",x.id,p.status);_commit(db);db.refresh(x);return _out(x)

@router.get("/attendance-sessions")
def list_attendance_sessions(semester_id:int|None=Query(default=None,gt=0),unit_id:int|None=Query(default=None,gt=0),m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read");q=db.query(EducationAttendanceSession).filter_by(organization_id=m.organization_id)
    if _role(m)=="lecturer":
        assigned=db.query(EducationLecturerAssignment).filter_by(organization_id=m.organization_id,lecturer_user_id=u.id).all()
        pairs={(x.unit_id,x.semester_id) for x in assigned}
        rows=q.all()
        rows=[x for x in rows if (x.unit_id,x.semester_id) in pairs and can_access_branch(m,x.branch_id)]
        if semester_id: rows=[x for x in rows if x.semester_id==semester_id]
        if unit_id: rows=[x for x in rows if x.unit_id==unit_id]
        return [_out(x) for x in rows]
    elif _role(m)=="student":
        own=db.query(EducationStudent).filter_by(organization_id=m.organization_id,user_id=u.id).first()
        registrations=db.query(EducationCourseRegistration).filter_by(organization_id=m.organization_id,student_id=own.id).filter(EducationCourseRegistration.status != "dropped").all() if own else []
        pairs={(x.unit_id,x.semester_id) for x in registrations}
        rows=q.all()
        rows=[x for x in rows if (x.unit_id,x.semester_id) in pairs and can_access_branch(m,x.branch_id)]
        if semester_id: rows=[x for x in rows if x.semester_id==semester_id]
        if unit_id: rows=[x for x in rows if x.unit_id==unit_id]
        return [_out(x) for x in rows]
    elif _role(m) not in REGISTRY: raise HTTPException(403,"Attendance sessions are restricted to enrolled students, lecturers and registry staff")
    if semester_id:q=q.filter_by(semester_id=semester_id)
    if unit_id:q=q.filter_by(unit_id=unit_id)
    return [_out(x) for x in q.order_by(EducationAttendanceSession.session_date.desc()).all() if can_access_branch(m,x.branch_id)]

@router.post("/attendance-sessions",status_code=201)
def create_attendance_session(p:AttendanceSessionCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create");sem=_row(db,EducationSemester,m,p.semester_id,"Semester");unit=_row(db,EducationUnit,m,p.unit_id,"Unit")
    if _role(m)=="lecturer" and not db.query(EducationLecturerAssignment).filter_by(organization_id=m.organization_id,semester_id=sem.id,unit_id=unit.id,lecturer_user_id=u.id).first():raise HTTPException(403,"You are not assigned to this unit and semester")
    if _role(m) not in STAFF|{"lecturer"}:raise HTTPException(403,"Attendance session creation is restricted to lecturers and registry staff")
    if p.session_date < sem.start_date or p.session_date > sem.end_date: raise HTTPException(422,"Attendance date must fall within the semester")
    x=EducationAttendanceSession(organization_id=m.organization_id,branch_id=sem.branch_id or unit.branch_id,semester_id=sem.id,unit_id=unit.id,session_date=p.session_date,session_code=p.session_code.strip().upper(),topic=p.topic.strip(),created_by=u.id)
    db.add(x);db.flush();_audit(db,m,u,"education.attendance.session_created","education_attendance_session",x.id,x.session_code);_commit(db);db.refresh(x);return _out(x)

@router.get("/attendance-sessions/{session_id}/records")
def list_attendance_records(session_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    session=_row(db,EducationAttendanceSession,m,session_id,"Attendance session")
    role=_role(m)
    q=db.query(EducationAttendanceRecord).filter_by(organization_id=m.organization_id,session_id=session.id)
    if role=="student":
        own=db.query(EducationStudent).filter_by(organization_id=m.organization_id,user_id=u.id).first()
        if not own: return []
        registered=db.query(EducationCourseRegistration).filter_by(organization_id=m.organization_id,student_id=own.id,semester_id=session.semester_id,unit_id=session.unit_id).filter(EducationCourseRegistration.status != "dropped").first()
        if not registered: raise HTTPException(404,"Attendance session not found")
        q=q.filter_by(student_id=own.id)
    elif role=="lecturer":
        assigned=db.query(EducationLecturerAssignment).filter_by(organization_id=m.organization_id,semester_id=session.semester_id,unit_id=session.unit_id,lecturer_user_id=u.id).first()
        if not assigned: raise HTTPException(404,"Attendance session not found")
    elif role not in REGISTRY: raise HTTPException(403,"Attendance records are restricted to enrolled students, assigned lecturers and registry staff")
    return [_out(x) for x in q.order_by(EducationAttendanceRecord.student_id).all() if can_access_branch(m,x.branch_id)]

@router.post("/attendance-sessions/{session_id}/records")
def mark_attendance(session_id:int,p:AttendanceBatch,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create");session=_row(db,EducationAttendanceSession,m,session_id,"Attendance session")
    if _role(m)=="lecturer" and not db.query(EducationLecturerAssignment).filter_by(organization_id=m.organization_id,semester_id=session.semester_id,unit_id=session.unit_id,lecturer_user_id=u.id).first():raise HTTPException(403,"You are not assigned to this unit and semester")
    if _role(m) not in STAFF|{"lecturer"}:raise HTTPException(403,"Attendance marking is restricted to lecturers and registry staff")
    for item in p.records:
        student=_row(db,EducationStudent,m,item.student_id,"Student")
        if student.status!="active": raise HTTPException(409,"Only active students can be marked for attendance")
        if session.branch_id and student.branch_id and session.branch_id!=student.branch_id: raise HTTPException(422,"Attendance session and student branches do not match")
        registered=db.query(EducationCourseRegistration).filter_by(organization_id=m.organization_id,student_id=student.id,semester_id=session.semester_id,unit_id=session.unit_id,status="registered").first()
        if not registered:raise HTTPException(422,f"Student {student.student_number} is not registered for this unit")
        record=db.query(EducationAttendanceRecord).filter_by(organization_id=m.organization_id,session_id=session.id,student_id=student.id).with_for_update().first()
        if record:record.status=item.status;record.marked_by=u.id
        else:db.add(EducationAttendanceRecord(organization_id=m.organization_id,branch_id=session.branch_id,session_id=session.id,student_id=student.id,status=item.status,marked_by=u.id))
    _audit(db,m,u,"education.attendance.marked","education_attendance_session",session.id,f"records={len(p.records)}");_commit(db)
    return {"session_id":session.id,"records_saved":len(p.records)}

@router.get("/progression")
def list_progression(student_id:int|None=Query(default=None,gt=0),m=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(m,"read")
    if _role(m) not in REGISTRY|{"student"}:raise HTTPException(403,"Progression records are restricted")
    q=db.query(EducationProgressionRecord).filter_by(organization_id=m.organization_id)
    if _role(m)=="student":
        own=db.query(EducationStudent).filter_by(organization_id=m.organization_id,user_id=m.user_id).first()
        if not own:return []
        q=q.filter_by(student_id=own.id)
    elif student_id:q=q.filter_by(student_id=student_id)
    return [_out(x) for x in q.all() if can_access_branch(m,x.branch_id)]

@router.post("/progression",status_code=201)
def propose_progression(p:ProgressionCreate,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in REGISTRY:raise HTTPException(403,"Only registry staff can propose progression")
    student=_row(db,EducationStudent,m,p.student_id,"Student")
    if student.status!="active" or p.to_level!=student.current_level+1:raise HTTPException(422,"Progression must advance an active student to the next sequential level")
    curriculum=db.query(EducationCurriculum).filter_by(organization_id=m.organization_id,programme_id=student.programme_id,level=student.current_level,is_active=True).first()
    if not curriculum: raise HTTPException(409,"An active curriculum is required before progression can be proposed")
    required=db.query(EducationCurriculumUnit).filter_by(organization_id=m.organization_id,curriculum_id=curriculum.id,is_compulsory=True).all()
    for item in required:
        completed=db.query(EducationCourseRegistration).filter_by(organization_id=m.organization_id,student_id=student.id,unit_id=item.unit_id,status="completed").first()
        if not completed: raise HTTPException(409,"Student has outstanding compulsory units and cannot progress")
    x=EducationProgressionRecord(organization_id=m.organization_id,branch_id=student.branch_id,student_id=student.id,from_level=student.current_level,to_level=p.to_level,status="proposed",reason=p.reason.strip(),proposed_by=u.id)
    db.add(x);db.flush();_audit(db,m,u,"education.progression.proposed","education_progression_record",x.id,p.reason);_commit(db);db.refresh(x);return _out(x)

@router.post("/progression/{record_id}/decision")
def decide_progression(record_id:int,p:ProgressionDecision,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if _role(m) not in {"org_admin","university_admin"}:raise HTTPException(403,"Progression decisions require university-level approval")
    x=_row(db,EducationProgressionRecord,m,record_id,"Progression record")
    if x.status!="proposed":raise HTTPException(409,"Only proposed progression records can be decided")
    if x.proposed_by==u.id:raise HTTPException(403,"The progression proposer cannot approve their own decision")
    student=_row(db,EducationStudent,m,x.student_id,"Student")
    if p.decision=="approve":
        if student.current_level!=x.from_level:raise HTTPException(409,"Student level changed after this progression was proposed")
        next_curricula=db.query(EducationCurriculum).filter_by(
            organization_id=m.organization_id,
            programme_id=student.programme_id,
            level=x.to_level,
            is_active=True,
        ).all()
        next_curricula=[item for item in next_curricula if item.branch_id is None or item.branch_id==student.branch_id]
        if len(next_curricula)!=1:
            raise HTTPException(409,"Exactly one active curriculum must be configured for the student's next level before progression")
        student.current_level=x.to_level
        student.curriculum_id=next_curricula[0].id
    x.status="approved" if p.decision=="approve" else "rejected";x.reason=(x.reason+"\nDecision: "+p.reason.strip())[:1200];x.decided_by=u.id
    _audit(db,m,u,f"education.progression.{p.decision}","education_progression_record",x.id,p.reason);_commit(db);db.refresh(x);return _out(x)
