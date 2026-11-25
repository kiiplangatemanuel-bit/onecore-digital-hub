"""Tenant-scoped HR lifecycle records for recruiting, contracts and workforce operations."""
from datetime import date, datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, JSON, String, Text, Integer
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def now():
    return datetime.now(timezone.utc)


class HRWorkforceRecord(Base):
    __tablename__ = "hr_workforce_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"), nullable=True, index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("hr_employees.id"), nullable=True, index=True)
    record_type: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(180))
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    employee_visible: Mapped[bool] = mapped_column(default=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (
        Index("ix_hr_workforce_org_type_status", "organization_id", "record_type", "status"),
        Index("ix_hr_workforce_employee_type", "employee_id", "record_type"),
    )


from decimal import Decimal
from sqlalchemy import Date, Numeric, UniqueConstraint, CheckConstraint


class HRInterview(Base):
    __tablename__ = "hr_interviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"), nullable=True, index=True)
    candidate_record_id: Mapped[int] = mapped_column(ForeignKey("hr_workforce_records.id"), index=True)
    stage: Mapped[str] = mapped_column(String(32))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    timezone_name: Mapped[str] = mapped_column(String(80))
    location: Mapped[str] = mapped_column(String(240), default="")
    meeting_url: Mapped[str] = mapped_column(String(1000), default="")
    status: Mapped[str] = mapped_column(String(24), default="scheduled", index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ck_hr_interview_positive_duration"),
        Index("ix_hr_interview_candidate_time", "organization_id", "candidate_record_id", "starts_at", "ends_at"),
        Index("ix_hr_interview_branch_time", "organization_id", "branch_id", "starts_at", "ends_at"),
    )


class HRInterviewPanelist(Base):
    __tablename__ = "hr_interview_panelists"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"), nullable=True, index=True)
    interview_id: Mapped[int] = mapped_column(ForeignKey("hr_interviews.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    invitation_status: Mapped[str] = mapped_column(String(24), default="invited")
    attendance_status: Mapped[str] = mapped_column(String(24), default="unknown")
    conflict_of_interest: Mapped[bool] = mapped_column(Boolean, default=False)
    conflict_reason: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint("interview_id", "user_id", name="uq_hr_interview_panelist"),)


class HRInterviewEvaluation(Base):
    __tablename__ = "hr_interview_evaluations"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"), nullable=True, index=True)
    interview_id: Mapped[int] = mapped_column(ForeignKey("hr_interviews.id", ondelete="CASCADE"), index=True)
    evaluator_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    overall_score: Mapped[Decimal] = mapped_column(Numeric(7, 3))
    recommendation: Mapped[str] = mapped_column(String(24))
    feedback: Mapped[str] = mapped_column(Text, default="")
    strengths: Mapped[str] = mapped_column(Text, default="")
    weaknesses: Mapped[str] = mapped_column(Text, default="")
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint("interview_id", "evaluator_user_id", name="uq_hr_interview_evaluator"),)


class HRInterviewEvaluationScore(Base):
    __tablename__ = "hr_interview_evaluation_scores"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"), nullable=True, index=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("hr_interview_evaluations.id", ondelete="CASCADE"), index=True)
    criterion_code: Mapped[str] = mapped_column(String(64))
    criterion_label: Mapped[str] = mapped_column(String(120))
    weight: Mapped[Decimal] = mapped_column(Numeric(7, 3))
    score: Mapped[Decimal] = mapped_column(Numeric(4, 2))
    evidence: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (
        UniqueConstraint("evaluation_id", "criterion_code", name="uq_hr_eval_criterion"),
        CheckConstraint("weight > 0", name="ck_hr_eval_weight_positive"),
        CheckConstraint("score >= 0 AND score <= 5", name="ck_hr_eval_score_range"),
    )


class HROnboardingTask(Base):
    __tablename__ = "hr_onboarding_tasks"
    __table_args__ = (
        UniqueConstraint("organization_id", "employee_id", "task_code", name="uq_hr_onboarding_task_employee_code"),
        Index("ix_hr_onboarding_task_org_employee_status", "organization_id", "employee_id", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"), nullable=True, index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("hr_employees.id", ondelete="CASCADE"), index=True)
    task_code: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(180))
    required: Mapped[bool] = mapped_column(default=True)
    assigned_to_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    completed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completion_note: Mapped[str] = mapped_column(Text, default="")
    evidence_reference: Mapped[str] = mapped_column(String(500), default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class HROffer(Base):
    """Typed, immutable-after-acceptance employment offer linked to one applicant record."""
    __tablename__ = "hr_job_offers"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"), nullable=True, index=True)
    candidate_record_id: Mapped[int] = mapped_column(ForeignKey("hr_workforce_records.id"), index=True)
    position: Mapped[str] = mapped_column(String(180))
    department: Mapped[str] = mapped_column(String(120))
    salary: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3))
    employment_type: Mapped[str] = mapped_column(String(24))
    valid_until: Mapped[date] = mapped_column(Date)
    benefits: Mapped[dict] = mapped_column(JSON, default=dict)
    reporting_manager_employee_id: Mapped[int | None] = mapped_column(ForeignKey("hr_employees.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="pending_acceptance", index=True)
    issued_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    accepted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acceptance_note: Mapped[str] = mapped_column(Text, default="")
    acceptance_reference: Mapped[str] = mapped_column(String(240), default="")
    contract_file_id: Mapped[int | None] = mapped_column(ForeignKey("managed_files.id", ondelete="SET NULL"), nullable=True, index=True)
    contract_sha256: Mapped[str] = mapped_column(String(64), default="")
    terms_version: Mapped[str] = mapped_column(String(64), default="")
    terms_text: Mapped[str] = mapped_column(Text, default="")
    accepted_terms_version: Mapped[str] = mapped_column(String(64), default="")
    accepted_contract_sha256: Mapped[str] = mapped_column(String(64), default="")
    decision_reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (
        CheckConstraint("salary > 0", name="ck_hr_job_offer_salary_positive"),
        CheckConstraint("employment_type IN ('permanent','fixed_term','probationary','temporary','casual')",
            name="ck_hr_job_offer_employment_type"),
        CheckConstraint("status IN ('pending_acceptance','accepted','expired','rejected','withdrawn')",
            name="ck_hr_job_offer_status"),
        Index("ix_hr_job_offer_org_candidate_status", "organization_id", "candidate_record_id", "status"),
        Index("ix_hr_job_offer_org_branch_status", "organization_id", "branch_id", "status"),
    )


class HREmployeeOnboardingDocument(Base):
    """Private, tenant/branch/employee-bound statutory onboarding evidence."""
    __tablename__ = "hr_employee_onboarding_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("hr_employees.id", ondelete="CASCADE"), index=True)
    file_id: Mapped[int] = mapped_column(ForeignKey("managed_files.id", ondelete="RESTRICT"), index=True)
    document_type: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(24), default="pending_review", index=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str] = mapped_column(String(1000), default="")
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("hr_employee_onboarding_documents.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (
        Index("ix_hr_onboarding_document_org_employee_type", "organization_id", "employee_id", "document_type"),
        Index("ix_hr_onboarding_document_org_branch_status", "organization_id", "branch_id", "status"),
    )
