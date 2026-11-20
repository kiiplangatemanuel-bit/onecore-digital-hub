"""Central platform maintenance and incident records."""
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _now():
    return datetime.now(timezone.utc)


class PlatformMaintenanceWindow(Base):
    __tablename__ = "platform_maintenance_windows"
    __table_args__ = (
        CheckConstraint("mode IN ('announcement_only','partial_restriction','read_only','api_maintenance','worker_maintenance','database_maintenance','full_restriction')", name="ck_platform_maintenance_mode"),
        CheckConstraint("status IN ('draft','pending_approval','scheduled','active','completed','cancelled')", name="ck_platform_maintenance_status"),
        CheckConstraint("ends_at > starts_at", name="ck_platform_maintenance_time_range"),
        Index("ix_platform_maintenance_status_start", "status", "starts_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="announcement_only")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    scope: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    timezone: Mapped[str] = mapped_column(String(80), nullable=False, default="Africa/Nairobi")
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)


class PlatformIncident(Base):
    __tablename__ = "platform_incidents"
    __table_args__ = (
        CheckConstraint("severity IN ('SEV-1','SEV-2','SEV-3','SEV-4')", name="ck_platform_incident_severity"),
        CheckConstraint("status IN ('open','investigating','mitigated','resolved','closed')", name="ck_platform_incident_status"),
        Index("ix_platform_incident_status_severity", "status", "severity"),
        Index("ix_platform_incident_opened", "opened_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_key: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(8), nullable=False, default="SEV-3")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    impact: Mapped[str] = mapped_column(Text, nullable=False, default="")
    affected_services: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    incident_commander_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    technical_owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    communications_owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    timeline: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    root_cause: Mapped[str] = mapped_column(Text, nullable=False, default="")
    resolution: Mapped[str] = mapped_column(Text, nullable=False, default="")
    corrective_actions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)
