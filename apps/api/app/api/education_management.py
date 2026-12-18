"""University-oriented Education Management API.

The existing /school APIs remain the K-12 foundation. These routes add higher-
education master data and admissions while reusing OneCore membership, branch
scope, permissions, audit and the existing shared identity.
"""
from __future__ import annotations

import uuid
import secrets
from datetime import date, datetime, timezone
from io import StringIO
import csv
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.education_models import (
    EducationApplicant, EducationApplicantDocument, EducationDepartment, EducationProgramme, EducationStudent,
)
from app.core.education_academic_models import (
    EducationCurriculum,
    EducationLecturerAssignment,
    EducationCourseRegistration,
)
from app.core.models import AuditEvent, Branch, Membership, Organization, User
from app.core.identity_models import UserSession
from app.core.security import hash_password
from app.core.platform_commerce_models import ManagedFile
from app.api.platform_commerce import _classification_allowed, _require_file_access
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import branch_scope_ids, can_access_branch, require_permission

router = APIRouter(prefix="/api/v1/education", tags=["education-management"])

AWARD_TYPES = {"certificate", "diploma", "bachelor", "postgraduate_diploma", "masters", "doctorate", "other"}
STUDY_MODES = {"full_time", "part_time", "distance", "online", "blended"}
STUDENT_STATUSES = {"active", "deferred", "suspended", "withdrawn", "completed", "graduated"}
ADMISSION_DECISIONS = {"approve", "reject", "waitlist", "request_information"}
ADMIN_ROLES = {"org_admin", "branch_admin", "manager", "school_admin", "registrar", "university_admin"}
ADMISSION_DOCUMENT_TYPES = {
    "national_id", "passport", "academic_certificate", "transcript",
    "birth_certificate", "passport_photo", "other",
}


def _validate_admission_requirements(value: dict[str, Any] | None):
    if value is None:
        return value
    required = value.get("required_documents", [])
    if not isinstance(required, list) or any(item not in ADMISSION_DOCUMENT_TYPES for item in required):
        raise ValueError("required_documents must contain supported admission document types")
    return value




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
        "parent_department_id": row.parent_department_id, "head_user_id": row.head_user_id, "is_active": row.is_active,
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


def _applicant_document_out(row: EducationApplicantDocument, managed_file: ManagedFile | None = None) -> dict[str, Any]:
    return {
        "id": row.id, "applicant_id": row.applicant_id,
        "managed_file_id": row.managed_file_id, "document_type": row.document_type,
        "status": row.status, "uploaded_by": row.uploaded_by,
        "reviewed_by": row.reviewed_by, "review_reason": row.review_reason,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "created_at": row.created_at.isoformat(),
        "file_name": managed_file.name if managed_file else None,
        "mime_type": managed_file.content_type if managed_file else None,
        "size_bytes": managed_file.size_bytes if managed_file else None,
        "classification": managed_file.classification if managed_file else None,
        "scan_status": managed_file.scan_status if managed_file else None,
    }


def _validate_admission_evidence(db: Session, membership, applicant: EducationApplicant) -> None:
    programme = _programme(db, membership, applicant.programme_id)
    requirements = programme.admission_requirements or {}
    required = requirements.get("required_documents", [])
    if not isinstance(required, list) or any(item not in ADMISSION_DOCUMENT_TYPES for item in required):
        raise HTTPException(409, "Programme required_documents configuration must be a list of document types")
    documents = db.query(EducationApplicantDocument).filter_by(
        organization_id=membership.organization_id, applicant_id=applicant.id
    ).all()
    pending = [item for item in documents if item.status == "pending"]
    verified_documents = [item for item in documents if item.status == "verified"]
    file_ids = [item.managed_file_id for item in verified_documents]
    files = db.query(ManagedFile).filter(
        ManagedFile.organization_id == membership.organization_id,
        ManagedFile.id.in_(file_ids or [-1]),
        ManagedFile.is_folder.is_(False),
        ManagedFile.deleted_at.is_(None),
    ).all()
    safe_file_ids = {
        item.id for item in files
        if (item.scan_status or "").lower() == "clean"
        and (item.classification or "").lower() in {"internal", "confidential", "restricted"}
    }
    invalid_evidence = [item for item in verified_documents if item.managed_file_id not in safe_file_ids]
    verified_types = {item.document_type for item in verified_documents if item.managed_file_id in safe_file_ids}
    missing = sorted(set(required) - verified_types)
    if pending:
        raise HTTPException(409, "All uploaded admission documents must be reviewed before approval")
    if invalid_evidence:
        raise HTTPException(409, "Admission evidence must remain available, protected and security-scanned")
    if missing:
        raise HTTPException(409, "Required admission documents are missing or not verified: " + ", ".join(missing))


def _student_out(row: EducationStudent) -> dict[str, Any]:
    return {
        "id": row.id, "student_number": row.student_number,
        "programme_id": row.programme_id, "curriculum_id": row.curriculum_id, "department_id": row.department_id,
        "applicant_id": row.applicant_id, "user_id": row.user_id,
        "branch_id": row.branch_id, "first_name": row.first_name,
        "middle_name": row.middle_name, "last_name": row.last_name,
        "email": row.email, "phone": row.phone,
        "date_of_birth": row.date_of_birth.isoformat() if row.date_of_birth else None,
        "intake_code": row.intake_code, "admission_year": row.admission_year,
        "current_level": row.current_level, "status": row.status,
        "profile_data": row.profile_data or {},
    }


class StudentCurriculumAssignment(BaseModel):
    curriculum_id: int = Field(gt=0)


class DepartmentCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=2000)
    branch_id: str | None = Field(default=None, min_length=1, max_length=36)
    parent_department_id: int | None = Field(default=None, gt=0)
    head_user_id: int | None = Field(default=None, gt=0)


class ProgrammeCreate(BaseModel):
    @field_validator("admission_requirements")
    @classmethod
    def validate_required_documents(cls, value):
        return _validate_admission_requirements(value)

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
    @field_validator("admission_requirements")
    @classmethod
    def validate_required_documents(cls, value):
        return _validate_admission_requirements(value)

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


class ApplicantDocumentCreate(BaseModel):
    managed_file_id: int = Field(gt=0)
    document_type: str = Field(pattern=r"^(national_id|passport|academic_certificate|transcript|birth_certificate|passport_photo|other)$")


class ApplicantDocumentReview(BaseModel):
    status: str = Field(pattern=r"^(verified|rejected)$")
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
    if payload.head_user_id is not None:
        head_membership = db.query(Membership).filter_by(
            organization_id=membership.organization_id, user_id=payload.head_user_id, is_active=True
        ).first()
        if not head_membership or (head_membership.role or "").lower() not in {"department_head", "hod", "dean", "faculty_dean"} or not can_access_branch(head_membership, branch_id):
            raise HTTPException(422, "Department head must have an active OneCore membership with an approved department-head role")
    row = EducationDepartment(
        organization_id=membership.organization_id, branch_id=branch_id,
        parent_department_id=payload.parent_department_id, head_user_id=payload.head_user_id,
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
    if payload.decision == "approve":
        _validate_admission_evidence(db, membership, row)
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
    application_id: int, curriculum_id: int | None = Query(default=None, gt=0),
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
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
    curricula = db.query(EducationCurriculum).filter_by(
        organization_id=membership.organization_id,
        programme_id=programme.id,
        level=1,
        is_active=True,
    ).all()
    curricula = [row for row in curricula if row.branch_id is None or row.branch_id == applicant.branch_id]
    if curriculum_id is not None:
        curriculum = next((row for row in curricula if row.id == curriculum_id), None)
        if not curriculum:
            raise HTTPException(404, "Active curriculum for this programme and campus not found")
    elif len(curricula) == 1:
        curriculum = curricula[0]
    else:
        raise HTTPException(409, "Select a curriculum explicitly; the programme must have one unambiguous active curriculum")
    student_number = f"STU-{applicant.academic_year}-{uuid.uuid4().hex[:10].upper()}"
    student = EducationStudent(
        organization_id=membership.organization_id, branch_id=applicant.branch_id,
        programme_id=programme.id, curriculum_id=curriculum.id,
        department_id=programme.department_id,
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
           student.id, f"application_id={applicant.id};student_number={student_number};curriculum_id={curriculum.id}")
    _commit(db)
    db.refresh(student)
    return _student_out(student)


@router.put("/students/{student_id}/curriculum")
def assign_student_curriculum(
    student_id: int, payload: StudentCurriculumAssignment,
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "manage")
    if (membership.role or "").lower() not in {"org_admin", "registrar", "university_admin"}:
        raise HTTPException(403, "Only registry staff may assign a student's curriculum")
    student = db.query(EducationStudent).filter_by(
        id=student_id, organization_id=membership.organization_id
    ).first()
    if not student or not can_access_branch(membership, student.branch_id):
        raise HTTPException(404, "Student not found")
    curriculum = db.query(EducationCurriculum).filter_by(
        id=payload.curriculum_id,
        organization_id=membership.organization_id,
        programme_id=student.programme_id,
        level=student.current_level,
    ).first()
    if not curriculum or (curriculum.branch_id is not None and curriculum.branch_id != student.branch_id):
        raise HTTPException(404, "Curriculum for this student's programme and campus not found")
    if student.curriculum_id is not None and student.curriculum_id != curriculum.id:
        raise HTTPException(409, "A curriculum is already assigned; use the controlled curriculum-transfer workflow")
    student.curriculum_id = curriculum.id
    _audit(db, membership, user, "education.student.curriculum_assigned", "education_student",
           student.id, f"curriculum_id={curriculum.id}")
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


@router.get("/students/export.csv")
def export_students_csv(
    programme_id: int | None = Query(default=None, gt=0),
    status: str | None = Query(default=None, max_length=24),
    membership=Depends(active_membership),
    user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "read")
    role = (membership.role or "").lower()
    if role not in {"org_admin", "branch_admin", "school_admin", "university_admin", "registrar", "department_head", "hod", "dean", "faculty_dean", "lecturer"}:
        raise HTTPException(403, "Student list downloads are restricted to authorised academic staff")
    query = db.query(EducationStudent).filter_by(organization_id=membership.organization_id)
    if programme_id:
        _programme(db, membership, programme_id, active=False)
        query = query.filter(EducationStudent.programme_id == programme_id)
    if status:
        query = query.filter(EducationStudent.status == status)
    rows = [
        row for row in query.order_by(EducationStudent.student_number).all()
        if can_access_branch(membership, row.branch_id)
    ]
    if role in {"department_head", "hod", "dean", "faculty_dean"}:
        department_ids = {
            department.id for department in db.query(EducationDepartment).filter_by(
                organization_id=membership.organization_id,
                head_user_id=user.id,
            ).all()
        }
        rows = [row for row in rows if row.department_id in department_ids]
    if role == "lecturer":
        unit_assignments = db.query(EducationLecturerAssignment).filter_by(
            organization_id=membership.organization_id,
            lecturer_user_id=user.id,
        ).all()
        unit_ids = {assignment.unit_id for assignment in unit_assignments}
        student_ids = set()
        if unit_ids:
            for course in db.query(EducationCourseRegistration).filter(
                EducationCourseRegistration.organization_id == membership.organization_id,
                EducationCourseRegistration.unit_id.in_(unit_ids),
            ).all():
                student_ids.add(course.student_id)
        rows = [row for row in rows if row.id in student_ids]

    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "student_number", "first_name", "middle_name", "last_name",
        "email", "phone", "current_level", "status", "branch_id",
    ])
    for row in rows:
        writer.writerow([
            row.student_number, row.first_name, row.middle_name, row.last_name,
            row.email, row.phone, row.current_level, row.status, row.branch_id or "",
        ])
    _audit(db, membership, user, "education.students.exported", "education_student", 0,
           f"rows={len(rows)};role={role}")
    _commit(db)
    return StreamingResponse(
        iter([output.getvalue().encode("utf-8")]),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="education-students.csv"',
            "Cache-Control": "no-store, private",
        },
    )


@router.post("/students/upload.csv", status_code=200)
async def upload_students_csv(
    file: UploadFile = File(...),
    membership=Depends(active_membership),
    user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "create")
    role = (membership.role or "").lower()
    if role not in {"org_admin", "branch_admin", "school_admin", "university_admin", "registrar"}:
        raise HTTPException(403, "Student detail uploads are restricted to authorised registry staff")
    if (file.content_type or "").lower() not in {"text/csv", "application/vnd.ms-excel", "application/csv"}:
        raise HTTPException(422, "Upload must be a CSV file")
    content = await file.read(10 * 1024 * 1024)
    if len(content) >= 10 * 1024 * 1024:
        raise HTTPException(413, "Student CSV exceeds the 10 MB upload limit")
    try:
        reader = csv.DictReader(StringIO(content.decode("utf-8-sig")))
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "Student CSV must be UTF-8 encoded") from exc
    reader.fieldnames = [name.strip() if name else "" for name in reader.fieldnames or []]
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise HTTPException(422, "CSV headers must be unique")
    required = {"student_number", "first_name", "last_name", "email", "programme_id", "department_id"}
    if not reader.fieldnames or not required.issubset(reader.fieldnames):
        raise HTTPException(422, "CSV headers must include student_number, first_name, last_name, email, programme_id and department_id")

    created = 0
    updated = 0
    seen = set()
    for line, row in enumerate(reader, start=2):
        student_number = str(row.get("student_number", "")).strip()
        if not student_number:
            raise HTTPException(422, f"Missing student_number at CSV row {line}")
        if student_number in seen:
            raise HTTPException(422, f"Duplicate student_number at CSV row {line}")
        seen.add(student_number)
        try:
            programme_id = int(str(row.get("programme_id", "")).strip())
            department_id = int(str(row.get("department_id", "")).strip())
            current_level = int(str(row.get("current_level", "1")).strip() or "1")
        except Exception as exc:
            raise HTTPException(422, f"Invalid numeric student detail at CSV row {line}") from exc
        programme = _programme(db, membership, programme_id)
        department = _department(db, membership, department_id)
        if programme.department_id != department.id:
            raise HTTPException(422, f"Programme and department do not match at CSV row {line}")
        branch_id = str(row.get("branch_id", "")).strip() or programme.branch_id or department.branch_id
        if branch_id and not can_access_branch(membership, branch_id):
            raise HTTPException(403, f"Branch access denied at CSV row {line}")
        if (
            (programme.branch_id and branch_id != programme.branch_id)
            or (department.branch_id and branch_id != department.branch_id)
        ):
            raise HTTPException(422, f"Programme, department and branch do not match at CSV row {line}")
        _branch(db, membership, branch_id)
        status = str(row.get("status", "active")).strip().lower()
        if status not in {"active", "deferred", "suspended", "withdrawn"}:
            raise HTTPException(422, f"Invalid student status at CSV row {line}")
        existing = db.query(EducationStudent).filter_by(
            organization_id=membership.organization_id,
            student_number=student_number,
        ).with_for_update().first()
        if existing:
            if not can_access_branch(membership, existing.branch_id):
                raise HTTPException(404, f"Student not found at CSV row {line}")
            existing.first_name = str(row.get("first_name", "")).strip()
            existing.middle_name = str(row.get("middle_name", "")).strip()
            existing.last_name = str(row.get("last_name", "")).strip()
            existing.email = str(row.get("email", "")).strip().lower()
            existing.phone = str(row.get("phone", "")).strip()
            existing.programme_id = programme_id
            existing.department_id = department_id
            existing.branch_id = branch_id
            existing.current_level = current_level
            existing.status = status
            updated += 1
        else:
            existing = EducationStudent(
                organization_id=membership.organization_id,
                branch_id=branch_id,
                programme_id=programme_id,
                department_id=department_id,
                student_number=student_number,
                first_name=str(row.get("first_name", "")).strip(),
                middle_name=str(row.get("middle_name", "")).strip(),
                last_name=str(row.get("last_name", "")).strip(),
                email=str(row.get("email", "")).strip().lower(),
                phone=str(row.get("phone", "")).strip(),
                intake_code=str(row.get("intake_code", "UPLOAD")).strip()[:40] or "UPLOAD",
                admission_year=int(str(row.get("admission_year", datetime.now(timezone.utc).year)).strip()),
                current_level=current_level,
                status=status,
                profile_data={},
                created_by=user.id,
            )
            db.add(existing)
            created += 1
    _flush(db)
    _audit(db, membership, user, "education.students.uploaded", "education_student", 0,
           f"created={created};updated={updated}")
    _commit(db)
    return {"created": created, "updated": updated, "rows_processed": created + updated}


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


@router.post("/students/{student_id}/login-credentials", status_code=201)
def issue_student_login_credentials(
    student_id: int, membership=Depends(active_membership),
    user: User=Depends(current_user), db: Session=Depends(get_db),
):
    require_permission(membership, "manage")
    if (membership.role or "").lower() not in {
        "org_admin", "registrar", "university_admin",
    }:
        raise HTTPException(403, "Only authorised university registry staff can issue student credentials")
    student = db.query(EducationStudent).filter_by(
        id=student_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not student or not can_access_branch(membership, student.branch_id):
        raise HTTPException(404, "Student not found")
    if student.status != "active":
        raise HTTPException(409, "Only active students can receive portal credentials")

    account = None
    account_membership = None
    if student.user_id is not None:
        account = db.query(User).filter_by(id=student.user_id).with_for_update().first()
        account_membership = db.query(Membership).filter_by(
            user_id=student.user_id,
            organization_id=membership.organization_id,
            is_active=True,
        ).first()
        if (
            not account or not account.is_active
            or account.email.strip().casefold() != student.email.strip().casefold()
            or not account_membership
            or (account_membership.role or "").lower() != "student"
            or not can_access_branch(account_membership, student.branch_id)
        ):
            raise HTTPException(409, "The linked account is not an active student account for this institution")
    else:
        existing_account = db.query(User).filter(
            func.lower(User.email) == student.email.strip().casefold()
        ).first()
        if existing_account:
            raise HTTPException(
                409,
                "A OneCore account already uses this email. Link its active student membership before issuing credentials.",
            )
        account = User(
            email=student.email.strip().lower(),
            full_name=" ".join(
                item for item in (student.first_name, student.middle_name, student.last_name) if item
            ),
            phone=student.phone,
            password_hash="",
            is_active=True,
            platform_role="customer",
            must_change_password=True,
        )
        db.add(account)
        db.flush()
        account_membership = Membership(
            user_id=account.id,
            organization_id=membership.organization_id,
            role="student",
            branch_scope=str(student.branch_id) if student.branch_id else "*",
            is_active=True,
        )
        db.add(account_membership)
        student.user_id = account.id

    temporary_password = secrets.token_urlsafe(24)
    account.password_hash = hash_password(temporary_password)
    account.must_change_password = True
    account.auth_version = int(account.auth_version or 0) + 1
    now = datetime.now(timezone.utc)
    db.query(UserSession).filter(
        UserSession.user_id == account.id,
        UserSession.revoked_at.is_(None),
    ).update(
        {
            UserSession.revoked_at: now,
            UserSession.revoked_reason: "student_temporary_password_issued",
            UserSession.refresh_token_hash: None,
            UserSession.previous_refresh_token_hash: None,
        },
        synchronize_session=False,
    )
    _audit(
        db, membership, user, "education.student.login_credentials_issued",
        "education_student", student.id, f"user_id={account.id}",
    )
    _commit(db)
    return {
        "student_number": student.student_number,
        "institution_slug": db.query(Organization.slug).filter_by(
            id=membership.organization_id
        ).scalar(),
        "temporary_password": temporary_password,
        "must_change_password": True,
    }


@router.post("/admissions/{application_id}/documents", status_code=201)
def attach_admission_document(
    application_id: int, payload: ApplicantDocumentCreate,
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "create")
    if (membership.role or "").lower() not in ADMIN_ROLES:
        raise HTTPException(403, "Admission evidence can only be attached by authorised institutional staff")
    applicant = db.query(EducationApplicant).filter_by(
        id=application_id, organization_id=membership.organization_id
    ).first()
    if not applicant or not can_access_branch(membership, applicant.branch_id):
        raise HTTPException(404, "Admission application not found")
    _branch(db, membership, applicant.branch_id)
    managed_file = db.query(ManagedFile).filter_by(
        id=payload.managed_file_id, organization_id=membership.organization_id,
        is_folder=False,
    ).filter(ManagedFile.deleted_at.is_(None)).first()
    if not managed_file:
        raise HTTPException(404, "Document file not found in this organisation")
    if (managed_file.scan_status or "").lower() != "clean":
        raise HTTPException(409, "Document must pass the shared file security scan before it can be attached")
    _require_file_access(membership, managed_file)
    existing = db.query(EducationApplicantDocument).filter_by(
        organization_id=membership.organization_id, managed_file_id=managed_file.id,
    ).first()
    if existing:
        raise HTTPException(409, "This file is already attached to the admission application")
    row = EducationApplicantDocument(
        organization_id=membership.organization_id, branch_id=applicant.branch_id,
        applicant_id=applicant.id, managed_file_id=managed_file.id,
        document_type=payload.document_type, status="pending", uploaded_by=user.id,
    )
    db.add(row)
    _flush(db)
    _audit(db, membership, user, "education.admission.document_attached",
           "education_applicant_document", row.id, payload.document_type)
    _commit(db)
    db.refresh(row)
    return _applicant_document_out(row, managed_file)


@router.get("/admissions/{application_id}/documents")
def list_admission_documents(
    application_id: int, membership=Depends(active_membership), db: Session=Depends(get_db),
):
    require_permission(membership, "read")
    if (membership.role or "").lower() not in ADMIN_ROLES:
        raise HTTPException(403, "Admission evidence is restricted to authorised institutional staff")
    applicant = db.query(EducationApplicant).filter_by(
        id=application_id, organization_id=membership.organization_id
    ).first()
    if not applicant or not can_access_branch(membership, applicant.branch_id):
        raise HTTPException(404, "Admission application not found")
    rows = db.query(EducationApplicantDocument).filter_by(
        organization_id=membership.organization_id, applicant_id=applicant.id
    ).order_by(EducationApplicantDocument.created_at.desc()).all()
    files = {
        item.id: item for item in db.query(ManagedFile).filter(
            ManagedFile.organization_id == membership.organization_id,
            ManagedFile.id.in_([row.managed_file_id for row in rows] or [-1]),
            ManagedFile.deleted_at.is_(None),
        ).all() if _classification_allowed(membership.role, item.classification)
    }
    return [_applicant_document_out(row, files.get(row.managed_file_id)) for row in rows]


@router.get("/admission-documents")
def list_admission_documents_for_review(
    status: str | None = Query(default=None, pattern=r"^(pending|verified|rejected)$"),
    application_id: int | None = Query(default=None, gt=0),
    membership=Depends(active_membership), db: Session=Depends(get_db),
):
    require_permission(membership, "read")
    if (membership.role or "").lower() not in ADMIN_ROLES:
        raise HTTPException(403, "Admission evidence is restricted to authorised institutional staff")
    query = db.query(EducationApplicantDocument).filter_by(
        organization_id=membership.organization_id
    )
    if status:
        query = query.filter(EducationApplicantDocument.status == status)
    if application_id:
        query = query.filter(EducationApplicantDocument.applicant_id == application_id)
    rows = [row for row in query.order_by(EducationApplicantDocument.created_at.desc()).all()
            if can_access_branch(membership, row.branch_id)]
    files = {
        item.id: item for item in db.query(ManagedFile).filter(
            ManagedFile.organization_id == membership.organization_id,
            ManagedFile.id.in_([row.managed_file_id for row in rows] or [-1]),
        ).all()
    }
    return [_applicant_document_out(row, files.get(row.managed_file_id)) for row in rows]


@router.post("/admission-documents/{document_id}/review")
def review_admission_document(
    document_id: int, payload: ApplicantDocumentReview,
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "manage")
    if (membership.role or "").lower() not in ADMIN_ROLES:
        raise HTTPException(403, "Admission evidence review is restricted to authorised institutional staff")
    row = db.query(EducationApplicantDocument).filter_by(
        id=document_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Admission document not found")
    if row.uploaded_by == user.id:
        raise HTTPException(403, "The document uploader cannot review their own evidence")
    if row.status != "pending":
        raise HTTPException(409, "Only pending admission documents can be reviewed")
    managed_file = db.query(ManagedFile).filter_by(
        id=row.managed_file_id, organization_id=membership.organization_id,
        is_folder=False,
    ).filter(ManagedFile.deleted_at.is_(None)).first()
    if (
        not managed_file
        or (managed_file.scan_status or "").lower() != "clean"
        or not _classification_allowed(membership.role, managed_file.classification)
    ):
        raise HTTPException(409, "Admission evidence is no longer available or does not meet document security requirements")
    row.status = payload.status
    row.reviewed_by = user.id
    row.review_reason = payload.reason.strip()
    row.reviewed_at = _now()
    _audit(db, membership, user, f"education.admission.document.{payload.status}",
           "education_applicant_document", row.id, payload.reason)
    _commit(db)
    return _applicant_document_out(row, managed_file)
