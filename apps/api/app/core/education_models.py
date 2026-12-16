"""Higher-education domain models for OneCore Education Management.

These entities complement (and do not replace) the existing K-12 School* models.
Identity remains in users/memberships; finance, documents, workflow and audit remain
shared OneCore services.
"""
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer,
    JSON, Numeric, String, UniqueConstraint, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.platform_commerce_models import ManagedFile  # noqa: F401 - register shared document table


def _now() -> datetime:
    return datetime.now(timezone.utc)


class EducationDepartment(Base):
    __tablename__ = "education_departments"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_education_department_org_code"),
        Index("ix_education_department_org_active", "organization_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    parent_department_id: Mapped[int | None] = mapped_column(ForeignKey("education_departments.id", ondelete="SET NULL"), nullable=True, index=True)
    head_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(String(2000), nullable=False, default="", server_default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)


class EducationProgramme(Base):
    __tablename__ = "education_programmes"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_education_programme_org_code"),
        CheckConstraint("award_type IN ('certificate','diploma','bachelor','postgraduate_diploma','masters','doctorate','other')", name="ck_education_programme_award_type"),
        CheckConstraint("study_mode IN ('full_time','part_time','distance','online','blended')", name="ck_education_programme_study_mode"),
        CheckConstraint("duration_value > 0", name="ck_education_programme_duration_positive"),
        CheckConstraint("duration_unit IN ('years','semesters','terms')", name="ck_education_programme_duration_unit"),
        Index("ix_education_programme_org_department", "organization_id", "department_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("education_departments.id", ondelete="RESTRICT"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(220), nullable=False)
    award_type: Mapped[str] = mapped_column(String(32), nullable=False)
    study_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="full_time", server_default="full_time")
    duration_value: Mapped[int] = mapped_column(Integer, nullable=False, default=4, server_default="4")
    duration_unit: Mapped[str] = mapped_column(String(16), nullable=False, default="years", server_default="years")
    total_credits: Mapped[Decimal | None] = mapped_column(Numeric(9, 2), nullable=True)
    admission_requirements: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default=text("'{}'"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)


class EducationApplicant(Base):
    __tablename__ = "education_applicants"
    __table_args__ = (
        UniqueConstraint("organization_id", "application_number", name="uq_education_applicant_org_number"),
        CheckConstraint("status IN ('draft','submitted','under_review','information_requested','approved','rejected','waitlisted','withdrawn','enrolled')", name="ck_education_applicant_status"),
        Index("ix_education_applicant_org_programme_status", "organization_id", "programme_id", "status"),
        Index("ix_education_applicant_org_email", "organization_id", "email"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    programme_id: Mapped[int] = mapped_column(ForeignKey("education_programmes.id", ondelete="RESTRICT"), nullable=False, index=True)
    application_number: Mapped[str] = mapped_column(String(48), nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    middle_name: Mapped[str] = mapped_column(String(100), nullable=False, default="", server_default="")
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False, default="", server_default="")
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    nationality: Mapped[str] = mapped_column(String(80), nullable=False, default="", server_default="")
    intake_code: Mapped[str] = mapped_column(String(40), nullable=False)
    academic_year: Mapped[int] = mapped_column(Integer, nullable=False)
    study_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="full_time", server_default="full_time")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft", server_default="draft")
    application_data: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default=text("'{}'"))
    decision_reason: Mapped[str] = mapped_column(String(1200), nullable=False, default="", server_default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)


class EducationStudent(Base):
    __tablename__ = "education_students"
    __table_args__ = (
        UniqueConstraint("organization_id", "student_number", name="uq_education_student_org_number"),
        UniqueConstraint("organization_id", "user_id", name="uq_education_student_org_user"),
        UniqueConstraint("organization_id", "applicant_id", name="uq_education_student_org_applicant"),
        CheckConstraint("status IN ('active','deferred','suspended','withdrawn','completed','graduated')", name="ck_education_student_status"),
        CheckConstraint("current_level >= 1", name="ck_education_student_level_positive"),
        Index("ix_education_student_org_programme_status", "organization_id", "programme_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    programme_id: Mapped[int] = mapped_column(ForeignKey("education_programmes.id", ondelete="RESTRICT"), nullable=False, index=True)
    curriculum_id: Mapped[int | None] = mapped_column(ForeignKey("education_curricula.id", ondelete="RESTRICT"), nullable=True, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("education_departments.id", ondelete="RESTRICT"), nullable=False, index=True)
    applicant_id: Mapped[int | None] = mapped_column(ForeignKey("education_applicants.id", ondelete="RESTRICT"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    student_number: Mapped[str] = mapped_column(String(48), nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    middle_name: Mapped[str] = mapped_column(String(100), nullable=False, default="", server_default="")
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False, default="", server_default="")
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    intake_code: Mapped[str] = mapped_column(String(40), nullable=False)
    admission_year: Mapped[int] = mapped_column(Integer, nullable=False)
    current_level: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active", server_default="active")
    profile_data: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default=text("'{}'"))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)


class EducationApplicantDocument(Base):
    __tablename__ = "education_applicant_documents"
    __table_args__ = (
        UniqueConstraint("organization_id", "managed_file_id", name="uq_education_applicant_document_file"),
        CheckConstraint(
            "document_type IN ('national_id','passport','academic_certificate','transcript','birth_certificate','passport_photo','other')",
            name="ck_education_applicant_document_type",
        ),
        CheckConstraint("status IN ('pending','verified','rejected')", name="ck_education_applicant_document_status"),
        Index("ix_education_applicant_document_org_applicant_status", "organization_id", "applicant_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("education_applicants.id", ondelete="CASCADE"), nullable=False, index=True)
    managed_file_id: Mapped[int] = mapped_column(ForeignKey("managed_files.id", ondelete="RESTRICT"), nullable=False, index=True)
    document_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    review_reason: Mapped[str] = mapped_column(String(1200), nullable=False, default="", server_default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
