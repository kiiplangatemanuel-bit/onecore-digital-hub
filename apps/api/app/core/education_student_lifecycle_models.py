"""Typed higher-education student services, clearance, graduation and transcript records."""
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base

def _now():
    return datetime.now(timezone.utc)

class EducationStudentServiceRequest(Base):
    __tablename__ = "education_student_service_requests"
    __table_args__ = (
        CheckConstraint("status IN ('submitted','assigned','in_review','awaiting_student','approved','rejected','resolved','withdrawn')", name="ck_education_service_request_status"),
        Index("ix_education_service_request_org_student", "organization_id", "student_id", "created_at"),
        Index("ix_education_service_request_org_department", "organization_id", "department_id", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("education_departments.id", ondelete="RESTRICT"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    subject: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="submitted", server_default="submitted")
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)

class EducationDepartmentalClearance(Base):
    __tablename__ = "education_departmental_clearances"
    __table_args__ = (
        UniqueConstraint("organization_id", "student_id", "department_id", "clearance_type", name="uq_education_student_department_clearance"),
        CheckConstraint("status IN ('pending','approved','rejected','waived')", name="ck_education_clearance_status"),
        CheckConstraint("clearance_type IN ('departmental','graduation')", name="ck_education_clearance_type"),
        Index("ix_education_clearance_org_status", "organization_id", "status", "clearance_type"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("education_departments.id", ondelete="RESTRICT"), nullable=False, index=True)
    clearance_type: Mapped[str] = mapped_column(String(16), nullable=False, default="departmental", server_default="departmental")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reason: Mapped[str] = mapped_column(String(1200), nullable=False, default="", server_default="")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    registry_completed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    registry_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)

class EducationFinanceClearance(Base):
    __tablename__ = "education_finance_clearances"
    __table_args__ = (UniqueConstraint("organization_id", "student_id", name="uq_education_finance_clearance_student"), CheckConstraint("status IN ('pending','cleared','rejected')", name="ck_education_finance_clearance_status"), Index("ix_education_finance_clearance_org_status", "organization_id", "status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    balance_snapshot: Mapped[Decimal] = mapped_column(Numeric(14,2), nullable=False, default=Decimal("0.00"))
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reason: Mapped[str] = mapped_column(String(1200), nullable=False, default="", server_default="")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class EducationGraduationApplication(Base):
    __tablename__ = "education_graduation_applications"
    __table_args__ = (
        UniqueConstraint("organization_id", "student_id", "academic_year_id", name="uq_education_graduation_student_year"),
        CheckConstraint("status IN ('submitted','eligibility_review','awaiting_clearance','approved','rejected','awarded')", name="ck_education_graduation_status"),
        Index("ix_education_graduation_org_status", "organization_id", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False, index=True)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("education_academic_years.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="submitted", server_default="submitted")
    eligibility_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    decision_reason: Mapped[str] = mapped_column(String(1200), nullable=False, default="", server_default="")
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    award_approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class EducationTranscript(Base):
    __tablename__ = "education_transcripts"
    __table_args__ = (
        UniqueConstraint("organization_id", "serial_number", name="uq_education_transcript_org_serial"),
        UniqueConstraint("organization_id", "student_id", "graduation_application_id", name="uq_education_transcript_student_award"),
        CheckConstraint("status IN ('issued','revoked')", name="ck_education_transcript_status"),
        Index("ix_education_transcript_org_student", "organization_id", "student_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False, index=True)
    graduation_application_id: Mapped[int] = mapped_column(ForeignKey("education_graduation_applications.id", ondelete="RESTRICT"), nullable=False)
    serial_number: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="issued", server_default="issued")
    academic_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    snapshot_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    snapshot_hmac_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    student_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    student_verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    issued_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    revoked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    revoked_reason: Mapped[str] = mapped_column(String(1200), nullable=False, default="", server_default="")
