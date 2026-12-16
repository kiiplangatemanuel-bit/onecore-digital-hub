"""Tenant-scoped university examination lifecycle records."""
from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base

def _now():
    return datetime.now(timezone.utc)

class EducationExam(Base):
    __tablename__ = "education_exams"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_education_exam_org_code"),
        CheckConstraint("status IN ('draft','registration_open','registration_closed','in_progress','marking','moderation','published','cancelled')", name="ck_education_exam_status"),
        CheckConstraint("minimum_attendance_percent >= 0 AND minimum_attendance_percent <= 100", name="ck_education_exam_attendance"),
        Index("ix_education_exam_org_semester_unit", "organization_id", "semester_id", "unit_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("education_semesters.id", ondelete="RESTRICT"), nullable=False, index=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("education_units.id", ondelete="RESTRICT"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(48), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    exam_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    registration_opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    registration_closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    minimum_attendance_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=75, server_default="75")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft", server_default="draft")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    published_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)

class EducationExamRegistration(Base):
    __tablename__ = "education_exam_registrations"
    __table_args__ = (
        UniqueConstraint("organization_id", "exam_id", "student_id", name="uq_education_exam_candidate"),
        CheckConstraint("status IN ('eligible','ineligible','approved_override','withdrawn')", name="ck_education_exam_registration_status"),
        CheckConstraint("attendance_percent >= 0 AND attendance_percent <= 100", name="ck_education_exam_registration_attendance"),
        Index("ix_education_exam_registration_org_exam_status", "organization_id", "exam_id", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("education_exams.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    eligibility_reason: Mapped[str] = mapped_column(String(1200), nullable=False, default="", server_default="")
    attendance_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    override_reason: Mapped[str] = mapped_column(String(1200), nullable=False, default="", server_default="")
    registered_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)

class EducationAssessment(Base):
    __tablename__ = "education_assessments"
    __table_args__ = (
        UniqueConstraint("organization_id", "exam_id", "code", name="uq_education_assessment_code"),
        CheckConstraint("maximum_score > 0", name="ck_education_assessment_max_score"),
        CheckConstraint("weight_percent > 0 AND weight_percent <= 100", name="ck_education_assessment_weight"),
        CheckConstraint("status IN ('draft','open','marking_closed','moderation','approved')", name="ck_education_assessment_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("education_exams.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    maximum_score: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False)
    weight_percent: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft", server_default="draft")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)

class EducationAssessmentMark(Base):
    __tablename__ = "education_assessment_marks"
    __table_args__ = (
        UniqueConstraint("organization_id", "assessment_id", "student_id", name="uq_education_assessment_student_mark"),
        CheckConstraint("score >= 0", name="ck_education_assessment_mark_nonnegative"),
        CheckConstraint("moderation_status IN ('pending','approved','rejected')", name="ck_education_assessment_moderation"),
        Index("ix_education_assessment_mark_org_status", "organization_id", "moderation_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("education_assessments.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False, index=True)
    score: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False)
    feedback: Mapped[str] = mapped_column(String(1200), nullable=False, default="", server_default="")
    moderation_status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    moderation_reason: Mapped[str] = mapped_column(String(1200), nullable=False, default="", server_default="")
    marked_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    moderated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    marked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    moderated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class EducationPublishedResult(Base):
    __tablename__ = "education_published_results"
    __table_args__ = (
        UniqueConstraint("organization_id", "exam_id", "student_id", name="uq_education_published_exam_result"),
        CheckConstraint("total_score >= 0 AND total_score <= 100", name="ck_education_published_result_score"),
        CheckConstraint("status IN ('published','withheld','superseded')", name="ck_education_published_result_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("education_exams.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False, index=True)
    total_score: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    grade: Mapped[str] = mapped_column(String(8), nullable=False)
    remarks: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="published", server_default="published")
    published_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
