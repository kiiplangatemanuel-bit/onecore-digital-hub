"""University-oriented Education Management API.

The existing /school APIs remain the K-12 foundation. These routes add higher-
education master data and admissions while reusing OneCore membership, branch
scope, permissions, audit and the existing shared identity.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.education_models import (
    EducationApplicant, EducationDepartment, EducationProgramme, EducationStudent,
)
from app.core.models import AuditEvent, Branch, Membership, User
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import branch_scope_ids, can_access_branch, require_permission

router = APIRouter(prefix="/api/v1/education", tags=["education-management"])

AWARD_TYPES = {"certificate", "diploma", "bachelor", "postgraduate_diploma", "masters", "doctorate", "other"}
STUDY_MODES = {"full_time", "part_time", "distance", "online", "blended"}
STUDENT_STATUSES = {"active", "deferred", "suspended", "withdrawn", "completed", "graduated"}
ADMISSION_DECISIONS = {"approve", "reject", "waitlist", "request_information"}
ADMIN_ROLES = {"org_admin", "branch_admin", "manager", "school_admin", "registrar", "university_admin"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _branch(db: Session, membership, branch_id: str | None) -> None:
    if branch_id is None:
        if branch_scope_ids(membership) is not None:
            raise HTTPException(403, "Organisation-wide education records require unrestricted branch scope")
        return
    if not can_access_branch(membership, branch_id):
        raise HTTPException(403, "Branch is outside your access scope")
    branch = db.query(Branch).filter_by(
        id=branch_id, organization_id=membership.organization_id, is_active=True
    ).first()
    if not branch:
        raise HTTPException(404, "Branch not found")


def _department(db: Session, membership, department_id: int, *, active: bool = True) -> EducationDepartment:
    row = db.query(EducationDepartment).filter_by(
        id=department_id, organization_id=membership.organization_id
    ).first()
    if not row or (active and not row.is_active) or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Department not found")
    return row


def _programme(db: Session, membership, programme_id: int, *, active: bool = True) -> EducationProgramme:
    row = db.query(EducationProgramme).filter_by(
        id=programme_id, organization_id=membership.organization_id
    ).first()
    if not row or (active and not row.is_active) or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Programme not found")
    return row


def _audit(db: Session, membership, user: User, action: str, resource_type: str, resource_id: int, detail: str = "") -> None:
    db.add(AuditEvent(
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        detail=detail[:1000],
    ))


def _flush(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A record with the same organisation-scoped identifier already exists")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A record with the same organisation-scoped identifier already exists")


def _department_out(row: EducationDepartment) -> dict[str, Any]:
    return {
        "id": row.id, "code": row.code, "name": row.name,
        "description": row.description, "branch_id": row.branch_id,
        "parent_department_id": row.parent_department_id, "is_active": row.is_active,
    }


def _programme_out(row: EducationProgramme) -> dict[str, Any]:
    return {
        "id": row.id, "code": row.code, "name": row.name,
        "department_id": row.department_id, "branch_id": row.branch_id,
        "award_type": row.award_type, "study_mode": row.study_mode,
        "duration_value": row.duration_value, "duration_unit": row.duration_unit,
        "total_credits": str(row.total_credits) if row.total_credits is not None else None,
        "admission_requirements": row.admission_requirements or {},
        "is_active": row.is_active,
    }


def _applicant_out(row: EducationApplicant) -> dict[str, Any]:
    return {
        "id": row.id, "application_number": row.application_number,
        "programme_id": row.programme_id, "branch_id": row.branch_id,
        "first_name": row.first_name, "middle_name": row.middle_name,
        "last_name": row.last_name, "email": row.email, "phone": row.phone,
        "date_of_birth": row.date_of_birth.isoformat() if row.date_of_birth else None,
        "nationality": row.nationality, "intake_code": row.intake_code,
        "academic_year": row.academic_year, "study_mode": row.study_mode,
        "status": row.status, "decision_reason": row.decision_reason,
        "created_at": row.created_at.isoformat(),
    }


def _student_out(row: EducationStudent) -> dict[str, Any]:
    return {
        "id": row.id, "student_number": row.student_number,
        "programme_id": row.programme_id, "department_id": row.department_id,
        "applicant_id": row.applicant_id, "user_id": row.user_id,
        "branch_id": row.branch_id, "first_name": row.first_name,
        "middle_name": row.middle_name, "last_name": row.last_name,
        "email": row.email, "phone": row.phone,
        "date_of_birth": row.date_of_birth.isoformat() if row.date_of_birth else None,
        "intake_code": row.intake_code, "admission_year": row.admission_year,
        "current_level": row.current_level, "status": row.status,
        "profile_data": row.profile_data or {},
    }


class DepartmentCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=2000)
    branch_id: str | None = Field(default=None, min_length=1, max_length=36)
    parent_department_id: int | None = Field(default=None, gt=0)


class ProgrammeCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9._/-]+$")
    name: str = Field(min_length=2, max_length=220)
    department_id: int = Field(gt=0)
    branch_id: str | None = Field(default=None, min_length=1, max_length=36)
    award_type: str = Field(pattern=r"^(certificate|diploma|bachelor|postgraduate_diploma|masters|doctorate|other)$")
    study_mode: str = Field(default="full_time", pattern=r"^(full_time|part_time|distance|online|blended)$")
    duration_value: int = Field(default=4, ge=1, le=30)
    duration_unit: str = Field(default="years", pattern=r"^(years|semesters|terms)$")
    total_credits: Decimal | None = Field(default=None, gt=0, le=Decimal("999999.99"))
    admission_requirements: dict[str, Any] = Field(default_factory=dict)


class ProgrammeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=220)
    award_type: str | None = Field(default=None, pattern=r"^(certificate|diploma|bachelor|postgraduate_diploma|masters|doctorate|other)$")
    study_mode: str | None = Field(default=None, pattern=r"^(full_time|part_time|distance|online|blended)$")
    duration_value: int | None = Field(default=None, ge=1, le=30)
    duration_unit: str | None = Field(default=None, pattern=r"^(years|semesters|terms)$")
    total_credits: Decimal | None = Field(default=None, gt=0, le=Decimal("999999.99"))
    admission_requirements: dict[str, Any] | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def has_changes(self):
        if not self.model_fields_set:
            raise ValueError("At least one programme field must be supplied")
        return self


class AdmissionCreate(BaseModel):
    programme_id: int = Field(gt=0)
    branch_id: str | None = Field(default=None, min_length=1, max_length=36)
    first_name: str = Field(min_length=1, max_length=100)
    middle_name: str = Field(default="", max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    phone: str = Field(default="", max_length=32)
    date_of_birth: date | None = None
    nationality: str = Field(default="", max_length=80)
    intake_code: str = Field(min_length=2, max_length=40)
    academic_year: int = Field(ge=2000, le=2200)
    study_mode: str = Field(default="full_time", pattern=r"^(full_time|part_time|distance|online|blended)$")

    @model_validator(mode="after")
    def validate_birth_date(self):
        if self.date_of_birth and self.date_of_birth >= date.today():
            raise ValueError("Date of birth must be in the past")
        return self


class AdmissionDecision(BaseModel):
    decision: str = Field(pattern=r"^(approve|reject|waitlist|request_information)$")
    reason: str = Field(min_length=3, max_length=1200)


class StudentLinkAccount(BaseModel):
    user_id: int = Field(gt=0)


class StudentUpdate(BaseModel):
    phone: str | None = Field(default=None, max_length=32)
    current_level: int | None = Field(default=None, ge=1, le=30)
    status: str | None = Field(default=None, pattern=r"^(active|deferred|suspended|withdrawn)$")
    profile_data: dict[str, Any] | None = None

    @model_validator(mode="after")
    def has_changes(self):
        if not self.model_fields_set:
            raise ValueError("At least one student field must be supplied")
        return self


@router.get("/departments")
def list_departments(
    include_inactive: bool = Query(default=False),
    membership=Depends(active_membership), db: Session = Depends(get_db),
):
    require_permission(membership, "read")
    query = db.query(EducationDepartment).filter_by(organization_id=membership.organization_id)
    if not include_inactive:
        query = query.filter(EducationDepartment.is_active.is_(True))
    return [_department_out(x) for x in query.order_by(EducationDepartment.code).all()
            if can_access_branch(membership, x.branch_id)]


@router.post("/departments", status_code=201)
def create_department(
    payload: DepartmentCreate, membership=Depends(active_membership),
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    require_permission(membership, "manage")
    branch_id = payload.branch_id
    if payload.parent_department_id:
        parent = _department(db, membership, payload.parent_department_id)
        branch_id = branch_id or parent.branch_id
        if parent.branch_id and branch_id != parent.branch_id:
            raise HTTPException(422, "A child department must use its parent department's branch")
    _branch(db, membership, branch_id)
    row = EducationDepartment(
        organization_id=membership.organization_id, branch_id=branch_id,
        parent_department_id=payload.parent_department_id,
        code=payload.code.strip().upper(), name=payload.name.strip(),
        description=payload.description.strip(), created_by=user.id,
    )
    db.add(row)
    _flush(db)
    _audit(db, membership, user, "education.department.created", "education_department", row.id, row.code)
    _commit(db)
    db.refresh(row)
    return _department_out(row)


@router.get("/programmes")
def list_programmes(
    department_id: int | None = Query(default=None, gt=0),
    include_inactive: bool = Query(default=False),
    membership=Depends(active_membership), db: Session = Depends(get_db),
):
    require_permission(membership, "read")
    query = db.query(EducationProgramme).filter_by(organization_id=membership.organization_id)
    if department_id is not None:
        _department(db, membership, department_id, active=False)
        query = query.filter(EducationProgramme.department_id == department_id)
    if not include_inactive:
        query = query.filter(EducationProgramme.is_active.is_(True))
    return [_programme_out(x) for x in query.order_by(EducationProgramme.code).all()
            if can_access_branch(membership, x.branch_id)]


@router.post("/programmes", status_code=201)
def create_programme(
    payload: ProgrammeCreate, membership=Depends(active_membership),
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    require_permission(membership, "manage")
    department = _department(db, membership, payload.department_id)
    branch_id = payload.branch_id or department.branch_id
    _branch(db, membership, branch_id)
    if department.branch_id and branch_id != department.branch_id:
        raise HTTPException(422, "Programme branch must match its department branch")
    row = EducationProgramme(
        organization_id=membership.organization_id, branch_id=branch_id,
        department_id=department.id, code=payload.code.strip().upper(),
        name=payload.name.strip(), award_type=payload.award_type,
        study_mode=payload.study_mode, duration_value=payload.duration_value,
        duration_unit=payload.duration_unit, total_credits=payload.total_credits,
        admission_requirements=payload.admission_requirements, created_by=user.id,
    )
    db.add(row)
    _flush(db)
    _audit(db, membership, user, "education.programme.created", "education_programme", row.id, row.code)
    _commit(db)
    db.refresh(row)
    return _programme_out(row)


@router.patch("/programmes/{programme_id}")
def update_programme(
    programme_id: int, payload: ProgrammeUpdate,
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "manage")
    row = _programme(db, membership, programme_id, active=False)
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(row, key, value)
    _audit(db, membership, user, "education.programme.updated", "education_programme", row.id,
           ",".join(sorted(changes)))
    _commit(db)
    db.refresh(row)
    return _programme_out(row)


@router.get("/admissions")
def list_admissions(
    status: str | None = Query(default=None, max_length=32),
    programme_id: int | None = Query(default=None, gt=0),
    membership=Depends(active_membership), db: Session=Depends(get_db),
):
    require_permission(membership, "read")
    if (membership.role or "").lower() not in ADMIN_ROLES:
        raise HTTPException(403, "Admissions records are restricted to authorised institutional staff")
    query = db.query(EducationApplicant).filter_by(organization_id=membership.organization_id)
    if status:
        query = query.filter(EducationApplicant.status == status)
    if programme_id:
        _programme(db, membership, programme_id, active=False)
        query = query.filter(EducationApplicant.programme_id == programme_id)
    return [_applicant_out(x) for x in query.order_by(EducationApplicant.created_at.desc()).all()
            if can_access_branch(membership, x.branch_id)]


@router.post("/admissions", status_code=201)
def create_admission(
    payload: AdmissionCreate, membership=Depends(active_membership),
    user: User=Depends(current_user), db: Session=Depends(get_db),
):
    require_permission(membership, "create")
    if (membership.role or "").lower() not in ADMIN_ROLES:
        raise HTTPException(403, "Admissions creation is restricted to authorised institutional staff")
    programme = _programme(db, membership, payload.programme_id)
    if payload.study_mode != programme.study_mode:
        raise HTTPException(422, "Application study mode must match the selected programme")
    duplicate = db.query(EducationApplicant).filter(
        EducationApplicant.organization_id == membership.organization_id,
        EducationApplicant.programme_id == programme.id,
        EducationApplicant.email == str(payload.email).strip().lower(),
        EducationApplicant.intake_code == payload.intake_code.strip().upper(),
        EducationApplicant.academic_year == payload.academic_year,
        EducationApplicant.status.notin_(["rejected", "withdrawn"]),
    ).first()
    if duplicate:
        raise HTTPException(409, "An active application already exists for this email, programme and intake")
    branch_id = payload.branch_id or programme.branch_id
    _branch(db, membership, branch_id)
    if programme.branch_id and branch_id != programme.branch_id:
        raise HTTPException(422, "Application branch must match the selected programme branch")
    application_number = f"APP-{payload.academic_year}-{uuid.uuid4().hex[:10].upper()}"
    row = EducationApplicant(
        organization_id=membership.organization_id, branch_id=branch_id,
        programme_id=programme.id, application_number=application_number,
        first_name=payload.first_name.strip(), middle_name=payload.middle_name.strip(),
        last_name=payload.last_name.strip(), email=str(payload.email).strip().lower(),
        phone=payload.phone.strip(), date_of_birth=payload.date_of_birth,
        nationality=payload.nationality.strip(), intake_code=payload.intake_code.strip().upper(),
        academic_year=payload.academic_year, study_mode=payload.study_mode,
        status="submitted", submitted_at=_now(), created_by=user.id,
    )
    db.add(row)
    _flush(db)
    _audit(db, membership, user, "education.admission.submitted", "education_applicant", row.id,
           application_number)
    _commit(db)
    db.refresh(row)
    return _applicant_out(row)


@router.post("/admissions/{application_id}/decision")
def decide_admission(
    application_id: int, payload: AdmissionDecision,
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "manage")
    row = db.query(EducationApplicant).filter_by(
        id=application_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Admission application not found")
    if row.created_by == user.id:
        raise HTTPException(403, "The application creator cannot decide their own application")
    if row.status not in {"submitted", "under_review", "information_requested", "waitlisted"}:
        raise HTTPException(409, "Application is not in a reviewable state")
    row.status = {
        "approve": "approved", "reject": "rejected",
        "waitlist": "waitlisted", "request_information": "information_requested",
    }[payload.decision]
    row.decision_reason = payload.reason.strip()
    row.reviewed_by = user.id
    row.decided_at = _now()
    _audit(db, membership, user, f"education.admission.{payload.decision}",
           "education_applicant", row.id, payload.reason)
    _commit(db)
    db.refresh(row)
    return _applicant_out(row)


@router.post("/admissions/{application_id}/enrol", status_code=201)
def enrol_admitted_applicant(
    application_id: int, membership=Depends(active_membership),
    user: User=Depends(current_user), db: Session=Depends(get_db),
):
    require_permission(membership, "manage")
    applicant = db.query(EducationApplicant).filter_by(
        id=application_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not applicant or not can_access_branch(membership, applicant.branch_id):
        raise HTTPException(404, "Admission application not found")
    existing = db.query(EducationStudent).filter_by(
        organization_id=membership.organization_id, applicant_id=applicant.id
    ).first()
    if existing:
        return _student_out(existing)
    if applicant.status != "approved":
        raise HTTPException(409, "Only an approved applicant can be enrolled")
    programme = _programme(db, membership, applicant.programme_id)
    student_number = f"STU-{applicant.academic_year}-{uuid.uuid4().hex[:10].upper()}"
    student = EducationStudent(
        organization_id=membership.organization_id, branch_id=applicant.branch_id,
        programme_id=programme.id, department_id=programme.department_id,
        applicant_id=applicant.id, student_number=student_number,
        first_name=applicant.first_name, middle_name=applicant.middle_name,
        last_name=applicant.last_name, email=applicant.email, phone=applicant.phone,
        date_of_birth=applicant.date_of_birth, intake_code=applicant.intake_code,
        admission_year=applicant.academic_year, current_level=1, status="active",
        created_by=user.id,
    )
    db.add(student)
    _flush(db)
    applicant.status = "enrolled"
    _audit(db, membership, user, "education.student.enrolled", "education_student",
           student.id, f"application_id={applicant.id};student_number={student_number}")
    _commit(db)
    db.refresh(student)
    return _student_out(student)


@router.get("/students")
def list_students(
    programme_id: int | None = Query(default=None, gt=0),
    status: str | None = Query(default=None, max_length=24),
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "read")
    query = db.query(EducationStudent).filter_by(organization_id=membership.organization_id)
    role = (membership.role or "").lower()
    if role == "student":
        query = query.filter(EducationStudent.user_id == user.id)
    else:
        if role not in ADMIN_ROLES:
            raise HTTPException(403, "Student records are restricted to authorised institutional staff")
        if programme_id:
            _programme(db, membership, programme_id, active=False)
            query = query.filter(EducationStudent.programme_id == programme_id)
        if status:
            query = query.filter(EducationStudent.status == status)
    return [_student_out(x) for x in query.order_by(EducationStudent.student_number).all()
            if can_access_branch(membership, x.branch_id)]


@router.get("/students/me")
def get_my_student_profile(
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "read")
    row = db.query(EducationStudent).filter_by(
        organization_id=membership.organization_id, user_id=user.id
    ).first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "No student profile is linked to this OneCore account")
    return _student_out(row)


@router.get("/students/{student_id}")
def get_student(
    student_id: int, membership=Depends(active_membership),
    user: User=Depends(current_user), db: Session=Depends(get_db),
):
    require_permission(membership, "read")
    row = db.query(EducationStudent).filter_by(
        id=student_id, organization_id=membership.organization_id
    ).first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Student not found")
    role = (membership.role or "").lower()
    if role == "student" and row.user_id != user.id:
        raise HTTPException(404, "Student not found")
    if role != "student" and role not in ADMIN_ROLES:
        raise HTTPException(403, "Student records are restricted to authorised institutional staff")
    return _student_out(row)


@router.patch("/students/{student_id}")
def update_student(
    student_id: int, payload: StudentUpdate,
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "update")
    if (membership.role or "").lower() not in {"org_admin", "branch_admin", "school_admin", "registrar", "university_admin"}:
        raise HTTPException(403, "Student profile changes are restricted to authorised registry staff")
    row = db.query(EducationStudent).filter_by(
        id=student_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Student not found")
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(row, key, value)
    _audit(db, membership, user, "education.student.updated", "education_student",
           row.id, ",".join(sorted(changes)))
    _commit(db)
    db.refresh(row)
    return _student_out(row)


@router.post("/students/{student_id}/link-account")
def link_student_account(
    student_id: int, payload: StudentLinkAccount,
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "manage")
    student = db.query(EducationStudent).filter_by(
        id=student_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not student or not can_access_branch(membership, student.branch_id):
        raise HTTPException(404, "Student not found")
    account = db.query(User).filter_by(id=payload.user_id, is_active=True).first()
    account_membership = db.query(Membership).filter_by(
        user_id=payload.user_id, organization_id=membership.organization_id, is_active=True
    ).first()
    if not account or not account_membership or (account_membership.role or "").lower() != "student":
        raise HTTPException(422, "The account must already have an active student membership in this organisation")
    if not can_access_branch(account_membership, student.branch_id):
        raise HTTPException(403, "The student account membership is not authorised for this campus/branch")
    if account.email.strip().casefold() != student.email.strip().casefold():
        raise HTTPException(422, "The OneCore account email must match the student record email")
    if student.user_id and student.user_id != account.id:
        raise HTTPException(409, "A different OneCore account is already linked to this student")
    duplicate = db.query(EducationStudent).filter(
        EducationStudent.organization_id == membership.organization_id,
        EducationStudent.user_id == account.id,
        EducationStudent.id != student.id,
    ).first()
    if duplicate:
        raise HTTPException(409, "The OneCore account is already linked to another student")
    student.user_id = account.id
    _audit(db, membership, user, "education.student.account_linked", "education_student",
           student.id, f"user_id={account.id}")
    _commit(db)
    return _student_out(student)
