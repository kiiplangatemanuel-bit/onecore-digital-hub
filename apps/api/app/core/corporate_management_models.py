"""Internal OneCore corporate operations; deliberately separate from tenant CRM."""
from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base

def _now():
    return datetime.now(timezone.utc)

class CorporateStaff(Base):
    __tablename__ = "corporate_staff"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    team: Mapped[str] = mapped_column(String(32), default="sales")
    job_title: Mapped[str] = mapped_column(String(120), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (UniqueConstraint("user_id", name="uq_corporate_staff_user_id"),)

class CorporateLead(Base):
    __tablename__ = "corporate_leads"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_name: Mapped[str] = mapped_column(String(200))
    contact_name: Mapped[str] = mapped_column(String(180))
    email: Mapped[str] = mapped_column(String(320), index=True)
    phone: Mapped[str] = mapped_column(String(40), default="")
    service_interest: Mapped[str] = mapped_column(String(160), default="")
    source: Mapped[str] = mapped_column(String(40), default="website")
    stage: Mapped[str] = mapped_column(String(24), default="new", index=True)
    estimated_value: Mapped[float] = mapped_column(Numeric(18,2), default=0)
    currency: Mapped[str] = mapped_column(String(3), default="KES")
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    next_follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    __table_args__ = (
        Index("ix_corporate_leads_stage_created", "stage", "created_at"),
        Index("ix_corporate_leads_created_at", "created_at"),
        CheckConstraint("stage IN ('new', 'qualified', 'proposal', 'negotiation', 'won', 'lost')", name="ck_corporate_lead_stage"),
        CheckConstraint("estimated_value >= 0", name="ck_corporate_lead_value"),
    )

class CorporateCustomer(Base):
    __tablename__ = "corporate_customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("corporate_leads.id"), nullable=True, unique=True)
    legal_name: Mapped[str] = mapped_column(String(200))
    contact_name: Mapped[str] = mapped_column(String(180), default="")
    email: Mapped[str] = mapped_column(String(320), default="", index=True)
    phone: Mapped[str] = mapped_column(String(40), default="")
    country: Mapped[str] = mapped_column(String(2), default="KE")
    status: Mapped[str] = mapped_column(String(24), default="prospect")
    account_owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

class CorporateContract(Base):
    __tablename__ = "corporate_contracts"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("corporate_customers.id", ondelete="RESTRICT"), index=True)
    contract_number: Mapped[str] = mapped_column(String(60), unique=True)
    title: Mapped[str] = mapped_column(String(180))
    status: Mapped[str] = mapped_column(String(24), default="draft", index=True)
    value: Mapped[float] = mapped_column(Numeric(18,2), default=0)
    currency: Mapped[str] = mapped_column(String(3), default="KES")
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    renewal_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    document_key: Mapped[str] = mapped_column(String(500), default="")
    terms_summary: Mapped[str] = mapped_column(Text, default="")
    branding_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    customer_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    approved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (CheckConstraint("value >= 0", name="ck_corporate_contract_value"),)

class CorporateProject(Base):
    __tablename__ = "corporate_projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("corporate_customers.id", ondelete="RESTRICT"), index=True)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("corporate_contracts.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="planned", index=True)
    project_manager_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    budget: Mapped[float] = mapped_column(Numeric(18,2), default=0)
    currency: Mapped[str] = mapped_column(String(3), default="KES")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (
        CheckConstraint("status IN ('planned', 'active', 'on_hold', 'completed', 'cancelled')", name="ck_corporate_project_status"),
        CheckConstraint("budget >= 0", name="ck_corporate_project_budget"),
    )

class CorporateProjectAssignment(Base):
    __tablename__ = "corporate_project_assignments"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("corporate_projects.id", ondelete="CASCADE"), index=True)
    staff_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    responsibility: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(20), default="active")
    assigned_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (UniqueConstraint("project_id", "staff_user_id", name="uq_corporate_project_staff"),)

class CorporateFollowUp(Base):
    __tablename__ = "corporate_followups"
    id: Mapped[int] = mapped_column(primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("corporate_leads.id", ondelete="CASCADE"), index=True)
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    channel: Mapped[str] = mapped_column(String(24), default="call")
    subject: Mapped[str] = mapped_column(String(180), default="Lead follow-up")
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (CheckConstraint("status IN ('pending', 'completed', 'cancelled')", name="ck_corporate_followup_status"),)

class CorporateDocument(Base):
    __tablename__ = "corporate_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("corporate_customers.id", ondelete="CASCADE"), nullable=True, index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("corporate_projects.id", ondelete="CASCADE"), nullable=True, index=True)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("corporate_contracts.id", ondelete="CASCADE"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(180))
    category: Mapped[str] = mapped_column(String(40), default="general")
    private_storage_key: Mapped[str] = mapped_column(String(500))
    content_type: Mapped[str] = mapped_column(String(120), default="application/octet-stream")
    content_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    branding_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    approved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (
        CheckConstraint("status IN ('draft','approved','archived')", name="ck_corporate_document_status"),
        CheckConstraint("content_sha256 IS NULL OR length(content_sha256) = 64", name="ck_corporate_document_sha256"),
    )


class CorporateQuotation(Base):
    """Public project quotation request and CEO/Superadmin call follow-up."""
    __tablename__ = "corporate_quotations"
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    project_name: Mapped[str] = mapped_column(String(180))
    project_description: Mapped[str] = mapped_column(Text)
    client_name: Mapped[str] = mapped_column(String(180))
    client_email: Mapped[str] = mapped_column(String(320), index=True)
    client_phone: Mapped[str] = mapped_column(String(40), index=True)
    preferred_call_time: Mapped[str] = mapped_column(String(180), default="")
    status: Mapped[str] = mapped_column(String(24), default="new", index=True)
    call_status: Mapped[str] = mapped_column(String(32), default="not_called")
    call_notes: Mapped[str] = mapped_column(Text, default="")
    next_call_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_called_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    __table_args__ = (
        CheckConstraint("status IN ('new', 'contacting', 'contacted', 'closed')", name="ck_corporate_quotation_status"),
        CheckConstraint("call_status IN ('not_called', 'called', 'no_answer', 'left_message', 'follow_up')", name="ck_corporate_quotation_call_status"),
    )


class CorporateStaffSchedule(Base):
    """Private OneCore staff calendar entries."""
    __tablename__ = "corporate_staff_schedule"
    id: Mapped[int] = mapped_column(primary_key=True)
    assigned_to: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    schedule_type: Mapped[str] = mapped_column(String(24), default="task")
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    location: Mapped[str] = mapped_column(String(240), default="")
    status: Mapped[str] = mapped_column(String(20), default="scheduled")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (
        CheckConstraint("schedule_type IN ('task', 'meeting', 'milestone', 'leave', 'reminder')", name="ck_corporate_schedule_type"),
        CheckConstraint("status IN ('scheduled', 'completed', 'cancelled')", name="ck_corporate_schedule_status"),
    )


class CorporateProjectClientContact(Base):
    """A named external representative explicitly authorised for one project."""
    __tablename__ = "corporate_project_client_contacts"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("corporate_projects.id", ondelete="CASCADE"), index=True)
    full_name: Mapped[str] = mapped_column(String(180))
    email: Mapped[str] = mapped_column(String(320), index=True)
    phone: Mapped[str] = mapped_column(String(40), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="invited", index=True)
    invitation_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    invitation_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    invitation_email_delivery_id: Mapped[int | None] = mapped_column(ForeignKey("identity_email_deliveries.id", ondelete="SET NULL"), nullable=True, index=True)
    invited_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    __table_args__ = (
        UniqueConstraint("project_id", "email", name="uq_corporate_project_client_email"),
        CheckConstraint("status IN ('invited','active','suspended','revoked')", name="ck_corporate_project_client_status"),
    )


class CorporateProjectMilestone(Base):
    __tablename__ = "corporate_project_milestones"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("corporate_projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="planned", index=True)
    progress_percent: Mapped[int] = mapped_column(default=0)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sort_order: Mapped[int] = mapped_column(default=100)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (
        CheckConstraint("status IN ('planned','in_progress','blocked','completed')", name="ck_corporate_project_milestone_status"),
        CheckConstraint("progress_percent BETWEEN 0 AND 100", name="ck_corporate_project_milestone_progress"),
    )


class CorporateProjectProgressUpdate(Base):
    __tablename__ = "corporate_project_progress_updates"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("corporate_projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    message: Mapped[str] = mapped_column(Text)
    progress_percent: Mapped[int] = mapped_column(default=0)
    visibility: Mapped[str] = mapped_column(String(16), default="internal", index=True)
    published_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (
        CheckConstraint("progress_percent BETWEEN 0 AND 100", name="ck_corporate_project_update_progress"),
        CheckConstraint("visibility IN ('internal','approved')", name="ck_corporate_project_update_visibility"),
    )
