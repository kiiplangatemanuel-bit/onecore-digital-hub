"""Tenant-scoped HR lifecycle records for recruiting, contracts and workforce operations."""
from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, Text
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
