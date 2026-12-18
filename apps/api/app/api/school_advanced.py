"""Advanced School workflows built on tenant-scoped OneCore records.

The generic Record store is used deliberately so these workflows can be deployed
without altering the existing academic foundation or its migration chain.
Sensitive portal reads are always resolved through explicit guardian/teacher links.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from io import BytesIO
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import Record, AuditEvent, User, SchoolClass, SchoolLearner, SchoolAssessment, SchoolMark, SchoolAttendance, SchoolEnrollmentHistory, AccountingJournal, AccountingJournalLine, AccountingBankStatement, AccountingBankStatementLine, Membership, OrganizationInvitation, Organization
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch
from app.api.routes import _accounting_get_accounts, _accounting_make_journal
from app.core.platform_commerce_models import ManagedFile
from app.core.education_models import EducationDepartment
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

router = APIRouter(prefix="/api/v1", tags=["school-advanced"])
MODULE = "school_advanced"


def _guardian_has_learner_permission(db,m,learner_id:int,permission:str="any")->bool:
    if str(getattr(m,"role","")).lower()!="guardian":
        return True
    if permission not in {"academic", "fees"}:
        return False
    links=db.query(Record).filter_by(
        organization_id=m.organization_id,module_key=MODULE,record_type="guardian_link").all()
    return any((x.data or {}).get("active")
        and int((x.data or {}).get("guardian_user_id",0))==int(m.user_id)
        and int((x.data or {}).get("learner_id",0))==int(learner_id)
        and permission in set((x.data or {}).get("permissions",[]))
        for x in links)


def _guardian_permission_for_record(kind:str)->str|None:
    if kind in {"fee_charge","fee_payment","fee_assistance","fee_adjustment","fee_refund"}:
        return "fees"
    if kind in {"report_card","assessment","mark","competency","ranking","transcript"}:
        return "academic"
    return None


def _rows(db: Session, m, kind: str):
    rows=db.query(Record).filter_by(
        organization_id=m.organization_id, module_key=MODULE, record_type=kind
    ).order_by(Record.id.asc()).all()
    if str(getattr(m,"role","")).lower()!="guardian":
        return rows
    if kind=="guardian_link":
        return [x for x in rows if int((x.data or {}).get("guardian_user_id",0))==int(m.user_id)
            and (x.data or {}).get("active")]
    permission=_guardian_permission_for_record(kind)
    if not permission:
        return []
    return [x for x in rows if _guardian_has_learner_permission(
        db,m,int((x.data or {}).get("learner_id",0)),permission)]


def _visible_rows(db: Session, m, kind: str):
    return [x for x in _rows(db,m,kind) if can_access_branch(m,x.branch_id)]


def _get(db: Session, m, kind: str, record_id: int, branch_field: str = "branch_id", *, for_update: bool = False):
    query = db.query(Record).filter_by(
        id=record_id, organization_id=m.organization_id,
        module_key=MODULE, record_type=kind
    )
    if for_update:
        query = query.with_for_update()
    row = query.first()
    if row and str(getattr(m,"role","")).lower()=="guardian":
        permission=_guardian_permission_for_record(kind)
        learner_id=(row.data or {}).get("learner_id")
        if not permission or not learner_id or not _guardian_has_learner_permission(db,m,int(learner_id),permission):
            row=None
    branch_id = ((row.data or {}).get(branch_field) or row.branch_id) if row else None
    if row and branch_id is None and (row.data or {}).get("learner_id"):
        learner = db.query(SchoolLearner).filter_by(
            id=int(row.data["learner_id"]), organization_id=m.organization_id
        ).first()
        branch_id = learner.branch_id if learner else None
    if row and branch_id is None and (row.data or {}).get("class_id"):
        cls = db.query(SchoolClass).filter_by(
            id=int(row.data["class_id"]), organization_id=m.organization_id
        ).first()
        branch_id = cls.branch_id if cls else None
    global_record = row and branch_id is None and not (row.data or {}).get("learner_id") and not (row.data or {}).get("class_id")
    if not row or (not global_record and not can_access_branch(m, branch_id)):
        raise HTTPException(404, f"{kind.replace('_', ' ').title()} not found")
    return row


def _create(db, m, user, kind, data):
    payload = dict(data)
    branch_id = payload.get("branch_id")
    if branch_id is None and payload.get("learner_id"):
        learner = db.query(SchoolLearner).filter_by(
            id=int(payload["learner_id"]), organization_id=m.organization_id
        ).first()
        if learner:
            branch_id = learner.branch_id
    if branch_id is None and payload.get("class_id"):
        cls = db.query(SchoolClass).filter_by(
            id=int(payload["class_id"]), organization_id=m.organization_id
        ).first()
        if cls:
            branch_id = cls.branch_id
    if branch_id is not None and not can_access_branch(m, branch_id):
        raise HTTPException(403, "Branch is outside your access scope")
    if branch_id is not None:
        payload["branch_id"] = str(branch_id)
    row = Record(organization_id=m.organization_id, module_key=MODULE,
                 record_type=kind, data=payload, branch_id=str(branch_id) if branch_id else None,
                 created_by=user.id)
    db.add(row)
    db.flush()
    return row


def _audit(db, m, user, action, kind, row_id, detail=""):
    db.add(AuditEvent(organization_id=m.organization_id, actor_user_id=user.id,
                      action=action, resource_type=kind, resource_id=str(row_id),
                      detail=str(detail)[:1000]))


def _commit(db):
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise


def _data(row):
    return {"id": row.id, **(row.data or {}), "created_at": row.created_at.isoformat()}


class RankingConfigIn(BaseModel):
    academic_year: int = Field(ge=2000, le=2200)
    class_id: int | None = Field(default=None, gt=0)
    subject_id: int | None = Field(default=None, gt=0)
    grouping: str = Field(default="class", pattern=r"^(class|stream|grade|subject|whole_school)$")
    ranking_method: str = Field(default="competition", pattern=r"^(competition|dense|ordinal)$")
    tie_breakers: list[str] = Field(default_factory=list, max_length=8)
    include_inactive: bool = False


class ExamTimetableIn(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    academic_year: int = Field(ge=2000, le=2200)
    term: str = Field(min_length=1, max_length=40)
    class_id: int = Field(gt=0)
    branch_id: str | None = Field(default=None, max_length=36)
    sessions: list[dict[str, Any]] = Field(min_length=1, max_length=300)


class ExamSessionIn(BaseModel):
    timetable_id: int = Field(gt=0)
    subject_id: int = Field(gt=0)
    exam_date: date
    starts_at: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    ends_at: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    venue: str = Field(min_length=1, max_length=120)
    invigilators: list[int] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def valid_time(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("Exam session must end after it starts")
        return self


class ModerationIn(BaseModel):
    assessment_id: int = Field(gt=0)
    decision: str = Field(pattern=r"^(approve|return_for_revision)$")
    reason: str = Field(default="", max_length=1000)
    mark_ids: list[int] = Field(default_factory=list, max_length=2000)


class ReportCardDecisionIn(BaseModel):
    decision: str = Field(pattern=r"^(approve|reject|publish)$")
    reason: str = Field(default="", max_length=1000)


class CurriculumNodeIn(BaseModel):
    academic_year: int = Field(ge=2000, le=2200)
    grade: str = Field(min_length=1, max_length=40)
    learning_area: str = Field(min_length=2, max_length=120)
    strand: str = Field(min_length=2, max_length=160)
    sub_strand: str = Field(default="", max_length=160)
    outcome_code: str = Field(min_length=2, max_length=60)
    outcome: str = Field(min_length=5, max_length=2000)
    indicators: list[str] = Field(default_factory=list, max_length=40)


class CompetencyIn(BaseModel):
    learner_id: int = Field(gt=0)
    curriculum_node_id: int = Field(gt=0)
    level: str = Field(pattern=r"^(emerging|approaching|meeting|exceeding)$")
    evidence: str = Field(default="", max_length=2000)
    observed_on: date


class BulkPromotionIn(BaseModel):
    source_class_id: int = Field(gt=0)
    target_class_id: int = Field(gt=0)
    effective_date: date
    learner_ids: list[int] = Field(min_length=1, max_length=2000)
    reason: str = Field(min_length=5, max_length=500)
    change_type: str = Field(default="promotion", pattern=r"^(promotion|transfer)$")
    skip_ineligible: bool = False

    @model_validator(mode="after")
    def unique_learners(self):
        if len(self.learner_ids) != len(set(self.learner_ids)):
            raise ValueError("Learner IDs must be unique")
        return self


class FeeChargeIn(BaseModel):
    learner_id: int = Field(gt=0)
    academic_year: int = Field(ge=2000, le=2200)
    term: str = Field(min_length=1, max_length=40)
    description: str = Field(min_length=2, max_length=180)
    amount: Decimal = Field(gt=0, le=Decimal("999999999999"), decimal_places=2)
    due_date: date
    reference: str = Field(min_length=2, max_length=80)


class FeePaymentIn(BaseModel):
    learner_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0, le=Decimal("999999999999"), decimal_places=2)
    payment_date: date
    method: str = Field(pattern=r"^(cash|bank|mpesa|card|other)$")
    reference: str = Field(min_length=3, max_length=100)
    idempotency_key: str = Field(min_length=8, max_length=100)


def _fee_payment_fingerprint(data: dict) -> str:
    """Bind a receipt idempotency key to the complete financial instruction."""
    canonical = {
        "learner_id": int(data["learner_id"]),
        "amount": format(Decimal(str(data["amount"])).quantize(Decimal("0.01")), ".2f"),
        "payment_date": str(data["payment_date"]),
        "method": str(data["method"]),
        "reference": str(data["reference"]).strip(),
    }
    return hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

def _fee_payment_lock_key(organization_id: int, value: str, purpose: str = "idempotency") -> int:
    material = f"school-fee-payment:{purpose}:{organization_id}:{value}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big", signed=True)


def _lock_fee_payment_key(db: Session, organization_id: int, value: str, purpose: str) -> None:
    # PostgreSQL transaction-scoped lock closes cross-request duplicate-key races.
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"),
                   {"lock_key": _fee_payment_lock_key(organization_id, value, purpose)})


class FeeAllocationIn(BaseModel):
    allocations: list[dict[str, Any]] = Field(min_length=1, max_length=200)


class GuardianLinkIn(BaseModel):
    guardian_user_id: int = Field(gt=0)
    learner_id: int = Field(gt=0)
    relationship: str = Field(min_length=2, max_length=40)
    permissions: list[str] = Field(default_factory=lambda: ["academic", "fees"],
                                    max_length=10)


class GuardianFeePaymentIn(BaseModel):
    amount: Decimal = Field(gt=0, le=Decimal("999999999999"), decimal_places=2)
    phone_number: str = Field(min_length=9, max_length=20)
    idempotency_key: str = Field(min_length=8, max_length=100)


class SchoolStudentInvitationIn(BaseModel):
    email: EmailStr


class StaffProfileIn(BaseModel):
    user_id: int = Field(gt=0)
    staff_type: str = Field(pattern=r"^(teacher|lecturer|department_head|hod|dean|faculty_dean|registrar|administrator|bursar|support|other)$")
    employee_number: str = Field(min_length=2, max_length=40)
    branch_id: str | None = Field(default=None, max_length=36)
    department_id: int | None = Field(default=None, gt=0)
    staff_role: str = Field(default="", max_length=120)
    class_ids: list[int] = Field(default_factory=list, max_length=100)
    subject_ids: list[int] = Field(default_factory=list, max_length=100)


def _learner(db, m, learner_id, *, for_update: bool = False, guardian_permission: str = "any"):
    role = str(getattr(m, "role", "")).lower()
    if role == "guardian" and not _guardian_has_learner_permission(
        db, m, int(learner_id), guardian_permission
    ):
        raise HTTPException(404,"Learner not found")
    query = db.query(SchoolLearner).filter_by(
        id=learner_id, organization_id=m.organization_id
    )
    if for_update:
        query = query.with_for_update()
    learner = query.first()
    if not learner:
        raise HTTPException(404, "Learner not found")
    if role == "school_student" and (
        learner.user_id != m.user_id or guardian_permission != "academic"
    ):
        raise HTTPException(404, "Learner not found")
    if learner.branch_id and not can_access_branch(m, learner.branch_id):
        raise HTTPException(404, "Learner not found")
    return learner


def _class(db, m, class_id):
    row = db.query(SchoolClass).filter_by(id=class_id, organization_id=m.organization_id).first()
    if not row or not can_access_branch(m, row.branch_id):
        raise HTTPException(404, "Class not found")
    return row


def _assert_teacher_learner_scope(db, m, user, learner):
    profiles=[x for x in _rows(db,m,"staff_profile")
        if x.data.get("user_id")==user.id and x.data.get("staff_type")=="teacher"
        and can_access_branch(m,x.branch_id)]
    if str(getattr(m,"role","")).lower()=="teacher" and not profiles:
        raise HTTPException(403,"Teacher account has no active school staff profile")
    if profiles:
        allowed={int(cid) for profile in profiles for cid in profile.data.get("class_ids",[])}
        if learner.class_id is None or learner.class_id not in allowed:
            raise HTTPException(403,"Teacher is not assigned to the learner's current class")


@router.get("/school/advanced/ranking-config")
def list_ranking_configs(m=Depends(active_membership), db: Session=Depends(get_db)):
    require_permission(m, "read")
    return [_data(x) for x in _rows(db, m, "ranking_config") if can_access_branch(m, x.branch_id)]


@router.put("/school/advanced/ranking-config")
def save_ranking_config(payload: RankingConfigIn, m=Depends(active_membership),
                        u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m, "manage")
    if payload.class_id:
        _class(db, m, payload.class_id)
    rows = _rows(db, m, "ranking_config")
    data = payload.model_dump(mode="json")
    existing = next((x for x in rows if x.data.get("academic_year")==payload.academic_year
                     and x.data.get("class_id")==payload.class_id
                     and x.data.get("subject_id")==payload.subject_id), None)
    if existing:
        existing.data = data
        row = existing
    else:
        row = _create(db, m, u, "ranking_config", data)
    _audit(db,m,u,"school.ranking.configured","ranking_config",row.id)
    _commit(db)
    return _data(row)



@router.get("/school/rankings")
def school_rankings(academic_year:int,class_id:int|None=None,subject_id:int|None=None,
                    m=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(m,"read")
    configs=_rows(db,m,"ranking_config")
    config=next((x.data for x in configs if x.data.get("academic_year")==academic_year
                 and x.data.get("class_id")==class_id and x.data.get("subject_id")==subject_id),{})
    q=db.query(SchoolAssessment).filter_by(organization_id=m.organization_id,academic_year=academic_year,status="published")
    if class_id is not None: q=q.filter(SchoolAssessment.class_id==class_id)
    if subject_id is not None: q=q.filter(SchoolAssessment.subject_id==subject_id)
    visible_class_ids={x.id for x in db.query(SchoolClass).filter_by(
        organization_id=m.organization_id).all() if can_access_branch(m,x.branch_id)}
    q=q.filter(SchoolAssessment.class_id.in_(visible_class_ids or {-1}))
    assessments=q.all()
    assessment_ids=[x.id for x in assessments]
    by_id={x.id:x for x in assessments}
    marks=db.query(SchoolMark).filter(SchoolMark.organization_id==m.organization_id,
        SchoolMark.assessment_id.in_(assessment_ids)).all()
    totals={}
    for mark in marks:
        assessment=by_id[mark.assessment_id]
        key=mark.learner_id
        entry=totals.setdefault(key,{"weighted_score":Decimal("0"),"weight":Decimal("0"),"class_id":assessment.class_id})
        weight=Decimal(assessment.weight)
        entry["weighted_score"]+=(Decimal(mark.score)/Decimal(assessment.maximum_score))*Decimal("100")*weight
        entry["weight"]+=weight
    results=[]
    for learner_id,entry in totals.items():
        learner=_learner(db,m,learner_id)
        if class_id is not None and learner.class_id!=class_id: continue
        if not entry["weight"]: continue
        results.append({"learner_id":learner_id,"admission_number":learner.admission_number,
            "learner_name":learner.first_name+" "+learner.last_name,
            "class_id":learner.class_id,"average_percent":str((entry["weighted_score"]/entry["weight"]).quantize(Decimal("0.01")))})
    results.sort(key=lambda x:Decimal(x["average_percent"]),reverse=True)
    method=config.get("ranking_method","competition")
    previous=None; rank=0
    for index,item in enumerate(results,1):
        score=Decimal(item["average_percent"])
        if score!=previous: rank=index if method in ("competition","ordinal") else (rank+1)
        item["rank"]=index if method=="ordinal" else rank
        previous=score
    return {"academic_year":academic_year,"configuration":config,"rankings":results}


@router.post("/school/exam-timetables", status_code=201)
def create_exam_timetable(payload: ExamTimetableIn, m=Depends(active_membership),
                          u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m, "create")
    cls = _class(db,m,payload.class_id)
    if payload.branch_id and payload.branch_id != cls.branch_id:
        raise HTTPException(422, "Timetable branch must match the class branch")
    # Validate every slot and reject overlapping sessions for the same class/venue.
    normalized=[]
    for slot in payload.sessions:
        try:
            d=date.fromisoformat(str(slot["exam_date"]))
            start=str(slot["starts_at"]); end=str(slot["ends_at"])
            if len(start)!=5 or len(end)!=5 or end<=start: raise ValueError()
            subject_id=int(slot["subject_id"])
        except (KeyError,ValueError,TypeError):
            raise HTTPException(422,"Each session needs a valid date, subject_id, starts_at and ends_at")
        for other in normalized:
            if other["exam_date"]==d.isoformat() and max(start,other["starts_at"]) < min(end,other["ends_at"]):
                raise HTTPException(422,"Exam sessions in one timetable cannot overlap")
        normalized.append({**slot,"exam_date":d.isoformat(),"starts_at":start,"ends_at":end,"subject_id":subject_id})
    row=_create(db,m,u,"exam_timetable",{**payload.model_dump(mode="json"),"sessions":normalized,"status":"draft"})
    _audit(db,m,u,"school.exam_timetable.created","exam_timetable",row.id)
    _commit(db)
    return _data(row)


@router.get("/school/exam-timetables")
def list_exam_timetables(m=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(m,"read")
    return [_data(x) for x in _rows(db,m,"exam_timetable") if can_access_branch(m,x.branch_id)]


@router.post("/school/exam-sessions",status_code=201)
def create_exam_session(payload:ExamSessionIn,m=Depends(active_membership),
                        u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create")
    timetable=_get(db,m,"exam_timetable",payload.timetable_id)
    if timetable.data.get("status")!="draft":
        raise HTTPException(409,"Sessions can only be added to a draft timetable")
    start=payload.starts_at; end=payload.ends_at
    for s in timetable.data.get("sessions",[]):
        if s.get("exam_date")==payload.exam_date.isoformat() and max(start,s["starts_at"])<min(end,s["ends_at"]):
            raise HTTPException(409,"Session overlaps an existing exam")
    timetable.data={**timetable.data,"sessions":timetable.data.get("sessions",[])+[payload.model_dump(mode="json")]}
    _audit(db,m,u,"school.exam_session.created","exam_timetable",timetable.id)
    _commit(db)
    return _data(timetable)


@router.post("/school/exam-timetables/{timetable_id}/publish")
def publish_exam_timetable(timetable_id:int,m=Depends(active_membership),
                           u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    row=_get(db,m,"exam_timetable",timetable_id)
    if not row.data.get("sessions"): raise HTTPException(409,"Cannot publish an empty timetable")
    row.data={**row.data,"status":"published","published_by":u.id,"published_at":datetime.now(timezone.utc).isoformat()}
    _audit(db,m,u,"school.exam_timetable.published","exam_timetable",row.id)
    _commit(db)
    return _data(row)


@router.put("/school/exam-timetables/{timetable_id}/sessions/{session_index}/seating")
def save_seating_plan(timetable_id:int,session_index:int,payload:list[dict[str,Any]],m=Depends(active_membership),
                      u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    timetable=_get(db,m,"exam_timetable",timetable_id)
    sessions=list(timetable.data.get("sessions",[]))
    if session_index<0 or session_index>=len(sessions): raise HTTPException(404,"Exam session not found")
    seats=[str(x.get("seat","")).strip() for x in payload]
    learners=[int(x.get("learner_id",0)) for x in payload]
    if not payload or any(not x for x in seats) or len(seats)!=len(set(seats)) or len(learners)!=len(set(learners)) or 0 in learners:
        raise HTTPException(422,"Seating plan requires unique learner IDs and seat labels")
    timetable_class_id=int(timetable.data.get("class_id",0))
    for learner_id in learners:
        learner=_learner(db,m,learner_id)
        if learner.status!="active" or learner.class_id!=timetable_class_id:
            raise HTTPException(422,"Every seated learner must be active in the timetable class")
    sessions[session_index]={**sessions[session_index],"seating_plan":payload}
    timetable.data={**timetable.data,"sessions":sessions}
    _audit(db,m,u,"school.exam.seating_saved","exam_timetable",timetable.id)
    _commit(db)
    return _data(timetable)


@router.post("/school/assessments/{assessment_id}/moderation")
def moderate_assessment(assessment_id:int,payload:ModerationIn,m=Depends(active_membership),
                        u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    assessment=db.query(SchoolAssessment).filter_by(id=assessment_id,organization_id=m.organization_id).with_for_update().first()
    if not assessment: raise HTTPException(404,"Assessment not found")
    assessment_class=db.query(SchoolClass).filter_by(
        id=assessment.class_id,organization_id=m.organization_id).first()
    if not assessment_class or not can_access_branch(m,assessment_class.branch_id):
        raise HTTPException(404,"Assessment not found")
    if payload.decision=="return_for_revision" and len(payload.reason.strip())<5:
        raise HTTPException(422,"A reason is required when returning marks")
    marks_q=db.query(SchoolMark).filter_by(assessment_id=assessment_id,organization_id=m.organization_id)
    if payload.mark_ids: marks_q=marks_q.filter(SchoolMark.id.in_(payload.mark_ids))
    marks=marks_q.with_for_update().all()
    if not marks: raise HTTPException(409,"No marks are available for moderation")
    if any(mark.entered_by == u.id for mark in marks):
        raise HTTPException(403, "A user who entered marks cannot independently moderate those marks")
    row=_create(db,m,u,"moderation_decision",{"assessment_id":assessment_id,"decision":payload.decision,
        "reason":payload.reason.strip(),"mark_ids":[x.id for x in marks],"moderator_id":u.id,
        "created_at":datetime.now(timezone.utc).isoformat()})
    _audit(db,m,u,"school.marks.moderated","moderation_decision",row.id)
    _commit(db)
    return _data(row)


@router.post("/school/curriculum/nodes",status_code=201)
def create_curriculum_node(payload:CurriculumNodeIn,m=Depends(active_membership),
                           u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create")
    dup=next((x for x in _rows(db,m,"curriculum_node") if x.data.get("academic_year")==payload.academic_year
              and x.data.get("grade")==payload.grade and x.data.get("outcome_code")==payload.outcome_code),None)
    if dup: raise HTTPException(409,"Outcome code already exists for this grade and year")
    row=_create(db,m,u,"curriculum_node",payload.model_dump(mode="json"))
    _audit(db,m,u,"school.curriculum.created","curriculum_node",row.id)
    _commit(db)
    return _data(row)


@router.get("/school/curriculum/nodes")
def list_curriculum_nodes(academic_year:int|None=None,grade:str|None=None,m=Depends(active_membership),
                          db:Session=Depends(get_db)):
    require_permission(m,"read")
    rows=_rows(db,m,"curriculum_node")
    return [_data(x) for x in rows if (academic_year is None or x.data.get("academic_year")==academic_year)
            and (grade is None or x.data.get("grade")==grade)]


@router.post("/school/competencies",status_code=201)
def record_competency(payload:CompetencyIn,m=Depends(active_membership),
                      u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create")
    _learner(db,m,payload.learner_id)
    _get(db,m,"curriculum_node",payload.curriculum_node_id)
    row=_create(db,m,u,"competency",payload.model_dump(mode="json"))
    _audit(db,m,u,"school.competency.recorded","competency",row.id)
    _commit(db)
    return _data(row)


@router.get("/school/learners/{learner_id}/competencies")
def learner_competencies(learner_id:int,m=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(m,"read")
    _learner(db,m,learner_id)
    return [_data(x) for x in _rows(db,m,"competency") if x.data.get("learner_id")==learner_id]


@router.post("/school/promotions/bulk")
def bulk_promote(payload:BulkPromotionIn,m=Depends(active_membership),
                 u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    source=_class(db,m,payload.source_class_id); target=_class(db,m,payload.target_class_id)
    if source.id==target.id: raise HTTPException(422,"Source and target classes must differ")
    if payload.change_type=="promotion" and target.academic_year<=source.academic_year:
        raise HTTPException(422,"Promotion target must be a later academic year")
    if target.academic_year<source.academic_year: raise HTTPException(422,"Cannot move learners backwards")
    learners=db.query(SchoolLearner).filter(SchoolLearner.organization_id==m.organization_id,
        SchoolLearner.id.in_(payload.learner_ids),SchoolLearner.class_id==source.id,
        SchoolLearner.status=="active").with_for_update().all()
    found={x.id for x in learners}
    missing=sorted(set(payload.learner_ids)-found)
    if missing and not payload.skip_ineligible:
        raise HTTPException(422,{"message":"Some learners are not active in the source class","learner_ids":missing})
    moved=[]
    for learner in learners:
        learner.class_id=target.id
        learner.branch_id=target.branch_id
        hist=SchoolEnrollmentHistory(organization_id=m.organization_id,learner_id=learner.id,
            from_class_id=source.id,to_class_id=target.id,
            effective_date=datetime.combine(payload.effective_date,datetime.min.time(),tzinfo=timezone.utc),
            change_type=payload.change_type,reason=payload.reason.strip(),changed_by=u.id)
        db.add(hist); db.flush()
        moved.append({"learner_id":learner.id,"history_id":hist.id})
    _audit(db,m,u,"school.learners.bulk_placement","school_learner",source.id,
           f"target_class={target.id};moved={len(moved)};skipped={len(missing)}")
    _commit(db)
    return {"moved":moved,"skipped_learner_ids":missing,"count":len(moved)}


@router.post("/school/fees/charges",status_code=201)
def create_fee_charge(payload:FeeChargeIn,m=Depends(active_membership),
                      u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create")
    learner=_learner(db,m,payload.learner_id)
    if any(x.data.get("reference")==payload.reference for x in _rows(db,m,"fee_charge")):
        raise HTTPException(409,"Fee charge reference already exists")
    data=payload.model_dump(mode="json")
    data.update({"amount":str(payload.amount),"balance":str(payload.amount),"status":"unpaid"})
    row=_create(db,m,u,"fee_charge",data)
    _audit(db,m,u,"school.fee.charge_created","fee_charge",row.id,payload.reference)
    _commit(db)
    return _data(row)



class FeeChargePostIn(BaseModel):
    receivable_account_id: int = Field(gt=0)
    revenue_account_id: int = Field(gt=0)
    effective_date: date


@router.post("/school/fees/charges/{charge_id}/post")
def post_school_fee_charge(charge_id: int, payload: FeeChargePostIn,
                           m=Depends(active_membership), u: User=Depends(current_user),
                           db: Session=Depends(get_db)):
    """Recognize a school fee charge as student receivable and fee revenue once."""
    require_permission(m, "manage")
    charge = _get(db, m, "fee_charge", charge_id, for_update=True)
    if charge.created_by == u.id:
        raise HTTPException(403, "The fee-charge creator cannot independently approve its ledger posting")
    data = dict(charge.data or {})
    if data.get("journal_id"):
        journal = db.query(AccountingJournal).filter_by(
            id=data["journal_id"], organization_id=m.organization_id
        ).first()
        if (not journal or journal.status != "posted"
                or journal.reference != f"SCH-FEE-CHG-{charge.id}"):
            raise HTTPException(409, "Existing school-fee charge journal link is invalid")
        if (data.get("receivable_account_id") != payload.receivable_account_id
                or data.get("revenue_account_id") != payload.revenue_account_id):
            raise HTTPException(409, "School-fee charge was already posted using different accounts")
        return {"status": "already_posted", "charge": _data(charge), "journal_id": journal.id}
    amount = Decimal(str(data.get("amount", "0"))).quantize(Decimal("0.01"))
    if amount <= 0:
        raise HTTPException(409, "School-fee charge amount is invalid")
    if payload.receivable_account_id == payload.revenue_account_id:
        raise HTTPException(422, "Receivables and revenue accounts must be different")
    accounts = _accounting_get_accounts(
        db, m.organization_id, {payload.receivable_account_id, payload.revenue_account_id}
    )
    if accounts[payload.receivable_account_id].account_type != "asset":
        raise HTTPException(422, "Student receivables account must be an asset account")
    if accounts[payload.revenue_account_id].account_type != "revenue":
        raise HTTPException(422, "School fee income account must be a revenue account")
    if not all(accounts[x].allow_posting for x in (payload.receivable_account_id, payload.revenue_account_id)):
        raise HTTPException(422, "Both school-fee accounts must allow posting")
    learner = _learner(db, m, int(data["learner_id"]))
    branch_id = charge.branch_id or learner.branch_id
    if branch_id and not can_access_branch(m, branch_id):
        raise HTTPException(404, "Fee charge not found")
    journal = _accounting_make_journal(
        db, m, u, payload.effective_date, f"SCH-FEE-CHG-{charge.id}",
        f"School fee charge {data.get('reference', charge.id)}",
        [
            {"account_id": payload.receivable_account_id, "description": "Student fee receivable", "debit": amount, "credit": Decimal("0.00")},
            {"account_id": payload.revenue_account_id, "description": "School fee income", "debit": Decimal("0.00"), "credit": amount},
        ], branch_id,
    )
    data.update({
        "journal_id": journal.id,
        "posted_amount": str(amount),
        "receivable_account_id": payload.receivable_account_id,
        "revenue_account_id": payload.revenue_account_id,
        "posted_at": datetime.now(timezone.utc).isoformat(),
        "posted_by": u.id,
    })
    charge.data = data
    _audit(db, m, u, "school.fee.charge_posted", "fee_charge", charge.id,
           f"journal_id={journal.id};amount={amount}")
    _commit(db)
    return {"status": "posted", "charge": _data(charge), "journal_id": journal.id}


@router.post("/school/fees/payments",status_code=201)
def record_fee_payment(payload:FeePaymentIn,m=Depends(active_membership),
                       u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create")
    _lock_fee_payment_key(db,m.organization_id,payload.idempotency_key,"idempotency")
    _lock_fee_payment_key(db,m.organization_id,payload.reference,"reference")
    _learner(db,m,payload.learner_id,for_update=True)
    data=payload.model_dump(mode="json")
    fingerprint=_fee_payment_fingerprint(data)
    existing=next((x for x in _rows(db,m,"fee_payment") if x.data.get("idempotency_key")==payload.idempotency_key),None)
    if existing:
        existing_fingerprint=existing.data.get("request_fingerprint")
        if not existing_fingerprint:
            existing_fingerprint=_fee_payment_fingerprint(existing.data)
        if existing_fingerprint!=fingerprint:
            raise HTTPException(409,"Payment idempotency key was already used for a different receipt")
        if existing.branch_id is not None and not can_access_branch(m,existing.branch_id):
            raise HTTPException(404,"Payment not found")
        return _data(existing)
    duplicate_reference=next((x for x in _rows(db,m,"fee_payment")
                              if x.data.get("reference")==payload.reference),None)
    if duplicate_reference:
        raise HTTPException(409,"Payment reference has already been recorded")
    data.update({"amount":str(payload.amount),"unallocated":str(payload.amount),"allocations":[],
                 "request_fingerprint":fingerprint,"status":"pending_verification"})
    row=_create(db,m,u,"fee_payment",data)
    _audit(db,m,u,"school.fee.payment_received","fee_payment",row.id,payload.reference)
    _commit(db)
    return _data(row)


@router.post("/school/fees/payments/{payment_id}/allocate")
def allocate_fee_payment(payment_id:int,payload:FeeAllocationIn,m=Depends(active_membership),
                         u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    payment=_get(db,m,"fee_payment",payment_id,for_update=True)
    if payment.data.get("status") != "verified":
        raise HTTPException(409,"Fee receipt must be independently verified before allocation")
    if payment.data.get("allocations"): raise HTTPException(409,"Payment has already been allocated")
    try: available=Decimal(payment.data["unallocated"])
    except (InvalidOperation,KeyError): raise HTTPException(409,"Payment balance is invalid")
    charge_rows=db.query(Record).filter_by(
        organization_id=m.organization_id,module_key=MODULE,record_type="fee_charge"
    ).with_for_update().all()
    charges={x.id:x for x in charge_rows
             if x.data.get("learner_id")==payment.data.get("learner_id")
             and can_access_branch(m,x.branch_id)}
    allocations=[]; total=Decimal("0")
    requested={}
    for item in payload.allocations:
        try:
            charge_id=int(item["charge_id"]); amount=Decimal(str(item["amount"]))
        except (KeyError,ValueError,TypeError,InvalidOperation):
            raise HTTPException(422,"Each allocation needs charge_id and a valid amount")
        if amount<=0: raise HTTPException(422,"Allocation amounts must be positive")
        requested[charge_id]=requested.get(charge_id,Decimal("0"))+amount
    for charge_id,amount in requested.items():
        charge=charges.get(charge_id)
        if not charge: raise HTTPException(422,"Allocation references an invalid charge")
        balance=Decimal(charge.data["balance"])
        if amount>balance: raise HTTPException(422,"Allocation exceeds the outstanding charge balance")
        total+=amount; allocations.append((charge,amount))
    if total>available: raise HTTPException(422,"Allocations exceed the unallocated payment amount")
    for charge,amount in allocations:
        d=dict(charge.data); d["balance"]=str(Decimal(d["balance"])-amount)
        d["status"]="paid" if Decimal(d["balance"])==0 else "partial"
        charge.data=d
    p=dict(payment.data); p["allocations"]=[{"charge_id":c.id,"amount":str(a)} for c,a in allocations]
    p["unallocated"]=str(available-total); payment.data=p
    _audit(db,m,u,"school.fee.payment_allocated","fee_payment",payment.id,f"allocated={total}")
    _commit(db)
    return {"payment":_data(payment),"allocations":p["allocations"]}



class FeePaymentVerifyBankIn(BaseModel):
    bank_statement_line_id: int = Field(gt=0)


class FeePaymentVerifyCashIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class FeePaymentVerifyMpesaIn(BaseModel):
    cash_account_id: int = Field(gt=0)


class FeePaymentPostIn(BaseModel):
    cash_account_id: int = Field(gt=0)
    receivable_account_id: int = Field(gt=0)
    effective_date: date


@router.post("/school/fees/payments/{payment_id}/verify-bank")
def verify_school_fee_payment_bank(payment_id: int, payload: FeePaymentVerifyBankIn,
                                   m=Depends(active_membership), u: User=Depends(current_user),
                                   db: Session=Depends(get_db)):
    require_permission(m, "manage")
    payment = _get(db, m, "fee_payment", payment_id, for_update=True)
    data = dict(payment.data or {})
    if data.get("status") == "verified":
        if data.get("bank_statement_line_id") == payload.bank_statement_line_id:
            return {"status": "already_verified", "payment": _data(payment)}
        raise HTTPException(409, "Receipt is already verified against different evidence")
    if data.get("status") != "pending_verification" or data.get("method") == "cash":
        raise HTTPException(409, "Only pending non-cash receipts can use bank evidence verification")
    if payment.created_by == u.id:
        raise HTTPException(403, "The receipt creator cannot independently verify the receipt")
    line = db.query(AccountingBankStatementLine).filter_by(
        id=payload.bank_statement_line_id, organization_id=m.organization_id
    ).with_for_update().first()
    statement = db.query(AccountingBankStatement).filter_by(
        id=line.statement_id if line else -1, organization_id=m.organization_id
    ).with_for_update().first()
    if not line or not statement or line.matched_journal_line_id is not None:
        raise HTTPException(409, "Unmatched imported bank-statement evidence is required")
    learner = _learner(db, m, int(data["learner_id"]))
    branch_id = payment.branch_id or learner.branch_id
    if statement.bank_account_id <= 0 or (branch_id and statement.branch_id != branch_id):
        raise HTTPException(409, "Bank evidence belongs to a different branch or account context")
    if Decimal(line.amount) != Decimal(str(data["amount"])):
        raise HTTPException(409, "Bank evidence amount does not match the fee receipt")
    if line.transaction_date.date().isoformat() != str(data["payment_date"]):
        raise HTTPException(409, "Bank evidence date does not match the receipt date")
    if not str(data.get("reference", "")).strip() or line.reference.strip().upper() != str(data["reference"]).strip().upper():
        raise HTTPException(409, "Bank evidence reference does not match the receipt")
    data.update({"status": "verified", "verification_method": "bank_statement",
        "bank_statement_line_id": line.id, "cash_account_id": statement.bank_account_id,
        "verified_by": u.id, "verified_at": datetime.now(timezone.utc).isoformat()})
    payment.data = data
    _audit(db, m, u, "school.fee.payment_verified", "fee_payment", payment.id,
           f"bank_statement_line_id={line.id}")
    _commit(db)
    return {"status": "verified", "payment": _data(payment)}


@router.post("/school/fees/payments/{payment_id}/verify-cash")
def verify_school_cash_fee_payment(payment_id: int, payload: FeePaymentVerifyCashIn,
                                   m=Depends(active_membership), u: User=Depends(current_user),
                                   db: Session=Depends(get_db)):
    require_permission(m, "manage")
    payment = _get(db, m, "fee_payment", payment_id, for_update=True)
    data = dict(payment.data or {})
    if data.get("method") != "cash" or data.get("status") != "pending_verification":
        raise HTTPException(409, "Only pending cash receipts can use manual cash verification")
    if payment.created_by == u.id:
        raise HTTPException(403, "The receipt creator cannot verify their own cash receipt")
    data.update({"status": "verified", "verification_method": "independent_cash_count",
        "verification_reason": payload.reason.strip(), "verified_by": u.id,
        "verified_at": datetime.now(timezone.utc).isoformat()})
    payment.data = data
    _audit(db, m, u, "school.fee.cash_payment_verified", "fee_payment", payment.id,
           payload.reason.strip())
    _commit(db)
    return {"status": "verified", "payment": _data(payment)}


@router.post("/school/fees/payments/{payment_id}/verify-mpesa")
def verify_school_fee_payment_mpesa(payment_id: int, payload: FeePaymentVerifyMpesaIn,
                                    m=Depends(active_membership), u: User=Depends(current_user),
                                    db: Session=Depends(get_db)):
    """Independently verify a successful Daraja callback against a reconciled provider statement."""
    require_permission(m, "manage")
    payment = _get(db, m, "fee_payment", payment_id, for_update=True)
    data = dict(payment.data or {})
    if data.get("method") != "mpesa" or data.get("status") != "pending_verification":
        raise HTTPException(409, "Only pending M-Pesa school fee receipts can be independently verified")
    if payment.created_by == u.id:
        raise HTTPException(403, "The M-Pesa receipt creator cannot independently verify the receipt")
    from app.core.models import MpesaPaymentIntent
    from app.core.mpesa_settlement_models import MpesaSettlementLine, MpesaSettlementBatch
    intent = db.query(MpesaPaymentIntent).filter_by(
        id=data.get("provider_intent_id"), organization_id=m.organization_id,
        school_fee_payment_id=payment.id, status="success",
    ).with_for_update().first()
    if (not intent or not intent.mpesa_receipt_number
            or data.get("provider_receipt") != intent.mpesa_receipt_number
            or intent.requested_by == u.id):
        raise HTTPException(409, "A successful token-bound Daraja callback from a different operator is required")
    settlement = db.query(MpesaSettlementLine).filter_by(
        organization_id=m.organization_id, receipt_number=intent.mpesa_receipt_number,
        transaction_type="collection", matched_type="collection",
        matched_id=intent.id, status="matched",
    ).with_for_update().first()
    batch = db.query(MpesaSettlementBatch).filter_by(
        id=settlement.batch_id if settlement else -1,
        organization_id=m.organization_id, status="reconciled",
    ).first()
    amount = Decimal(str(data.get("amount", "0"))).quantize(Decimal("0.01"))
    if (not settlement or not batch
            or Decimal(str(settlement.amount)).quantize(Decimal("0.01")) != amount):
        raise HTTPException(409, "The M-Pesa receipt must be matched in a fully reconciled Safaricom settlement statement")
    accounts = _accounting_get_accounts(db, m.organization_id, {payload.cash_account_id})
    cash_account = accounts[payload.cash_account_id]
    if cash_account.account_type != "asset" or not cash_account.allow_posting:
        raise HTTPException(422, "M-Pesa settlement account must be an active posting asset account")
    if data.get("cash_account_id") and data["cash_account_id"] != payload.cash_account_id:
        raise HTTPException(409, "M-Pesa receipt was already verified against a different settlement account")
    data.update({
        "status": "verified",
        "verification_method": "daraja_callback_and_reconciled_settlement",
        "mpesa_settlement_line_id": settlement.id,
        "cash_account_id": payload.cash_account_id,
        "verified_by": u.id,
        "verified_at": datetime.now(timezone.utc).isoformat(),
    })
    payment.data = data
    _audit(db, m, u, "school.fee.mpesa.verified", "fee_payment", payment.id,
           f"intent:{intent.id};settlement_line:{settlement.id};cash_account:{payload.cash_account_id}")
    _commit(db)
    return {"status": "verified", "payment": _data(payment),
            "intent_id": intent.id, "settlement_line_id": settlement.id}


@router.post("/school/fees/payments/{payment_id}/post")
def post_school_fee_payment(payment_id: int, payload: FeePaymentPostIn,
                            m=Depends(active_membership), u: User=Depends(current_user),
                            db: Session=Depends(get_db)):
    """Post a received school-fee receipt once to cash/bank and student receivables."""
    require_permission(m, "manage")
    payment = _get(db, m, "fee_payment", payment_id, for_update=True)
    data = dict(payment.data or {})
    if data.get("journal_id"):
        journal = db.query(AccountingJournal).filter_by(
            id=data["journal_id"], organization_id=m.organization_id
        ).first()
        if (not journal or journal.status != "posted"
                or journal.reference != f"SCH-FEE-PAY-{payment.id}"):
            raise HTTPException(409, "Existing school-fee journal link is invalid")
        if (data.get("cash_account_id") != payload.cash_account_id
                or data.get("receivable_account_id") != payload.receivable_account_id):
            raise HTTPException(409, "School-fee receipt was already posted using different accounts")
        return {"status": "already_posted", "payment": _data(payment), "journal_id": journal.id}

    if data.get("status") != "verified":
        raise HTTPException(409, "Fee receipt must be independently verified before accounting posting")
    if data.get("method") == "mpesa":
        # A Daraja callback confirms the customer payment; the Safaricom
        # settlement statement independently confirms the collection batch.
        from app.core.models import MpesaPaymentIntent
        from app.core.mpesa_settlement_models import MpesaSettlementLine
        intent=db.query(MpesaPaymentIntent).filter_by(
            id=data.get("provider_intent_id"),organization_id=m.organization_id,
            school_fee_payment_id=payment.id,status="success").with_for_update().first()
        if not intent or not intent.mpesa_receipt_number:
            raise HTTPException(409,"M-Pesa receipt requires a successful token-bound Daraja callback")
        settlement=db.query(MpesaSettlementLine).filter_by(
            organization_id=m.organization_id,receipt_number=intent.mpesa_receipt_number,
            transaction_type="collection",matched_type="collection",matched_id=intent.id,
            status="matched").with_for_update().first()
        if (not settlement or Decimal(str(settlement.amount)).quantize(Decimal("0.01"))
                != Decimal(str(data.get("amount","0"))).quantize(Decimal("0.01"))):
            raise HTTPException(409,"M-Pesa receipt must match a Safaricom settlement statement before ledger posting")
        data["mpesa_settlement_line_id"]=settlement.id
    elif data.get("method") != "cash" and not data.get("bank_statement_line_id"):
        raise HTTPException(409, "Non-cash bank/card receipt requires imported bank-statement verification evidence")
    allocations = data.get("allocations", [])
    allocated_total = sum((Decimal(str(x.get("amount", "0"))) for x in allocations), Decimal("0.00"))
    if allocated_total != Decimal(str(data.get("amount", "0"))) or Decimal(str(data.get("unallocated", "0"))) != 0:
        raise HTTPException(409, "Receipt must be fully allocated to learner fee charges before posting")
    for allocation in allocations:
        charge = _get(db, m, "fee_charge", int(allocation["charge_id"]), for_update=True)
        charge_journal = db.query(AccountingJournal).filter_by(
            id=charge.data.get("journal_id"), organization_id=m.organization_id
        ).first() if charge.data.get("journal_id") else None
        if not charge_journal or charge_journal.status != "posted" or charge_journal.reference != f"SCH-FEE-CHG-{charge.id}":
            raise HTTPException(409, "All allocated fee charges must be posted to the general ledger first")
    if data.get("status") in {"void", "reversed", "refunded"}:
        raise HTTPException(409, "Voided or reversed fee receipts cannot be posted")
    amount = Decimal(str(data.get("amount", "0"))).quantize(Decimal("0.01"))
    if amount <= 0:
        raise HTTPException(409, "School-fee receipt amount is invalid")
    if payload.cash_account_id == payload.receivable_account_id:
        raise HTTPException(422, "Cash and receivables accounts must be different")
    accounts = _accounting_get_accounts(
        db, m.organization_id, {payload.cash_account_id, payload.receivable_account_id}
    )
    if accounts[payload.cash_account_id].account_type != "asset":
        raise HTTPException(422, "School-fee cash/bank account must be an asset account")
    if accounts[payload.receivable_account_id].account_type != "asset":
        raise HTTPException(422, "Student receivables account must be an asset account")
    if not accounts[payload.cash_account_id].allow_posting or not accounts[payload.receivable_account_id].allow_posting:
        raise HTTPException(422, "Both school-fee accounts must allow posting")
    if data.get("cash_account_id") and data.get("cash_account_id") != payload.cash_account_id:
        raise HTTPException(409, "Cash/bank account must match the account used to verify the receipt")
    learner = _learner(db, m, int(data["learner_id"]))
    branch_id = payment.branch_id or learner.branch_id
    if branch_id and not can_access_branch(m, branch_id):
        raise HTTPException(404, "Payment not found")
    journal = _accounting_make_journal(
        db, m, u, payload.effective_date, f"SCH-FEE-PAY-{payment.id}",
        f"School fee receipt {data.get('reference', payment.id)}",
        [
            {"account_id": payload.cash_account_id, "description": "School fee receipt cash/bank", "debit": amount, "credit": Decimal("0.00")},
            {"account_id": payload.receivable_account_id, "description": "Settle student fee receivable", "debit": Decimal("0.00"), "credit": amount},
        ], branch_id,
    )
    if data.get("bank_statement_line_id"):
        bank_line = db.query(AccountingBankStatementLine).filter_by(
            id=data["bank_statement_line_id"], organization_id=m.organization_id
        ).with_for_update().first()
        statement = db.query(AccountingBankStatement).filter_by(
            id=bank_line.statement_id if bank_line else -1,
            organization_id=m.organization_id
        ).with_for_update().first()
        if (not bank_line or not statement or bank_line.matched_journal_line_id is not None
                or bank_line.bank_account_id != payload.cash_account_id
                or statement.bank_account_id != payload.cash_account_id
                or Decimal(bank_line.amount) != amount
                or bank_line.reference.strip().upper() != str(data.get("reference", "")).strip().upper()):
            raise HTTPException(409, "Verified bank evidence is no longer valid or has already been reconciled")
        if branch_id and statement.branch_id not in (None, branch_id):
            raise HTTPException(409, "Bank evidence belongs to a different branch")
        if statement.branch_id and not can_access_branch(m, statement.branch_id):
            raise HTTPException(404, "Bank evidence not found")
        cash_line = db.query(AccountingJournalLine).filter_by(
            organization_id=m.organization_id, journal_id=journal.id,
            account_id=payload.cash_account_id, debit=amount
        ).first()
        if not cash_line:
            raise HTTPException(500, "Could not link the fee receipt to its cash journal line")
        bank_line.matched_journal_line_id = cash_line.id
        bank_line.matched_by = u.id
        bank_line.matched_at = datetime.now(timezone.utc)
    data.update({
        "journal_id": journal.id,
        "posted_amount": str(amount),
        "cash_account_id": payload.cash_account_id,
        "receivable_account_id": payload.receivable_account_id,
        "posted_at": datetime.now(timezone.utc).isoformat(),
        "posted_by": u.id,
    })
    payment.data = data
    _audit(db, m, u, "school.fee.payment_posted", "fee_payment", payment.id,
           f"journal_id={journal.id};amount={amount}")
    _commit(db)
    return {"status": "posted", "payment": _data(payment), "journal_id": journal.id}


@router.get("/school/fees/learners/{learner_id}/accounting-reconciliation")
def reconcile_school_fee_accounting(learner_id: int, m=Depends(active_membership),
                                    u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m, "read")
    learner=_learner(db, m, learner_id, guardian_permission="fees")
    _assert_teacher_learner_scope(db,m,u,learner)
    sources = (
        ("fee_charge", f"SCH-FEE-CHG-", "charge"),
        ("fee_payment", f"SCH-FEE-PAY-", "payment"),
    )
    issues = []
    verified = []
    totals = {"charges": Decimal("0.00"), "payments": Decimal("0.00")}
    for kind, prefix, label in sources:
        rows = [x for x in _rows(db, m, kind)
                if x.data.get("learner_id") == learner_id and can_access_branch(m, x.branch_id)]
        for source in rows:
            data = source.data or {}
            journal_id = data.get("journal_id")
            if not journal_id:
                issues.append({"source_type": label, "source_id": source.id, "reason": "source_not_posted"})
                continue
            amount = Decimal(str(data.get("posted_amount", "0"))).quantize(Decimal("0.01"))
            journal = db.query(AccountingJournal).filter_by(
                id=journal_id, organization_id=m.organization_id
            ).first()
            lines = db.query(AccountingJournalLine).filter_by(
                journal_id=journal_id, organization_id=m.organization_id
            ).all() if journal else []
            expected_accounts = (
                {data.get("receivable_account_id"), data.get("revenue_account_id")}
                if label == "charge" else
                {data.get("cash_account_id"), data.get("receivable_account_id")}
            )
            debit = sum((Decimal(x.debit) for x in lines), Decimal("0.00"))
            credit = sum((Decimal(x.credit) for x in lines), Decimal("0.00"))
            expected_reference = f"{prefix}{source.id}"
            expected_branch = source.branch_id
            if (not journal or journal.status != "posted" or journal.reference != expected_reference
                    or journal.branch_id != expected_branch or amount <= 0
                    or len(lines) != 2 or debit != amount or credit != amount
                    or {x.account_id for x in lines} != expected_accounts):
                issues.append({"source_type": label, "source_id": source.id, "reason": "source_journal_mismatch"})
                continue
            totals["charges" if label == "charge" else "payments"] += amount
            verified.append({"source_type": label, "source_id": source.id,
                             "journal_id": journal.id, "amount": str(amount)})
    refunds=[x for x in _rows(db,m,"fee_refund")
        if x.data.get("learner_id")==learner_id and x.data.get("status")=="posted" and can_access_branch(m,x.branch_id)]
    adjustments=[x for x in _rows(db,m,"fee_adjustment")
        if x.data.get("learner_id")==learner_id and x.data.get("status")=="applied" and can_access_branch(m,x.branch_id)]
    refund_total=Decimal("0.00"); adjustment_credits=Decimal("0.00"); adjustment_debits=Decimal("0.00")
    for refund in refunds:
        data=refund.data or {}; journal_id=data.get("journal_id")
        journal=db.query(AccountingJournal).filter_by(id=journal_id,organization_id=m.organization_id).first() if journal_id else None
        lines=db.query(AccountingJournalLine).filter_by(journal_id=journal_id,organization_id=m.organization_id).all() if journal else []
        amount=Decimal(str(data.get("amount","0"))).quantize(Decimal("0.01"))
        if (not journal or journal.status!="posted" or journal.reference!=f"SCH-FEE-REF-{refund.id}"
            or journal.branch_id!=refund.branch_id or len(lines)!=2 or amount<=0
            or sum((Decimal(x.debit) for x in lines),Decimal("0.00"))!=amount
            or sum((Decimal(x.credit) for x in lines),Decimal("0.00"))!=amount):
            issues.append({"source_type":"refund","source_id":refund.id,"reason":"source_journal_mismatch"})
            continue
        refund_total+=amount
        verified.append({"source_type":"refund","source_id":refund.id,"journal_id":journal.id,"amount":str(amount)})
    for adjustment in adjustments:
        data=adjustment.data or {}; journal_id=data.get("journal_id")
        journal=db.query(AccountingJournal).filter_by(id=journal_id,organization_id=m.organization_id).first() if journal_id else None
        lines=db.query(AccountingJournalLine).filter_by(journal_id=journal_id,organization_id=m.organization_id).all() if journal else []
        amount=Decimal(str(data.get("amount","0"))).quantize(Decimal("0.01"))
        reference=(f"SCH-FEE-ASSIST-{data.get('source_id')}" if data.get("source_type") in
            {"bursary","scholarship","fee_waiver","discount"} else f"SCH-FEE-ADJ-{adjustment.id}")
        if (not journal or journal.status!="posted" or journal.reference!=reference
            or journal.branch_id!=adjustment.branch_id or len(lines)!=2 or amount<=0
            or sum((Decimal(x.debit) for x in lines),Decimal("0.00"))!=amount
            or sum((Decimal(x.credit) for x in lines),Decimal("0.00"))!=amount):
            issues.append({"source_type":"fee_adjustment","source_id":adjustment.id,"reason":"source_journal_mismatch"})
            continue
        if data.get("direction")=="debit": adjustment_debits+=amount
        else: adjustment_credits+=amount
        verified.append({"source_type":"fee_adjustment","source_id":adjustment.id,"journal_id":journal.id,"amount":str(amount)})
    return {
        "learner_id": learner_id,
        "status": "reconciled" if not issues else "exception",
        "verified_charge_total": str(totals["charges"]),
        "verified_payment_total": str(totals["payments"]),
        "verified_refund_total": str(refund_total),
        "verified_adjustment_credits": str(adjustment_credits),
        "verified_adjustment_debits": str(adjustment_debits),
        "verified_net_receivable_movement": str(totals["charges"] + adjustment_debits - adjustment_credits - totals["payments"] + refund_total),
        "verified_source_count": len(verified),
        "verified_sources": verified,
        "issues": issues,
    }


@router.get("/school/fees/learners/{learner_id}/statement")
def learner_fee_statement(learner_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    learner=_learner(db,m,learner_id,guardian_permission="fees")
    _assert_teacher_learner_scope(db,m,u,learner)
    charges=[x for x in _rows(db,m,"fee_charge") if x.data.get("learner_id")==learner_id and can_access_branch(m,x.branch_id)]
    payments=[x for x in _rows(db,m,"fee_payment") if x.data.get("learner_id")==learner_id and can_access_branch(m,x.branch_id)]
    adjustments=[x for x in _rows(db,m,"fee_adjustment") if x.data.get("learner_id")==learner_id and x.data.get("status")=="applied" and can_access_branch(m,x.branch_id)]
    refunds=[x for x in _rows(db,m,"fee_refund") if x.data.get("learner_id")==learner_id and x.data.get("status")=="posted" and can_access_branch(m,x.branch_id)]
    total_charged=sum((Decimal(x.data["amount"]) for x in charges),Decimal("0"))
    outstanding=sum((Decimal(x.data["balance"]) for x in charges),Decimal("0"))
    verified_payments=[x for x in payments if x.data.get("status") in {"verified","posted"}]
    gross_received=sum((Decimal(x.data["amount"]) for x in verified_payments),Decimal("0"))
    refunded=sum((Decimal(x.data.get("refunded_total","0")) for x in verified_payments),Decimal("0"))
    received=gross_received-refunded
    pending=sum((Decimal(x.data["amount"]) for x in payments if x.data.get("status") in {"pending_verification","pending_provider"}),Decimal("0"))
    allocated=sum((sum((Decimal(a["amount"]) for a in x.data.get("allocations",[])),Decimal("0")) for x in verified_payments),Decimal("0"))
    if str(getattr(m, "role", "")).lower() == "guardian":
        return {
            "learner_id": learner_id,
            "currency": "KES",
            "total_charged": str(total_charged),
            "received": str(received),
            "pending_verification": str(pending),
            "outstanding": str(outstanding),
            "charges": [
                {
                    "id": row.id,
                    "description": row.data.get("description", ""),
                    "due_date": row.data.get("due_date"),
                    "balance": row.data.get("balance", "0"),
                    "status": row.data.get("status"),
                }
                for row in charges
            ],
            "payments": [
                {
                    "id": row.id,
                    "amount": row.data.get("amount"),
                    "method": row.data.get("method"),
                    "status": row.data.get("status"),
                    "payment_date": row.data.get("payment_date"),
                    "provider_status": row.data.get("provider_status"),
                }
                for row in payments
            ],
        }
    return {"learner_id":learner_id,"currency":"KES","charges":[_data(x) for x in charges],
            "payments":[_data(x) for x in payments],"adjustments":[_data(x) for x in adjustments],
            "refunds":[_data(x) for x in refunds],"total_charged":str(total_charged),
            "received":str(received),"pending_verification":str(pending),
            "allocated":str(allocated),"unallocated":str(received-allocated),
            "refunded":str(sum((Decimal(x.data["amount"]) for x in refunds),Decimal("0"))),
            "outstanding":str(outstanding),"arrears":[_data(x) for x in charges if x.data.get("due_date","")<date.today().isoformat() and Decimal(x.data["balance"])>0]}


@router.post("/school/guardians/links",status_code=201)
def link_guardian(payload:GuardianLinkIn,m=Depends(active_membership),
                  u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    _learner(db,m,payload.learner_id)
    guardian=db.query(User).filter_by(id=payload.guardian_user_id,is_active=True).first()
    if not guardian: raise HTTPException(404,"Guardian user account not found")
    if payload.guardian_user_id==u.id: raise HTTPException(422,"Staff cannot link themselves as a guardian")
    if not set(payload.permissions).issubset({"academic","fees"}):
        raise HTTPException(422,"Unsupported guardian permission")
    duplicate=next((x for x in _rows(db,m,"guardian_link") if x.data.get("guardian_user_id")==payload.guardian_user_id
                    and x.data.get("learner_id")==payload.learner_id and x.data.get("active")),None)
    if duplicate: raise HTTPException(409,"Guardian is already linked to this learner")
    row=_create(db,m,u,"guardian_link",{**payload.model_dump(mode="json"),"active":True})
    _audit(db,m,u,"school.guardian.linked","guardian_link",row.id)
    _commit(db)
    return _data(row)


@router.post("/school/guardian/learners/{learner_id}/payments", status_code=202)
def create_guardian_fee_payment(learner_id: int, payload: GuardianFeePaymentIn,
                                m=Depends(active_membership), u:User=Depends(current_user),
                                db:Session=Depends(get_db)):
    require_permission(m, "read")
    if str(getattr(m, "role", "")).lower() != "guardian":
        raise HTTPException(403, "This payment route is reserved for linked guardians")
    learner = _learner(db, m, learner_id, guardian_permission="fees")
    if not learner.branch_id or not can_access_branch(m, learner.branch_id):
        raise HTTPException(404, "Learner not found")
    if payload.amount != payload.amount.quantize(Decimal("1")):
        raise HTTPException(422, "M-Pesa school fee payments must be whole KES amounts")
    if db.query(Organization.currency).filter_by(id=m.organization_id).scalar() != "KES":
        raise HTTPException(422, "M-Pesa school fee payments require KES organization currency")
    from app.api.mpesa import STKPushIn, _enabled, initiate_school_fee_stk_push, normalize_phone
    try:
        normalize_phone(payload.phone_number)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    _enabled(db, m.organization_id)

    _lock_fee_payment_key(db, m.organization_id, payload.idempotency_key, "idempotency")
    existing = next(
        (row for row in _rows(db, m, "fee_payment")
         if row.data.get("idempotency_key") == payload.idempotency_key),
        None,
    )
    if existing:
        if (int(existing.data.get("learner_id", 0)) != learner.id
                or Decimal(str(existing.data.get("amount", "0"))) != payload.amount
                or existing.data.get("method") != "mpesa"
                or existing.created_by != u.id):
            raise HTTPException(409, "Payment idempotency key was already used for a different payment")
        result = initiate_school_fee_stk_push(
            existing.id, STKPushIn(phone_number=payload.phone_number), m, u, db
        )
        return {"payment_id": existing.id, **result}

    _lock_fee_payment_key(
        db, m.organization_id, str(learner.id), "guardian-learner-limit"
    )
    charges = [
        row for row in _rows(db, m, "fee_charge")
        if int(row.data.get("learner_id", 0)) == learner.id
        and can_access_branch(m, row.branch_id)
        and Decimal(str(row.data.get("balance", "0"))) > 0
    ]
    outstanding = sum((Decimal(str(row.data["balance"])) for row in charges), Decimal("0"))
    pending = sum((
        Decimal(str(row.data.get("amount", "0")))
        for row in _rows(db, m, "fee_payment")
        if int(row.data.get("learner_id", 0)) == learner.id
        and row.data.get("status") in {"pending_verification", "pending_provider", "verified"}
        and can_access_branch(m, row.branch_id)
    ), Decimal("0"))
    available = outstanding - pending
    if available <= 0:
        raise HTTPException(409, "There are no outstanding fees for this learner")
    if payload.amount > available:
        raise HTTPException(422, "Payment amount exceeds the outstanding learner fee balance")
    reference = "GDN-" + uuid.uuid4().hex[:24].upper()
    fingerprint = hashlib.sha256(
        f"{learner.id}:{payload.amount.quantize(Decimal('0.01'))}:mpesa".encode()
    ).hexdigest()
    data = {
        "learner_id": learner.id,
        "amount": str(payload.amount.quantize(Decimal("0.01"))),
        "payment_date": date.today().isoformat(),
        "method": "mpesa",
        "reference": reference,
        "idempotency_key": payload.idempotency_key,
        "request_fingerprint": fingerprint,
        "unallocated": str(payload.amount.quantize(Decimal("0.01"))),
        "allocations": [],
        "status": "pending_verification",
    }
    payment = _create(db, m, u, "fee_payment", data)
    _audit(db, m, u, "school.guardian_fee_payment.created", "fee_payment", payment.id,
           f"learner_id={learner.id};amount={payload.amount}")
    _commit(db)
    result = initiate_school_fee_stk_push(
        payment.id, STKPushIn(phone_number=payload.phone_number), m, u, db
    )
    return {"payment_id": payment.id, **result}


@router.post("/school/learners/{learner_id}/student-invitation", status_code=201)
def invite_school_student(
    learner_id: int,
    payload: SchoolStudentInvitationIn,
    m=Depends(active_membership),
    u: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(m, "manage")
    if (m.role or "").lower() not in {"org_admin", "school_admin", "registrar"}:
        raise HTTPException(403, "Only authorised school administration staff can invite student accounts")
    learner = _learner(db, m, learner_id, for_update=True)
    if learner.status not in {"active", "enrolled"}:
        raise HTTPException(409, "Only active or enrolled learners can receive a student account")
    if learner.user_id is not None:
        raise HTTPException(409, "A student account is already linked to this learner")

    email = str(payload.email).strip().lower()
    pending = db.query(OrganizationInvitation).filter_by(
        organization_id=m.organization_id,
        learner_id=learner.id,
        accepted_at=None,
        revoked_at=None,
    ).first()
    if pending:
        raise HTTPException(409, "A student invitation is already pending for this learner")

    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    invitation = OrganizationInvitation(
        organization_id=m.organization_id,
        learner_id=learner.id,
        email=email,
        role="school_student",
        branch_scope="*",
        token_hash=token_hash,
        expires_at=expires_at,
        created_by=u.id,
    )
    try:
        db.add(invitation)
        db.flush()
        from app.services.identity_email import queue_organization_invitation_email
        organization = db.get(Organization, m.organization_id)
        queue_organization_invitation_email(
            db,
            user_id=u.id,
            email=email,
            full_name=f"{learner.first_name} {learner.last_name}",
            organization_name=organization.name if organization else "your school",
            token=token,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        _audit(db, m, u, "school.student.invitation_created", "school_learner", learner.id, email)
        _commit(db)
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503, "Student invitation email delivery is not configured. Configure email delivery and retry.") from exc
    return {"email": email, "expires_at": expires_at.isoformat(), "delivery": "queued"}


@router.get("/school/guardian/portal")
def guardian_portal(m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    links=[x for x in _rows(db,m,"guardian_link") if x.data.get("guardian_user_id")==u.id and x.data.get("active")]
    if not links: raise HTTPException(403,"No active guardian-to-learner link")
    output=[]
    for link in links:
        permissions=set(link.data.get("permissions",[]))
        permitted = permissions.intersection({"academic", "fees"})
        if not permitted:
            continue
        learner=_learner(
            db, m, int(link.data["learner_id"]),
            guardian_permission="academic" if "academic" in permitted else "fees",
        )
        item={"learner":{"id":learner.id,"admission_number":learner.admission_number,
                         "first_name":learner.first_name,"last_name":learner.last_name}}
        if "fees" in permissions:
            charges=[x for x in _rows(db,m,"fee_charge") if x.data.get("learner_id")==learner.id and can_access_branch(m,x.branch_id)]
            payments=[x for x in _rows(db,m,"fee_payment")
                      if x.data.get("learner_id")==learner.id and can_access_branch(m,x.branch_id)]
            balance=sum((Decimal(x.data["balance"]) for x in charges),Decimal("0"))
            pending=sum((Decimal(x.data.get("amount","0")) for x in payments
                         if x.data.get("status") in {"pending_provider","pending_verification","verified"}),
                        Decimal("0"))
            item["fee_balance"]=str(max(Decimal("0"),balance-pending))
        if "academic" in permissions:
            item["report_cards"]=[_data(x) for x in _rows(db,m,"report_card") if x.data.get("learner_id")==learner.id and x.data.get("status")=="published" and can_access_branch(m,x.branch_id)]
        output.append(item)
    return {"learners":output}


@router.get("/school/student/portal")
def school_student_portal(m=Depends(active_membership), u:User=Depends(current_user), db:Session=Depends(get_db)):
    require_permission(m, "read")
    if (m.role or "").lower() != "school_student":
        raise HTTPException(403, "This portal is for linked school student accounts")
    learner = db.query(SchoolLearner).filter_by(
        organization_id=m.organization_id,
        user_id=u.id,
    ).first()
    if not learner or learner.status not in {"active", "enrolled"}:
        raise HTTPException(404, "No active learner profile is linked to this account")
    if learner.branch_id and not can_access_branch(m, learner.branch_id):
        raise HTTPException(404, "Learner not found")

    school_class = db.query(SchoolClass).filter_by(
        id=learner.class_id,
        organization_id=m.organization_id,
    ).first() if learner.class_id else None
    report_cards = [
        _data(row)
        for row in db.query(Record).filter_by(
            organization_id=m.organization_id,
            module_key=MODULE,
            record_type="report_card",
        ).order_by(Record.id.desc()).all()
        if (row.data or {}).get("learner_id") == learner.id
        and (row.data or {}).get("status") == "published"
        and can_access_branch(m, row.branch_id)
    ][:20]
    competencies = [
        _data(row)
        for row in db.query(Record).filter_by(
            organization_id=m.organization_id,
            module_key=MODULE,
            record_type="competency",
        ).order_by(Record.id.desc()).all()
        if (row.data or {}).get("learner_id") == learner.id and can_access_branch(m, row.branch_id)
    ][:30]
    attendance = db.query(SchoolAttendance).filter_by(
        organization_id=m.organization_id,
        learner_id=learner.id,
    ).order_by(SchoolAttendance.attendance_date.desc()).limit(30).all()
    return {
        "learner": {
            "id": learner.id,
            "admission_number": learner.admission_number,
            "first_name": learner.first_name,
            "last_name": learner.last_name,
            "status": learner.status,
            "class_name": school_class.name if school_class else None,
            "stream": school_class.stream if school_class else None,
        },
        "report_cards": report_cards,
        "competencies": competencies,
        "attendance": [
            {"id": row.id, "attendance_date": row.attendance_date.isoformat(), "status": row.status}
            for row in attendance
        ],
    }


@router.post("/school/staff/profiles",status_code=201)
def create_staff_profile(payload:StaffProfileIn,m=Depends(active_membership),
                         u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    if payload.branch_id and not can_access_branch(m,payload.branch_id):
        raise HTTPException(403,"Branch is outside your access scope")
    member=db.query(Membership).filter_by(
        organization_id=m.organization_id,user_id=payload.user_id,is_active=True
    ).first()
    if not member:
        raise HTTPException(422,"Staff user must have an active organization membership")
    if payload.department_id is not None:
        department=db.query(EducationDepartment).filter_by(
            id=payload.department_id,organization_id=m.organization_id,is_active=True
        ).first()
        if not department or not can_access_branch(m,department.branch_id):
            raise HTTPException(404,"Department not found")
    if payload.staff_type=="teacher":
        for cid in payload.class_ids: _class(db,m,cid)
    row=_create(db,m,u,"staff_profile",payload.model_dump(mode="json"))
    _audit(db,m,u,"school.staff.profile_created","staff_profile",row.id)
    _commit(db)
    return _data(row)


@router.get("/school/teacher/portal")
def teacher_portal(m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    profiles=[x for x in _rows(db,m,"staff_profile") if x.data.get("user_id")==u.id and x.data.get("staff_type")=="teacher"]
    if not profiles: raise HTTPException(403,"No teacher profile is linked to this account")
    class_ids={cid for p in profiles for cid in p.data.get("class_ids",[])}
    classes=[_class(db,m,cid) for cid in class_ids]
    return {"classes":[{"id":x.id,"name":x.name,"stream":x.stream,"academic_year":x.academic_year} for x in classes],
            "assessments":[{"id":x.id,"title":x.title,"class_id":x.class_id,"subject_id":x.subject_id,
                            "status":x.status} for x in db.query(SchoolAssessment).filter(
                SchoolAssessment.organization_id==m.organization_id,SchoolAssessment.class_id.in_(class_ids or {-1})).all()]}



class ReportCardIn(BaseModel):
    learner_id: int = Field(gt=0)
    academic_year: int = Field(ge=2000, le=2200)
    term: str = Field(min_length=1, max_length=40)
    summary: str = Field(default="", max_length=4000)
    grades: dict[str, Any] = Field(default_factory=dict)



@router.get("/school/staff/portal")
def staff_portal(m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    profiles=[x for x in _rows(db,m,"staff_profile") if x.data.get("user_id")==u.id]
    if not profiles: raise HTTPException(403,"No staff profile is linked to this account")
    return {"profiles":[_data(x) for x in profiles],
            "pending_report_cards":sum(1 for x in _visible_rows(db,m,"report_card") if x.data.get("status")=="submitted"),
            "pending_moderation":sum(1 for x in _visible_rows(db,m,"moderation_decision") if x.data.get("decision")=="return_for_revision")}


@router.post("/school/report-cards",status_code=201)
def create_report_card(payload:ReportCardIn,m=Depends(active_membership),
                       u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create")
    learner=_learner(db,m,payload.learner_id)
    _assert_teacher_learner_scope(db,m,u,learner)
    duplicate=next((x for x in _rows(db,m,"report_card") if x.data.get("learner_id")==learner.id
                    and x.data.get("academic_year")==payload.academic_year
                    and x.data.get("term")==payload.term),None)
    if duplicate: raise HTTPException(409,"A report card already exists for this learner, year and term")
    row=_create(db,m,u,"report_card",{**payload.model_dump(mode="json"),"status":"draft"})
    _audit(db,m,u,"school.report_card.created","report_card",row.id)
    _commit(db)
    return _data(row)


@router.post("/school/report-cards/{report_card_id}/submit")
def submit_report_card(report_card_id:int,m=Depends(active_membership),
                       u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create")
    row=_get(db,m,"report_card",report_card_id)
    if row.data.get("status")!="draft": raise HTTPException(409,"Only draft report cards can be submitted")
    row.data={**row.data,"status":"submitted","submitted_by":u.id,
              "submitted_at":datetime.now(timezone.utc).isoformat()}
    _audit(db,m,u,"school.report_card.submitted","report_card",row.id)
    _commit(db)
    return _data(row)


@router.post("/school/report-cards/{report_card_id}/decision")
def report_card_decision(report_card_id:int,payload:ReportCardDecisionIn,m=Depends(active_membership),
                         u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    row=_get(db,m,"report_card",report_card_id,for_update=True)
    data=dict(row.data)
    status=data.get("status","draft")
    if payload.decision=="approve":
        if status not in ("draft","submitted"): raise HTTPException(409,"Only draft/submitted cards can be approved")
        if row.created_by == u.id or data.get("submitted_by") == u.id:
            raise HTTPException(403,"The report-card author or submitter cannot independently approve it")
        data.update(status="approved",approved_by=u.id,approved_at=datetime.now(timezone.utc).isoformat())
    elif payload.decision=="reject":
        if len(payload.reason.strip())<5: raise HTTPException(422,"A rejection reason is required")
        if status not in ("draft","submitted"): raise HTTPException(409,"Only draft/submitted cards can be rejected")
        data.update(status="rejected",rejection_reason=payload.reason.strip(),rejected_by=u.id)
    else:
        if status!="approved": raise HTTPException(409,"Only approved report cards can be published")
        if data.get("approved_by") == u.id or row.created_by == u.id or data.get("submitted_by") == u.id:
            raise HTTPException(403,"The report-card author, submitter and approver must be separate from the publisher")
        data.update(status="published",published_by=u.id,published_at=datetime.now(timezone.utc).isoformat())
    row.data=data
    _audit(db,m,u,"school.report_card."+payload.decision,"report_card",row.id)
    _commit(db)
    return _data(row)


@router.get("/school/transcripts/{learner_id}")
def downloadable_transcript(learner_id:int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    learner=_learner(db,m,learner_id,guardian_permission="academic")
    _assert_teacher_learner_scope(db,m,u,learner)
    cards=[x.data for x in _rows(db,m,"report_card") if x.data.get("learner_id")==learner_id and x.data.get("status")=="published"]
    transcript={"learner":{"admission_number":learner.admission_number,"first_name":learner.first_name,
                           "last_name":learner.last_name},"report_cards":cards}
    canonical=json.dumps(transcript,sort_keys=True,separators=(",",":"),ensure_ascii=False)
    digest=hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return Response(content=canonical,media_type="application/json",
        headers={"Content-Disposition":f'attachment; filename="transcript-{learner.admission_number}.json"',
                 "X-Transcript-Algorithm":"SHA-256","X-Transcript-Digest":digest,
                 "Cache-Control":"no-store, private"})


@router.post("/school/notifications",status_code=201)
def create_guardian_notification(payload:dict[str,Any],m=Depends(active_membership),
                                 u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create")
    learner_id=int(payload.get("learner_id",0))
    _learner(db,m,learner_id)
    message=str(payload.get("message","")).strip()
    category=str(payload.get("category","general"))
    if not message or len(message)>2000 or category not in {"academic","fees","attendance","general"}:
        raise HTTPException(422,"A valid message and notification category are required")
    links=[x for x in _rows(db,m,"guardian_link") if x.data.get("learner_id")==learner_id and x.data.get("active")]
    recipients=sorted({int(x.data["guardian_user_id"]) for x in links})
    event_key=hashlib.sha256(f"school-notification:{m.organization_id}:{uuid.uuid4().hex}".encode()).hexdigest()
    row=_create(db,m,u,"guardian_notification",{"learner_id":learner_id,"message":message,
        "category":category,"guardian_user_ids":recipients,"delivery_event_key":event_key,
        "status":"queued","created_at":datetime.now(timezone.utc).isoformat()})
    # Fan out through the existing encrypted, retrying SMS/WhatsApp outbox.
    # Delivery status is never called delivered until a provider receipt arrives.
    from app.services.workflow_notifications import _queue_channel_delivery
    queued=0
    if recipients:
        guardians=db.query(User).filter(User.id.in_(recipients),User.is_active.is_(True)).all()
        for guardian in guardians:
            membership=db.query(Membership).filter_by(
                organization_id=m.organization_id,user_id=guardian.id,is_active=True).first()
            if not membership: continue
            prefs=membership.notification_preferences or {}
            phone=str(guardian.phone or "").strip()
            for channel in ("sms","whatsapp"):
                if not prefs.get(channel,False): continue
                try:
                    queued += int(_queue_channel_delivery(db,organization_id=m.organization_id,
                        branch_id=row.branch_id,recipient_user_id=guardian.id,phone=phone,
                        channel=channel,event_key=event_key,
                        body=f"OneCore school {category} update: {message}"))
                except Exception:
                    # Preserve the in-app notification and report provider queue failure.
                    continue
    data=dict(row.data);data["queued_provider_deliveries"]=queued
    data["status"]="queued" if queued else "in_app_only"
    row.data=data
    _audit(db,m,u,"school.guardian_notification.queued","guardian_notification",row.id,
        f"provider_deliveries={queued}")
    _commit(db)
    return _data(row)


@router.get("/school/dashboard")
def school_dashboard(m=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(m,"read")
    if str(getattr(m,"role","")).lower()=="guardian":
        raise HTTPException(403,"Use the linked learner guardian portal for school information")
    learners=[x for x in db.query(SchoolLearner).filter_by(organization_id=m.organization_id).all()
              if can_access_branch(m,x.branch_id)]
    classes=[x for x in db.query(SchoolClass).filter_by(organization_id=m.organization_id,is_active=True).all()
             if can_access_branch(m,x.branch_id)]
    class_ids={x.id for x in classes}
    assessments=db.query(SchoolAssessment).filter(
        SchoolAssessment.organization_id==m.organization_id,
        SchoolAssessment.class_id.in_(class_ids or {-1})).all()
    charges=_visible_rows(db,m,"fee_charge"); payments=_visible_rows(db,m,"fee_payment")
    total_due=sum((Decimal(x.data["balance"]) for x in charges),Decimal("0"))
    verified_payments=[x for x in payments if x.data.get("status") in {"verified","posted"}]
    posted_refunds=[x for x in _visible_rows(db,m,"fee_refund") if x.data.get("status")=="posted"]
    refund_total=sum((Decimal(x.data.get("amount","0")) for x in posted_refunds),Decimal("0"))
    received=sum((Decimal(x.data["amount"]) for x in verified_payments),Decimal("0"))-refund_total
    pending=sum((Decimal(x.data["amount"]) for x in payments if x.data.get("status") in {"pending_verification","pending_provider"}),Decimal("0"))
    allocated=sum((sum((Decimal(a["amount"]) for a in x.data.get("allocations",[])),Decimal("0")) for x in verified_payments),Decimal("0"))
    unallocated=sum((Decimal(x.data.get("unallocated","0")) for x in verified_payments),Decimal("0"))
    published=sum(1 for x in _visible_rows(db,m,"report_card") if x.data.get("status")=="published")
    return {"learners":len(learners),"active_learners":sum(x.status=="active" for x in learners),
            "classes":len(classes),"assessments":len(assessments),"published_report_cards":published,
            "fee_charges":str(sum((Decimal(x.data["amount"]) for x in charges),Decimal("0"))),
            "fee_outstanding":str(total_due),"fee_collections":str(received),
            "fee_pending_verification":str(pending),"fee_unallocated":str(unallocated),
            "fee_allocated":str(allocated),"fee_refunds":str(refund_total)}


@router.get("/school/reconciliation")
def school_reconciliation(m=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(m,"read")
    if str(getattr(m,"role","")).lower()=="guardian":
        raise HTTPException(403,"Use the linked learner guardian portal for school information")
    charges=_visible_rows(db,m,"fee_charge"); payments=_visible_rows(db,m,"fee_payment")
    refunds=_visible_rows(db,m,"fee_refund"); adjustments=_visible_rows(db,m,"fee_adjustment")
    errors=[]; source_issues=[]; bank_issues=[]; provider_issues=[]
    charge_total=sum((Decimal(x.data["amount"]) for x in charges),Decimal("0"))
    charge_balance=sum((Decimal(x.data["balance"]) for x in charges),Decimal("0"))
    verified_payments=[x for x in payments if x.data.get("status") in {"verified","posted"}]
    pending_payments=[x for x in payments if x.data.get("status") in {"pending_verification","pending_provider"}]
    payment_gross=sum((Decimal(x.data["amount"]) for x in verified_payments),Decimal("0"))
    pending_total=sum((Decimal(x.data["amount"]) for x in pending_payments),Decimal("0"))
    unallocated=sum((Decimal(x.data["unallocated"]) for x in verified_payments),Decimal("0"))
    allocated=sum((sum((Decimal(a["amount"]) for a in x.data.get("allocations",[])),Decimal("0")) for x in verified_payments),Decimal("0"))
    posted_refunds=[x for x in refunds if x.data.get("status")=="posted"]
    refund_total=sum((Decimal(x.data["amount"]) for x in posted_refunds),Decimal("0"))
    payment_total=payment_gross-refund_total
    applied_adjustments=[x for x in adjustments if x.data.get("status")=="applied"]
    credits=sum((Decimal(x.data["amount"]) for x in applied_adjustments if x.data.get("direction")=="credit"),Decimal("0"))
    debits=sum((Decimal(x.data["amount"]) for x in applied_adjustments if x.data.get("direction")=="debit"),Decimal("0"))
    if charge_balance<0 or unallocated<0: errors.append("Negative fee balance detected")
    if allocated+unallocated!=payment_total: errors.append("Verified receipts do not reconcile to allocations plus unallocated cash")
    if allocated>charge_total: errors.append("Allocated payments exceed gross billed charges")
    expected_outstanding=charge_total-allocated
    balance_difference=charge_balance-expected_outstanding
    if balance_difference!=0: errors.append("Student receivable balances do not reconcile to charges, allocations, refunds and approved adjustments")
    for kind,rows,prefix in (("charge",charges,"SCH-FEE-CHG-"),("payment",verified_payments,"SCH-FEE-PAY-"),("refund",posted_refunds,"SCH-FEE-REF-")):
        for source in rows:
            data=source.data or {}; journal_id=data.get("journal_id")
            journal=db.query(AccountingJournal).filter_by(id=journal_id,organization_id=m.organization_id).first() if journal_id else None
            lines=db.query(AccountingJournalLine).filter_by(journal_id=journal_id,organization_id=m.organization_id).all() if journal else []
            amount=Decimal(str(data.get("posted_amount",data.get("amount","0")))).quantize(Decimal("0.01"))
            debit=sum((Decimal(x.debit) for x in lines),Decimal("0.00"))
            credit=sum((Decimal(x.credit) for x in lines),Decimal("0.00"))
            if not journal or journal.status!="posted" or journal.reference!=f"{prefix}{source.id}" or journal.branch_id!=source.branch_id or len(lines)!=2 or amount<=0 or debit!=amount or credit!=amount:
                source_issues.append({"source_type":kind,"source_id":source.id,"reason":"missing_or_unbalanced_source_journal"})
                continue
            if kind=="payment" and data.get("method") in {"bank","card"}:
                line_id=data.get("bank_statement_line_id")
                line=db.query(AccountingBankStatementLine).filter_by(id=line_id,organization_id=m.organization_id).first() if line_id else None
                statement=db.query(AccountingBankStatement).filter_by(
                    id=line.statement_id if line else -1,organization_id=m.organization_id).first()
                if (not line or line.matched_journal_line_id not in {x.id for x in lines}
                    or not statement or statement.status!="reconciled"):
                    bank_issues.append({"payment_id":source.id,
                        "reason":"bank_statement_line_not_matched_to_receipt_journal_or_statement_not_reconciled"})
            if kind=="payment" and data.get("method")=="mpesa":
                from app.core.models import MpesaPaymentIntent
                from app.core.mpesa_settlement_models import MpesaSettlementLine
                intent=db.query(MpesaPaymentIntent).filter_by(
                    id=data.get("provider_intent_id"),organization_id=m.organization_id,
                    school_fee_payment_id=source.id,status="success").first() if data.get("provider_intent_id") else None
                settlement=db.query(MpesaSettlementLine).filter_by(
                    organization_id=m.organization_id,receipt_number=intent.mpesa_receipt_number,
                    transaction_type="collection",matched_type="collection",
                    matched_id=intent.id,status="matched").first() if intent and intent.mpesa_receipt_number else None
                if not settlement:
                    provider_issues.append({"payment_id":source.id,
                        "reason":"provider_confirmed_mpesa_receipt_missing_settlement_statement_match"})
            if kind=="refund" and data.get("method")=="mpesa" and not data.get("provider_reference"):
                source_issues.append({"source_type":"refund","source_id":source.id,"reason":"missing_provider_refund_receipt"})
 
    for adjustment in applied_adjustments:
        adata=adjustment.data or {}
        journal_id=adata.get("journal_id")
        journal=db.query(AccountingJournal).filter_by(
            id=journal_id,organization_id=m.organization_id).first() if journal_id else None
        lines=db.query(AccountingJournalLine).filter_by(
            journal_id=journal_id,organization_id=m.organization_id).all() if journal else []
        amount=Decimal(str(adata.get("amount","0"))).quantize(Decimal("0.01"))
        prefix=(f"SCH-FEE-ASSIST-{adata.get('source_id')}" if adata.get("source_type") in
            {"bursary","scholarship","fee_waiver","discount"} else f"SCH-FEE-ADJ-{adjustment.id}")
        if (not journal or journal.status!="posted" or journal.reference!=prefix
            or journal.branch_id!=adjustment.branch_id or len(lines)!=2 or amount<=0
            or sum((Decimal(x.debit) for x in lines),Decimal("0.00"))!=amount
            or sum((Decimal(x.credit) for x in lines),Decimal("0.00"))!=amount):
            source_issues.append({"source_type":"fee_adjustment","source_id":adjustment.id,
                "reason":"missing_or_unbalanced_adjustment_journal"})
    if source_issues: errors.append("One or more school source records do not reconcile to posted general-ledger journals")
    if bank_issues: errors.append("One or more bank/card fee receipts are not reconciled to imported bank statement lines")
    if provider_issues: errors.append("One or more M-Pesa fee receipts are not reconciled to an imported Safaricom settlement statement")
    return {"status":"passed" if not errors else "failed","errors":errors,
        "charges":{"billed":str(charge_total),"outstanding":str(charge_balance)},
        "payments":{"verified_received":str(payment_total),"pending_verification":str(pending_total),
            "allocated":str(allocated),"unallocated":str(unallocated),"pending_receipts":len(pending_payments)},
        "adjustments":{"approved_credits":str(credits),"approved_debits":str(debits)},
        "refunds":{"posted":str(refund_total),"count":len(posted_refunds)},
        "general_ledger":{"source_issues":source_issues},
        "bank_reconciliation":{"issues":bank_issues},
        "mpesa_settlement_reconciliation":{"issues":provider_issues},
        "difference":{"receipt_allocation":str(payment_total-allocated-unallocated),
            "student_receivables":str(balance_difference)}}


# ---------------------------------------------------------------------------
# Admissions, financial assistance, refunds, bank reconciliation and exports
# ---------------------------------------------------------------------------

class AdmissionApplicationIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    date_of_birth: date
    gender: str = Field(default="", max_length=30)
    guardian_name: str = Field(min_length=2, max_length=120)
    guardian_phone: str = Field(min_length=9, max_length=20)
    guardian_email: str = Field(default="", max_length=254)
    requested_class_id: int = Field(gt=0)
    academic_year: int = Field(ge=2000, le=2200)
    branch_id: str | None = Field(default=None, max_length=100)
    notes: str = Field(default="", max_length=2000)


class AdmissionEvidenceIn(BaseModel):
    category: str = Field(pattern=r"^(birth_certificate|previous_school|guardian_id|medical|consent|other)$")
    managed_file_id: int = Field(gt=0)


class AdmissionEvidenceReviewIn(BaseModel):
    managed_file_id: int = Field(gt=0)
    decision: str = Field(pattern=r"^(verify|reject)$")
    reason: str = Field(min_length=5, max_length=500)


class AdmissionSafeguardingIn(BaseModel):
    decision: str = Field(pattern=r"^(clear|refer)$")
    reason: str = Field(min_length=10, max_length=1000)


class AdmissionDecisionIn(BaseModel):
    decision: str = Field(pattern=r"^(approve|reject|waitlist|request_information)$")
    reason: str = Field(min_length=5, max_length=1000)
    waitlist_priority: int = Field(default=100, ge=1, le=10000)


class FinancialAssistanceIn(BaseModel):
    learner_id: int = Field(gt=0)
    charge_id: int = Field(gt=0)
    kind: str = Field(pattern=r"^(bursary|scholarship|fee_waiver|discount)$")
    amount: Decimal = Field(gt=0, le=Decimal("999999999999"), decimal_places=2)
    reason: str = Field(min_length=5, max_length=1000)
    evidence_reference: str = Field(min_length=3, max_length=300)
    evidence_file_id: int = Field(gt=0)


class FeeAdjustmentIn(BaseModel):
    charge_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0, le=Decimal("999999999999"), decimal_places=2)
    direction: str = Field(pattern=r"^(credit|debit)$")
    reason: str = Field(min_length=5, max_length=1000)
    evidence_reference: str = Field(min_length=3, max_length=300)
    evidence_file_id: int = Field(gt=0)


class SchoolRefundIn(BaseModel):
    payment_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0, le=Decimal("999999999999"), decimal_places=2)
    method: str = Field(pattern=r"^(mpesa|bank|cash)$")
    reason: str = Field(min_length=5, max_length=1000)
    destination_reference: str = Field(min_length=3, max_length=160)
    evidence_file_id: int = Field(gt=0)


class SchoolRefundBankVerifyIn(BaseModel):
    statement_line_id: int = Field(gt=0)


class SchoolRefundCashVerifyIn(BaseModel):
    reason: str = Field(min_length=5,max_length=500)


class SchoolRefundPostIn(BaseModel):
    effective_date: date


class SchoolBankMatchIn(BaseModel):
    statement_line_id: int = Field(gt=0)
    payment_id: int = Field(gt=0)


def _school_financial_evidence(db: Session, m, file_id: int) -> dict:
    managed_file=db.query(ManagedFile).filter_by(id=file_id,organization_id=m.organization_id,
        deleted_at=None,is_folder=False,scan_status="clean").first()
    if not managed_file:
        raise HTTPException(404,"Private, malware-cleared financial evidence document not found")
    if managed_file.content_type not in {"application/pdf","image/jpeg","image/png"} or managed_file.size_bytes>15_000_000 or managed_file.classification not in {"confidential","restricted"}:
        raise HTTPException(422,"Financial evidence must be a private PDF/JPEG/PNG no larger than 15 MB")
    return {"evidence_file_id":managed_file.id,"evidence_filename":managed_file.name,
        "evidence_sha256":managed_file.sha256,"evidence_verified_by_storage_scan":True}


def _admission_application(db, m, application_id: int, *, lock: bool = False):
    return _get(db, m, "admission_application", application_id, for_update=lock)


@router.post("/school/admissions/applications", status_code=201)
def create_admission_application(payload: AdmissionApplicationIn,
        m=Depends(active_membership), u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m, "create")
    cls = _class(db, m, payload.requested_class_id)
    branch_id = payload.branch_id or cls.branch_id
    if branch_id != cls.branch_id or (branch_id and not can_access_branch(m, branch_id)):
        raise HTTPException(422, "Application branch must match the requested class branch")
    if payload.date_of_birth >= date.today():
        raise HTTPException(422, "Applicant date of birth must be in the past")
    duplicate = next((x for x in _rows(db,m,"admission_application")
        if x.data.get("first_name","").strip().casefold()==payload.first_name.strip().casefold()
        and x.data.get("last_name","").strip().casefold()==payload.last_name.strip().casefold()
        and x.data.get("date_of_birth")==payload.date_of_birth.isoformat()
        and x.data.get("academic_year")==payload.academic_year
        and x.data.get("status") not in {"rejected","withdrawn"}), None)
    if duplicate:
        raise HTTPException(409, "A matching active admission application already exists")
    reference = f"ADM-{m.organization_id}-{uuid.uuid4().hex[:12].upper()}"
    data = payload.model_dump(mode="json")
    data.update({"branch_id":branch_id,"application_reference":reference,"status":"submitted",
        "submitted_at":datetime.now(timezone.utc).isoformat(),"evidence":[],"review_history":[]})
    row = _create(db,m,u,"admission_application",data)
    _audit(db,m,u,"school.admission.application_submitted","admission_application",row.id,reference)
    _commit(db)
    return _data(row)


@router.get("/school/admissions/applications")
def list_admission_applications(status: str | None = None,
        m=Depends(active_membership), db: Session=Depends(get_db)):
    require_permission(m,"read")
    rows = _visible_rows(db,m,"admission_application")
    if status:
        rows = [x for x in rows if x.data.get("status")==status]
    return {"applications":[_data(x) for x in rows]}


@router.post("/school/admissions/applications/{application_id}/evidence", status_code=201)
def attach_admission_evidence(application_id: int, payload: AdmissionEvidenceIn,
        m=Depends(active_membership), u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m,"manage")
    row = _admission_application(db,m,application_id,lock=True)
    data = dict(row.data or {})
    if data.get("status") not in {"submitted","under_review","information_requested"}:
        raise HTTPException(409,"Evidence cannot be changed after an admission decision")
    managed_file=db.query(ManagedFile).filter_by(id=payload.managed_file_id,
        organization_id=m.organization_id,deleted_at=None,is_folder=False,scan_status="clean").first()
    if not managed_file:
        raise HTTPException(404,"Private, malware-cleared organization document not found")
    if managed_file.content_type not in {"application/pdf","image/jpeg","image/png"} or managed_file.size_bytes>15_000_000 or managed_file.classification not in {"confidential","restricted"}:
        raise HTTPException(422,"Admission evidence must be a PDF/JPEG/PNG no larger than 15 MB")
    evidence = data.setdefault("evidence",[])
    if any(x.get("managed_file_id")==managed_file.id for x in evidence):
        raise HTTPException(409,"This evidence document is already attached")
    evidence.append({"category":payload.category,"managed_file_id":managed_file.id,
        "filename":managed_file.name,"mime_type":managed_file.content_type,
        "size_bytes":managed_file.size_bytes,"sha256":managed_file.sha256,
        "uploaded_by":u.id,"uploaded_at":datetime.now(timezone.utc).isoformat(),
        "verification_status":"unverified"})
    data["status"]="under_review"
    row.data=data
    _audit(db,m,u,"school.admission.evidence_attached","admission_application",row.id,payload.category)
    _commit(db)
    return _data(row)


@router.post("/school/admissions/applications/{application_id}/evidence/{managed_file_id}/review")
def review_admission_evidence(application_id: int, managed_file_id: int,
        payload: AdmissionEvidenceReviewIn, m=Depends(active_membership),
        u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m,"manage")
    row=_admission_application(db,m,application_id,lock=True)
    data=dict(row.data or {})
    evidence=next((x for x in data.get("evidence",[]) if x.get("managed_file_id")==managed_file_id),None)
    if not evidence:
        raise HTTPException(404,"Admission evidence not found")
    if evidence.get("uploaded_by")==u.id:
        raise HTTPException(403,"The evidence uploader cannot verify their own document")
    if evidence.get("verification_status") in {"verified","rejected"}:
        raise HTTPException(409,"Admission evidence has already been reviewed")
    evidence.update(verification_status="verified" if payload.decision=="verify" else "rejected",
        reviewed_by=u.id,reviewed_at=datetime.now(timezone.utc).isoformat(),review_reason=payload.reason)
    row.data=data
    _audit(db,m,u,"school.admission.evidence_"+payload.decision,"admission_application",row.id,
        f"managed_file_id={managed_file_id};{payload.reason}")
    _commit(db)
    return _data(row)


@router.post("/school/admissions/applications/{application_id}/evidence/review")
def review_admission_evidence_from_body(application_id: int,
        payload: AdmissionEvidenceReviewIn, m=Depends(active_membership),
        u: User=Depends(current_user), db: Session=Depends(get_db)):
    return review_admission_evidence(application_id,payload.managed_file_id,
        AdmissionEvidenceReviewIn(managed_file_id=payload.managed_file_id,decision=payload.decision,reason=payload.reason),
        m,u,db)


@router.post("/school/admissions/applications/{application_id}/safeguarding")
def review_admission_safeguarding(application_id: int,payload: AdmissionSafeguardingIn,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    row=_admission_application(db,m,application_id,lock=True)
    data=dict(row.data or {})
    if row.created_by==u.id:
        raise HTTPException(403,"The application creator cannot clear its safeguarding review")
    if data.get("safeguarding_reviewed_by")==u.id:
        raise HTTPException(403,"Safeguarding reviewer must be independent")
    data.update(safeguarding_status="cleared" if payload.decision=="clear" else "referred",
        safeguarding_reviewed_by=u.id,safeguarding_reviewed_at=datetime.now(timezone.utc).isoformat(),
        safeguarding_reason=payload.reason)
    row.data=data
    _audit(db,m,u,"school.admission.safeguarding_"+payload.decision,"admission_application",row.id,payload.reason)
    _commit(db)
    return _data(row)


@router.post("/school/admissions/applications/{application_id}/decision")
def decide_admission_application(application_id: int, payload: AdmissionDecisionIn,
        m=Depends(active_membership), u: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(m,"manage")
    row = _admission_application(db,m,application_id,lock=True)
    data = dict(row.data or {})
    if row.created_by == u.id:
        raise HTTPException(403,"The application creator cannot decide their own application")
    if data.get("status") not in {"submitted","under_review","information_requested","waitlisted"}:
        raise HTTPException(409,"Application is not in a reviewable state")
    if payload.decision == "approve":
        required_categories={"birth_certificate","consent"}
        evidence=data.get("evidence",[])
        verified_categories={x.get("category") for x in evidence if x.get("verification_status")=="verified"}
        if not required_categories.issubset(verified_categories):
            raise HTTPException(409,"Birth certificate and guardian consent evidence must be independently verified before approval")
        if data.get("safeguarding_status")!="cleared":
            raise HTTPException(409,"Independent safeguarding review must be cleared before admission approval")
        if data.get("safeguarding_reviewed_by")==u.id or any(
            x.get("reviewed_by")==u.id for x in evidence if x.get("verification_status")=="verified"
        ):
            raise HTTPException(403,"The admission approver must be independent from evidence and safeguarding reviewers")
        cls=db.query(SchoolClass).filter_by(id=int(data["requested_class_id"]),
            organization_id=m.organization_id).with_for_update().first()
        if not cls or not can_access_branch(m,cls.branch_id):
            raise HTTPException(404,"Class not found")
        capacity = int(next((x.data.get("capacity",0) for x in _rows(db,m,"class_capacity")
            if x.data.get("class_id")==cls.id and x.data.get("academic_year")==data["academic_year"]),0) or 0)
        enrolled = db.query(SchoolLearner).filter_by(organization_id=m.organization_id,class_id=cls.id,status="active").count()
        if capacity and enrolled >= capacity:
            data.update(status="waitlisted",waitlist_priority=payload.waitlist_priority,
                waitlisted_at=datetime.now(timezone.utc).isoformat(),waitlist_reason="Class capacity reached")
            decision = "waitlist"
        else:
            data.update(status="approved",approved_by=u.id,approved_at=datetime.now(timezone.utc).isoformat())
            decision = "approve"
    elif payload.decision == "waitlist":
        data.update(status="waitlisted",waitlist_priority=payload.waitlist_priority,
            waitlisted_at=datetime.now(timezone.utc).isoformat())
        decision = "waitlist"
    elif payload.decision == "request_information":
        data.update(status="information_requested",information_requested_by=u.id)
        decision = payload.decision
    else:
        data.update(status="rejected",rejected_by=u.id,rejected_at=datetime.now(timezone.utc).isoformat())
        decision = "reject"
    data.setdefault("review_history",[]).append({"decision":decision,"reason":payload.reason,
        "actor_user_id":u.id,"at":datetime.now(timezone.utc).isoformat()})
    row.data=data
    _audit(db,m,u,"school.admission."+decision,"admission_application",row.id,payload.reason)
    _commit(db)
    return _data(row)



@router.post("/school/admissions/applications/{application_id}/enrol",status_code=201)
def enrol_approved_admission_application(application_id: int,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    application=_admission_application(db,m,application_id,lock=True)
    data=dict(application.data or {})
    if data.get("status")!="approved":
        raise HTTPException(409,"Only an approved admission application can be enrolled")
    if data.get("approved_by")==u.id:
        raise HTTPException(403,"The admission approver cannot independently enrol the applicant")
    if data.get("learner_id"):
        learner=_learner(db,m,int(data["learner_id"]))
        return {"status":"already_enrolled","learner_id":learner.id}
    cls=db.query(SchoolClass).filter_by(id=int(data["requested_class_id"]),
        organization_id=m.organization_id).with_for_update().first()
    if not cls or not can_access_branch(m,cls.branch_id):
        raise HTTPException(404,"Class not found")
    required_categories={"birth_certificate","consent"}
    verified_categories={x.get("category") for x in data.get("evidence",[]) if x.get("verification_status")=="verified"}
    if not required_categories.issubset(verified_categories) or data.get("safeguarding_status")!="cleared":
        raise HTTPException(409,"Verified admission evidence and cleared safeguarding review are required")
    capacity=int(next((x.data.get("capacity",0) for x in _rows(db,m,"class_capacity")
        if x.data.get("class_id")==cls.id and x.data.get("academic_year")==data["academic_year"]),0) or 0)
    enrolled=db.query(SchoolLearner).filter_by(organization_id=m.organization_id,class_id=cls.id,status="active").count()
    if capacity and enrolled>=capacity:
        data.update(status="waitlisted",waitlist_priority=data.get("waitlist_priority",100),
            waitlisted_at=datetime.now(timezone.utc).isoformat(),waitlist_reason="Class capacity reached")
        application.data=data
        _audit(db,m,u,"school.admission.enrol_blocked_capacity","admission_application",application.id)
        _commit(db)
        raise HTTPException(409,"Class capacity was reached; application returned to the waitlist")
    admission_number=f"ADM-{m.organization_id}-{uuid.uuid4().hex[:10].upper()}"
    dob=datetime.combine(date.fromisoformat(data["date_of_birth"]),datetime.min.time(),tzinfo=timezone.utc)
    learner=SchoolLearner(organization_id=m.organization_id,branch_id=cls.branch_id,
        class_id=cls.id,admission_number=admission_number,first_name=data["first_name"],
        last_name=data["last_name"],date_of_birth=dob,guardian_name=data["guardian_name"],
        guardian_phone=data["guardian_phone"],status="active",created_by=u.id)
    db.add(learner);db.flush()
    history=SchoolEnrollmentHistory(organization_id=m.organization_id,learner_id=learner.id,
        from_class_id=cls.id,to_class_id=cls.id,
        effective_date=datetime.combine(date.today(),datetime.min.time(),tzinfo=timezone.utc),
        change_type="admission",reason=f"Approved application {data['application_reference']}",
        changed_by=u.id)
    db.add(history)
    data.update(status="enrolled",learner_id=learner.id,enrolled_by=u.id,
        enrolled_at=datetime.now(timezone.utc).isoformat(),admission_number=admission_number)
    application.data=data
    _audit(db,m,u,"school.admission.enrolled","admission_application",application.id,
        f"learner_id={learner.id};admission_number={admission_number}")
    _commit(db)
    return {"status":"enrolled","learner_id":learner.id,"admission_number":admission_number}


@router.get("/school/admissions/waitlist")
def school_admission_waitlist(class_id: int | None = None,
        m=Depends(active_membership), db: Session=Depends(get_db)):
    require_permission(m,"read")
    rows=[x for x in _visible_rows(db,m,"admission_application") if x.data.get("status")=="waitlisted"]
    if class_id is not None:
        _class(db,m,class_id)
        rows=[x for x in rows if x.data.get("requested_class_id")==class_id]
    rows.sort(key=lambda x:(int(x.data.get("waitlist_priority",100)),x.created_at,x.id))
    return {"waitlist":[_data(x) for x in rows]}


@router.post("/school/fees/financial-assistance",status_code=201)
def request_school_financial_assistance(payload: FinancialAssistanceIn,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create")
    _learner(db,m,payload.learner_id)
    charge=_get(db,m,"fee_charge",payload.charge_id,for_update=True)
    if int(charge.data.get("learner_id",0)) != payload.learner_id:
        raise HTTPException(404,"Fee charge not found for learner")
    if payload.amount > Decimal(str(charge.data.get("balance","0"))):
        raise HTTPException(422,"Financial assistance exceeds the outstanding charge balance")
    evidence=_school_financial_evidence(db,m,payload.evidence_file_id)
    row=_create(db,m,u,"fee_assistance",{
        **payload.model_dump(mode="json"),**evidence,"amount":str(payload.amount),"status":"pending_approval"})
    _audit(db,m,u,"school.fee.assistance_requested","fee_assistance",row.id,payload.reason)
    _commit(db)
    return _data(row)


@router.post("/school/fees/financial-assistance/{assistance_id}/approve")
def approve_school_financial_assistance(assistance_id: int,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    row=_get(db,m,"fee_assistance",assistance_id,for_update=True)
    if row.created_by==u.id:
        raise HTTPException(403,"The requester cannot approve their own bursary or waiver")
    data=dict(row.data or {})
    if data.get("status")!="pending_approval":
        raise HTTPException(409,"Financial assistance is not awaiting approval")
    charge=_get(db,m,"fee_charge",int(data["charge_id"]),for_update=True)
    amount=Decimal(str(data["amount"])).quantize(Decimal("0.01"))
    balance=Decimal(str(charge.data.get("balance","0"))).quantize(Decimal("0.01"))
    gross=Decimal(str(charge.data.get("amount","0"))).quantize(Decimal("0.01"))
    if amount<=0 or amount>balance or not charge.data.get("journal_id"):
        raise HTTPException(409,"Fee balance changed or fee charge is not posted to the ledger")
    receivable_id=int(charge.data["receivable_account_id"]);revenue_id=int(charge.data["revenue_account_id"])
    journal=_accounting_make_journal(db,m,u,date.today(),f"SCH-FEE-ASSIST-{row.id}",
        f"School bursary/waiver {row.id}",[
        {"account_id":revenue_id,"description":"Bursary and fee assistance contra-revenue","debit":amount,"credit":Decimal("0.00")},
        {"account_id":receivable_id,"description":"Reduce student fee receivable","debit":Decimal("0.00"),"credit":amount},
        ],charge.branch_id)
    charge_data=dict(charge.data);charge_data["balance"]=str(balance-amount)
    charge_data["amount"]=str(gross-amount)
    charge_data["assistance_total"]=str(Decimal(str(charge_data.get("assistance_total","0")))+amount)
    charge.data=charge_data
    data.update(status="approved",approved_by=u.id,approved_at=datetime.now(timezone.utc).isoformat(),journal_id=journal.id)
    row.data=data
    adjustment=_create(db,m,u,"fee_adjustment",{"charge_id":charge.id,"learner_id":data["learner_id"],
        "amount":str(amount),"direction":"credit","reason":data["reason"],
        "source_type":data["kind"],"source_id":row.id,"journal_id":journal.id,"status":"applied"})
    data["adjustment_id"]=adjustment.id; row.data=data
    _audit(db,m,u,"school.fee.assistance_approved","fee_assistance",row.id,f"adjustment:{adjustment.id}")
    _commit(db)
    return {"assistance":_data(row),"adjustment":_data(adjustment),"charge":_data(charge)}


@router.post("/school/fees/adjustments",status_code=201)
def request_school_fee_adjustment(payload: FeeAdjustmentIn,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create")
    charge=_get(db,m,"fee_charge",payload.charge_id,for_update=True)
    amount=Decimal(str(payload.amount)).quantize(Decimal("0.01"))
    balance=Decimal(str(charge.data.get("balance","0"))).quantize(Decimal("0.01"))
    if payload.direction=="credit" and amount>balance:
        raise HTTPException(422,"Credit adjustment exceeds outstanding charge balance")
    evidence=_school_financial_evidence(db,m,payload.evidence_file_id)
    row=_create(db,m,u,"fee_adjustment",{**payload.model_dump(mode="json"),**evidence,
        "amount":str(amount),"learner_id":charge.data["learner_id"],"status":"pending_approval"})
    _audit(db,m,u,"school.fee.adjustment_requested","fee_adjustment",row.id,payload.reason)
    _commit(db)
    return _data(row)


@router.post("/school/fees/adjustments/{adjustment_id}/approve")
def approve_school_fee_adjustment(adjustment_id: int,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    row=_get(db,m,"fee_adjustment",adjustment_id,for_update=True)
    if row.created_by==u.id:
        raise HTTPException(403,"The adjustment requester cannot approve their own adjustment")
    data=dict(row.data or {})
    if data.get("status")!="pending_approval":
        raise HTTPException(409,"Adjustment is not awaiting approval")
    charge=_get(db,m,"fee_charge",int(data["charge_id"]),for_update=True)
    amount=Decimal(str(data["amount"])).quantize(Decimal("0.01"))
    balance=Decimal(str(charge.data.get("balance","0"))).quantize(Decimal("0.01"))
    gross=Decimal(str(charge.data.get("amount","0"))).quantize(Decimal("0.01"))
    if not charge.data.get("journal_id"):
        raise HTTPException(409,"Fee charge must be posted before adjustment approval")
    if data["direction"]=="credit" and amount>balance:
        raise HTTPException(409,"Credit adjustment exceeds the outstanding fee balance")
    new_balance=balance-amount if data["direction"]=="credit" else balance+amount
    new_gross=gross-amount if data["direction"]=="credit" else gross+amount
    if new_balance<0 or new_gross<0:
        raise HTTPException(409,"Adjustment would create a negative student balance")
    receivable_id=int(charge.data["receivable_account_id"]);revenue_id=int(charge.data["revenue_account_id"])
    lines=([
        {"account_id":revenue_id,"description":"School fee credit adjustment","debit":amount,"credit":Decimal("0.00")},
        {"account_id":receivable_id,"description":"Reduce student fee receivable","debit":Decimal("0.00"),"credit":amount},
    ] if data["direction"]=="credit" else [
        {"account_id":receivable_id,"description":"Increase student fee receivable","debit":amount,"credit":Decimal("0.00")},
        {"account_id":revenue_id,"description":"Additional school fee income","debit":Decimal("0.00"),"credit":amount},
    ])
    journal=_accounting_make_journal(db,m,u,date.today(),f"SCH-FEE-ADJ-{row.id}",
        f"School fee adjustment {row.id}",lines,charge.branch_id)
    charge_data=dict(charge.data);charge_data["balance"]=str(new_balance);charge_data["amount"]=str(new_gross)
    charge.data=charge_data
    data.update(status="applied",approved_by=u.id,approved_at=datetime.now(timezone.utc).isoformat(),journal_id=journal.id)
    row.data=data
    _audit(db,m,u,"school.fee.adjustment_applied","fee_adjustment",row.id)
    _commit(db)
    return {"adjustment":_data(row),"charge":_data(charge)}


@router.post("/school/fees/refunds",status_code=201)
def request_school_fee_refund(payload: SchoolRefundIn,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"create")
    payment=_get(db,m,"fee_payment",payload.payment_id,for_update=True)
    if payment.data.get("status") not in {"verified","posted"}:
        raise HTTPException(409,"Only a provider/bank/cash-verified receipt can be refunded")
    already=sum((Decimal(str(x.data.get("amount","0"))) for x in _rows(db,m,"fee_refund")
        if x.data.get("payment_id")==payment.id and x.data.get("status") not in {"rejected","cancelled"}),Decimal("0"))
    amount=Decimal(str(payload.amount)).quantize(Decimal("0.01"))
    if amount+already>Decimal(str(payment.data["amount"])):
        raise HTTPException(422,"Refunds exceed the original verified receipt")
    evidence=_school_financial_evidence(db,m,payload.evidence_file_id)
    row=_create(db,m,u,"fee_refund",{**payload.model_dump(mode="json"),**evidence,
        "learner_id":int(payment.data["learner_id"]),"branch_id":payment.branch_id,
        "amount":str(amount),"status":"pending_approval"})
    _audit(db,m,u,"school.fee.refund_requested","fee_refund",row.id,payload.reason)
    _commit(db)
    return _data(row)


@router.post("/school/fees/refunds/{refund_id}/approve")
def approve_school_fee_refund(refund_id: int,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    row=_get(db,m,"fee_refund",refund_id,for_update=True)
    if row.created_by==u.id:
        raise HTTPException(403,"The refund requester cannot approve their own refund")
    data=dict(row.data or {})
    if data.get("status")!="pending_approval":
        raise HTTPException(409,"Refund is not awaiting approval")
    payment=_get(db,m,"fee_payment",int(data["payment_id"]),for_update=True)
    if data.get("method")=="mpesa":
        data.update(status="approved_pending_provider",approved_by=u.id,
            approved_at=datetime.now(timezone.utc).isoformat(),
            provider_instruction_required=True)
    else:
        data.update(status="approved_pending_settlement",approved_by=u.id,
            approved_at=datetime.now(timezone.utc).isoformat(),
            settlement_evidence_required=True)
    row.data=data
    _audit(db,m,u,"school.fee.refund_approved","fee_refund",row.id)
    _commit(db)
    return _data(row)



@router.post("/school/fees/refunds/{refund_id}/verify-bank")
def verify_school_refund_bank(refund_id: int,payload: SchoolRefundBankVerifyIn,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    refund=_get(db,m,"fee_refund",refund_id,for_update=True)
    data=dict(refund.data or {})
    if data.get("status")!="approved_pending_settlement" or data.get("method")!="bank":
        raise HTTPException(409,"Only approved bank refunds can be bank verified")
    if refund.created_by==u.id or data.get("approved_by")==u.id:
        raise HTTPException(403,"Refund requester and approver cannot independently verify settlement")
    payment=_get(db,m,"fee_payment",int(data["payment_id"]))
    line=db.query(AccountingBankStatementLine).filter_by(id=payload.statement_line_id,
        organization_id=m.organization_id).with_for_update().first()
    if not line or line.matched_journal_line_id is not None:
        raise HTTPException(404,"Unmatched bank refund debit not found")
    statement=db.query(AccountingBankStatement).filter_by(id=line.statement_id,
        organization_id=m.organization_id).first()
    amount=Decimal(str(data["amount"])).quantize(Decimal("0.01"))
    if (not statement or statement.status not in {"draft","imported","open"}
        or line.bank_account_id!=payment.data.get("cash_account_id")
        or Decimal(str(line.amount)).quantize(Decimal("0.01"))!=-amount
        or line.reference.strip()!=str(data["destination_reference"]).strip()):
        raise HTTPException(409,"Bank debit does not match refund amount, bank account and reference")
    if statement.branch_id and statement.branch_id!=refund.branch_id:
        raise HTTPException(409,"Refund bank evidence belongs to a different branch")
    data.update(status="settlement_verified",settlement_evidence_type="bank_statement",
        statement_line_id=line.id,verified_by=u.id,verified_at=datetime.now(timezone.utc).isoformat())
    refund.data=data
    _audit(db,m,u,"school.fee.refund.bank_verified","fee_refund",refund.id,f"statement_line:{line.id}")
    _commit(db)
    return _data(refund)


@router.post("/school/fees/refunds/{refund_id}/verify-cash")
def verify_school_refund_cash(refund_id: int,payload: SchoolRefundCashVerifyIn,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    refund=_get(db,m,"fee_refund",refund_id,for_update=True)
    data=dict(refund.data or {})
    if data.get("status")!="approved_pending_settlement" or data.get("method")!="cash":
        raise HTTPException(409,"Only approved cash refunds can be cash verified")
    if refund.created_by==u.id or data.get("approved_by")==u.id:
        raise HTTPException(403,"Refund requester and approver cannot independently verify cash")
    data.update(status="settlement_verified",settlement_evidence_type="witnessed_cash",
        verified_by=u.id,verified_at=datetime.now(timezone.utc).isoformat(),
        verification_reason=payload.reason.strip())
    refund.data=data
    _audit(db,m,u,"school.fee.refund.cash_verified","fee_refund",refund.id,payload.reason)
    _commit(db)
    return _data(refund)


@router.post("/school/fees/refunds/{refund_id}/post")
def post_school_fee_refund(refund_id: int,payload: SchoolRefundPostIn,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    refund=_get(db,m,"fee_refund",refund_id,for_update=True)
    data=dict(refund.data or {})
    if data.get("status") not in {"settlement_verified","provider_confirmed_pending_ledger"}:
        raise HTTPException(409,"Refund requires verified bank/cash settlement or successful Daraja B2C callback")
    if refund.created_by==u.id or data.get("approved_by")==u.id or data.get("verified_by")==u.id:
        raise HTTPException(403,"Refund maker, approver and settlement verifier must be separate")
    payment=_get(db,m,"fee_payment",int(data["payment_id"]),for_update=True)
    if not payment.data.get("journal_id"):
        raise HTTPException(409,"Original school receipt must be posted before refund accounting")
    previous=sum((Decimal(str(x.data.get("amount","0"))) for x in _rows(db,m,"fee_refund")
        if x.data.get("payment_id")==payment.id and x.data.get("status")=="posted"),Decimal("0"))
    amount=Decimal(str(data["amount"])).quantize(Decimal("0.01"))
    if previous+amount>Decimal(str(payment.data["amount"])):
        raise HTTPException(409,"Cumulative refunds exceed original receipt")
    cash_id=int(payment.data.get("cash_account_id",0));ar_id=int(payment.data.get("receivable_account_id",0))
    accounts=_accounting_get_accounts(db,m.organization_id,{cash_id,ar_id})
    if accounts[cash_id].account_type!="asset" or accounts[ar_id].account_type!="asset":
        raise HTTPException(409,"Original cash and receivables accounts are no longer valid")
    allocations=list(payment.data.get("allocations",[]))
    prior_restored={}
    for prior in _rows(db,m,"fee_refund"):
        if prior.id==refund.id or prior.data.get("payment_id")!=payment.id or prior.data.get("status")!="posted":continue
        for item in prior.data.get("restored_allocations",[]):
            cid=int(item["charge_id"]);prior_restored[cid]=prior_restored.get(cid,Decimal("0"))+Decimal(str(item["amount"]))
    remaining=amount;restored=[]
    for allocation in allocations:
        cid=int(allocation["charge_id"])
        original=Decimal(str(allocation["amount"]))
        available=original-prior_restored.get(cid,Decimal("0"))
        take=min(remaining,available)
        if take<=0:continue
        charge=_get(db,m,"fee_charge",cid,for_update=True)
        charge_data=dict(charge.data);charge_data["balance"]=str(Decimal(str(charge_data["balance"]))+take)
        charge.data=charge_data
        restored.append({"charge_id":cid,"amount":str(take)})
        remaining-=take
        if remaining==0:break
    unallocated=Decimal(str(payment.data.get("unallocated","0"))).quantize(Decimal("0.01"))
    restored_unallocated=min(remaining,unallocated)
    remaining-=restored_unallocated
    if remaining>0:
        raise HTTPException(409,"Refund exceeds the remaining allocated and unallocated receipt balance")
    journal=_accounting_make_journal(db,m,u,payload.effective_date,
        f"SCH-FEE-REF-{refund.id}",f"School fee refund {refund.id}",[
        {"account_id":ar_id,"description":"Restore student fee receivable on refund","debit":amount,"credit":Decimal("0.00")},
        {"account_id":cash_id,"description":"School fee refund cash/bank payout","debit":Decimal("0.00"),"credit":amount},
        ],refund.branch_id)
    if data.get("statement_line_id"):
        line=db.query(AccountingBankStatementLine).filter_by(id=data["statement_line_id"],
            organization_id=m.organization_id).with_for_update().first()
        cash_line=db.query(AccountingJournalLine).filter_by(journal_id=journal.id,
            organization_id=m.organization_id,account_id=cash_id,credit=amount).first()
        if not line or line.matched_journal_line_id is not None or not cash_line:
            raise HTTPException(409,"Refund bank evidence was already reconciled or journal link is missing")
        line.matched_journal_line_id=cash_line.id;line.matched_by=u.id;line.matched_at=datetime.now(timezone.utc)
    data.update(status="posted",journal_id=journal.id,posted_by=u.id,
        posted_at=datetime.now(timezone.utc).isoformat(),restored_allocations=restored,
        restored_unallocated=str(restored_unallocated))
    refund.data=data
    pdata=dict(payment.data)
    restored_by_charge={}
    for item in restored:
        cid=int(item["charge_id"])
        restored_by_charge[cid]=restored_by_charge.get(cid,Decimal("0"))+Decimal(str(item["amount"]))
    net_allocations=[]
    for item in pdata.get("allocations",[]):
        cid=int(item["charge_id"])
        remaining_allocation=Decimal(str(item["amount"]))-restored_by_charge.get(cid,Decimal("0"))
        if remaining_allocation>0:
            net_allocations.append({**item,"amount":str(remaining_allocation)})
    pdata["allocations"]=net_allocations
    pdata["unallocated"]=str(unallocated-restored_unallocated)
    pdata["refunded_total"]=str(previous+amount)
    payment.data=pdata
    _audit(db,m,u,"school.fee.refund_posted","fee_refund",refund.id,f"journal_id={journal.id};amount={amount}")
    _commit(db)
    return {"refund":_data(refund),"journal_id":journal.id,"restored_allocations":restored}


@router.post("/school/reconciliation/bank/match")
def match_school_fee_bank_line(payload: SchoolBankMatchIn,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"manage")
    payment=_get(db,m,"fee_payment",payload.payment_id,for_update=True)
    if payment.data.get("status") not in {"verified","posted"} or not payment.data.get("journal_id"):
        raise HTTPException(409,"Only a verified and posted school receipt can be bank matched")
    line=db.query(AccountingBankStatementLine).filter_by(
        id=payload.statement_line_id,organization_id=m.organization_id).with_for_update().first()
    if not line or (line.matched_journal_line_id is not None):
        raise HTTPException(404,"Unmatched bank statement line not found")
    statement=db.query(AccountingBankStatement).filter_by(
        id=line.statement_id,organization_id=m.organization_id).first()
    if not statement or statement.status not in {"draft","imported","open"}:
        raise HTTPException(409,"Bank statement is not open for matching")
    if not can_access_branch(m,line and statement.branch_id):
        raise HTTPException(404,"Bank statement line not found")
    journal=db.query(AccountingJournal).filter_by(
        id=payment.data["journal_id"],organization_id=m.organization_id,status="posted").first()
    if not journal or journal.branch_id != payment.branch_id:
        raise HTTPException(409,"School fee journal is missing or branch-mismatched")
    journal_lines=db.query(AccountingJournalLine).filter_by(
        journal_id=journal.id,organization_id=m.organization_id).all()
    cash_account_id=int(payment.data.get("cash_account_id",0))
    cash_lines=[x for x in journal_lines if x.account_id==cash_account_id and Decimal(x.debit)>0 and Decimal(x.credit)==0]
    if len(cash_lines)!=1:
        raise HTTPException(409,"School receipt journal does not contain one unique cash debit")
    cash_line=cash_lines[0]
    expected=Decimal(str(payment.data["amount"])).quantize(Decimal("0.01"))
    if Decimal(str(line.amount)).quantize(Decimal("0.01")) != expected:
        raise HTTPException(409,"Bank statement amount does not match the school fee receipt")
    if line.bank_account_id != cash_account_id:
        raise HTTPException(409,"Bank statement account does not match the receipt cash account")
    expected_refs={str(payment.data.get("reference","")).strip(),
        str(payment.data.get("provider_reference","")).strip()}
    expected_refs.discard("")
    if not line.reference.strip() or line.reference.strip() not in expected_refs:
        raise HTTPException(409,"A non-empty exact bank reference must match the school receipt or provider reference")
    if not line.transaction_date or abs((line.transaction_date.date()-date.fromisoformat(str(payment.data["payment_date"]))).days)>7:
        raise HTTPException(409,"Bank settlement date is outside the permitted seven-day matching window")
    if statement.branch_id and statement.branch_id!=payment.branch_id:
        raise HTTPException(409,"Bank statement branch does not match the school receipt")
    line.matched_journal_line_id=cash_line.id
    line.matched_by=u.id
    line.matched_at=datetime.now(timezone.utc)
    data=dict(payment.data);data["bank_statement_line_id"]=line.id
    data["bank_matched_at"]=line.matched_at.isoformat();payment.data=data
    _audit(db,m,u,"school.fee.bank_line_matched","fee_payment",payment.id,f"statement_line:{line.id}")
    _commit(db)
    return {"status":"matched","payment":_data(payment),"statement_line_id":line.id,"journal_line_id":cash_line.id}


@router.get("/school/reconciliation/bank")
def school_bank_reconciliation(m=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(m,"read")
    if str(getattr(m,"role","")).lower()=="guardian":
        raise HTTPException(403,"Use the linked learner guardian portal for school information")
    payments=[x for x in _visible_rows(db,m,"fee_payment") if x.data.get("status") in {"verified","posted"}]
    missing_journals=[_data(x) for x in payments if not x.data.get("journal_id")]
    unbankmatched=[_data(x) for x in payments if x.data.get("journal_id") and not x.data.get("bank_statement_line_id")]
    matched=[_data(x) for x in payments if x.data.get("bank_statement_line_id")]
    statement_ids=[x.id for x in db.query(AccountingBankStatement).filter_by(
        organization_id=m.organization_id).all() if can_access_branch(m,x.branch_id)]
    lines=db.query(AccountingBankStatementLine).filter(
        AccountingBankStatementLine.organization_id==m.organization_id,
        AccountingBankStatementLine.statement_id.in_(statement_ids or {-1}),
        AccountingBankStatementLine.matched_journal_line_id.is_(None)).all()
    # Include only incoming bank credits as potential school-fee receipts.
    unmatched_lines=[{"statement_line_id":x.id,"statement_id":x.statement_id,
        "bank_account_id":x.bank_account_id,"transaction_date":x.transaction_date.isoformat(),
        "reference":x.reference,"amount":str(x.amount),"description":x.description}
        for x in lines if Decimal(str(x.amount))>0]
    statement_summaries=[]
    statement_unreconciled=0
    for statement in db.query(AccountingBankStatement).filter_by(
            organization_id=m.organization_id).order_by(AccountingBankStatement.start_date.desc()).all():
        if not can_access_branch(m,statement.branch_id):
            continue
        statement_lines=db.query(AccountingBankStatementLine).filter_by(
            organization_id=m.organization_id,statement_id=statement.id).all()
        matched_count=sum(1 for x in statement_lines if x.matched_journal_line_id is not None)
        unmatched_count=len(statement_lines)-matched_count
        if statement.status!="reconciled":
            statement_unreconciled += 1
        statement_summaries.append({
            "statement_id":statement.id,"statement_reference":statement.statement_reference,
            "bank_account_id":statement.bank_account_id,
            "start_date":statement.start_date.isoformat(),"end_date":statement.end_date.isoformat(),
            "opening_balance":str(statement.opening_balance),"closing_balance":str(statement.closing_balance),
            "line_count":len(statement_lines),"matched_lines":matched_count,
            "unmatched_lines":unmatched_count,"status":statement.status,
            "can_finalize":unmatched_count==0 and statement.status!="reconciled",
        })
    issues=len(missing_journals)+len(unbankmatched)+len(unmatched_lines)+statement_unreconciled
    return {"status":"reconciled" if issues==0 else "exceptions",
        "verified_receipts":len(payments),"matched_receipts":len(matched),
        "receipts_missing_journals":len(missing_journals),
        "posted_receipts_missing_bank_matches":len(unbankmatched),
        "unmatched_incoming_statement_lines":len(unmatched_lines),
        "unreconciled_statements":statement_unreconciled,
        "statements":statement_summaries,
        "missing_journals":missing_journals,"unmatched_receipts":unbankmatched,
        "unmatched_statement_lines":unmatched_lines,"matched":matched}


def _school_pdf(title: str, lines: list[str], db=None, organization_id=None) -> bytes:
    from app.core.pdf_branding import organization_pdf_page
    output=BytesIO()
    pdf=canvas.Canvas(output,pagesize=A4)
    width,height=A4
    y=height-55
    page_brand = organization_pdf_page(db, organization_id) if db is not None and organization_id is not None else None
    pdf.setTitle(title)
    pdf.setFont("Helvetica-Bold",16);pdf.drawString(48,y,title);y-=32
    pdf.setFont("Helvetica",10)
    for line in lines:
        text_line=str(line).encode("latin-1","replace").decode("latin-1")
        if y<55:
            if page_brand:
                page_brand(pdf, None)
            pdf.showPage();y=height-55;pdf.setFont("Helvetica",10)
        pdf.drawString(48,y,text_line[:115]);y-=17
    if page_brand:
        page_brand(pdf, None)
    pdf.save()
    return output.getvalue()


@router.get("/school/report-cards/{report_card_id}/pdf")
def school_report_card_pdf(report_card_id: int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    card=_get(db,m,"report_card",report_card_id)
    if card.data.get("status")!="published":
        raise HTTPException(409,"Only published report cards can be downloaded")
    learner=_learner(db,m,int(card.data["learner_id"]),guardian_permission="academic")
    _assert_teacher_learner_scope(db,m,u,learner)
    lines=[f"Learner: {learner.first_name} {learner.last_name}",
        f"Admission number: {learner.admission_number}",
        f"Academic year: {card.data.get('academic_year')} | Term: {card.data.get('term')}",
        f"Summary: {card.data.get('summary','')}",
        "Grades:"]
    grade_data=card.data.get("grades") or card.data.get("subjects") or {}
    if isinstance(grade_data,dict):
        for subject,grade in sorted(grade_data.items()):
            lines.append(f"{subject}: {grade}")
    elif isinstance(grade_data,list):
        for item in grade_data:
            if isinstance(item,dict):
                lines.append(f"{item.get('subject') or item.get('name') or item.get('subject_name')}: {item.get('grade') or item.get('score') or item.get('marks')}")
    lines += [f"Teacher comment: {card.data.get('teacher_comment','')}",
        f"Published at: {card.data.get('published_at','')}",
        f"Published by user ID: {card.data.get('published_by','')}"]
    content=_school_pdf("School Report Card",lines,db,m.organization_id)
    digest=hashlib.sha256(content).hexdigest()
    safe_admission_number="".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in learner.admission_number)
    return StreamingResponse(iter([content]),media_type="application/pdf",
        headers={"Content-Disposition":f'attachment; filename="report-card-{safe_admission_number}-{card.id}.pdf"',
                 "X-Document-Algorithm":"SHA-256","X-Document-Digest":digest,
                 "Cache-Control":"no-store, private"})


@router.get("/school/transcripts/{learner_id}/pdf")
def school_transcript_pdf(learner_id: int,m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    learner=_learner(db,m,learner_id,guardian_permission="academic")
    _assert_teacher_learner_scope(db,m,u,learner)
    cards=[x for x in _visible_rows(db,m,"report_card") if x.data.get("learner_id")==learner_id and x.data.get("status")=="published"]
    cards.sort(key=lambda x:(x.data.get("academic_year",0),x.data.get("term","")))
    lines=[f"Learner: {learner.first_name} {learner.last_name}",
        f"Admission number: {learner.admission_number}","Official transcript — published results only"]
    for card in cards:
        lines += [f"{card.data.get('academic_year')} / {card.data.get('term')}"]
        grade_data=card.data.get("grades") or card.data.get("subjects") or {}
        if isinstance(grade_data,dict):
            lines += [f"  {k}: {v}" for k,v in sorted(grade_data.items())]
        elif isinstance(grade_data,list):
            for item in grade_data:
                if isinstance(item,dict):
                    lines.append(f"  {item.get('subject') or item.get('name') or item.get('subject_name')}: {item.get('grade') or item.get('score') or item.get('marks')}")
        if card.data.get("summary"): lines.append(f"  Summary: {card.data['summary']}")
    if not cards: lines.append("No published results are available.")
    content=_school_pdf("Academic Transcript",lines,db,m.organization_id)
    digest=hashlib.sha256(content).hexdigest()
    safe_admission_number="".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in learner.admission_number)
    return StreamingResponse(iter([content]),media_type="application/pdf",
        headers={"Content-Disposition":f'attachment; filename="transcript-{safe_admission_number}.pdf"',
            "X-Transcript-Algorithm":"SHA-256","X-Transcript-Digest":digest,
            "Cache-Control":"no-store, private"})


@router.get("/school/notifications/{notification_id}/deliveries")
def school_guardian_notification_deliveries(notification_id: int,
        m=Depends(active_membership),u:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(m,"read")
    notification=_get(db,m,"guardian_notification",notification_id)
    # Provider receipts are held in the shared notification delivery outbox;
    # return only linked recipients and never expose callback tokens or ciphertext.
    from app.core.models import WorkflowNotificationDelivery
    recipients=set(notification.data.get("guardian_user_ids",[]))
    if str(getattr(m,"role","")).lower()=="guardian":
        if u.id not in recipients or not _guardian_has_learner_permission(
            db,m,int(notification.data.get("learner_id",0)),"communications"):
            raise HTTPException(404,"Guardian notification not found")
        recipients={u.id}
    rows=db.query(WorkflowNotificationDelivery).filter(
        WorkflowNotificationDelivery.organization_id==m.organization_id,
        WorkflowNotificationDelivery.recipient_user_id.in_(recipients or {-1}),
        WorkflowNotificationDelivery.event_key==notification.data.get("delivery_event_key",""),
    ).all()
    deliveries=[{"recipient_user_id":x.recipient_user_id,
        "channel":x.channel,"status":x.status,"provider_status":x.provider_status,
        "provider_message_id":x.provider_message_id,"attempts":x.attempts,
        "delivered_at":x.delivered_at.isoformat() if x.delivered_at else None,
        "last_error":x.last_error} for x in rows]
    statuses=[x["status"] for x in deliveries]
    if not deliveries:
        delivery_status="in_app_only"
    elif all(x=="delivered" for x in statuses):
        delivery_status="delivered"
    elif any(x=="delivered" for x in statuses):
        delivery_status="partially_delivered"
    elif any(x in {"pending","sending","accepted"} for x in statuses):
        delivery_status="pending"
    else:
        delivery_status="failed"
    return {"notification_id":notification.id,"notification_status":notification.data.get("status"),
        "delivery_status":delivery_status,"delivery_count":len(deliveries),
        "delivered_count":sum(x=="delivered" for x in statuses),
        "failed_count":sum(x in {"failed","dead_letter"} for x in statuses),
        "deliveries":deliveries}
