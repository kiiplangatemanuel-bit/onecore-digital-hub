"""Configured leave entitlement policies and append-only employee balance ledger."""
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def now():
    return datetime.now(timezone.utc)


class HRLeavePolicy(Base):
    __tablename__ = "hr_leave_policies"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"), nullable=True, index=True)
    leave_type: Mapped[str] = mapped_column(String(32))
    annual_entitlement_days: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    carry_forward_limit_days: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal("0"))
    maximum_balance_days: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    allow_negative_balance: Mapped[bool] = mapped_column(Boolean, default=False)
    effective_from: Mapped[datetime] = mapped_column(Date)
    effective_to: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    proration_basis: Mapped[str] = mapped_column(String(24), default="calendar_days")
    status: Mapped[str] = mapped_column(String(24), default="draft")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        Index("ix_hr_leave_policy_effective", "organization_id", "leave_type", "effective_from"),
    )


class HRLeaveLedgerEntry(Base):
    __tablename__ = "hr_leave_ledger_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"), nullable=True, index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("hr_employees.id"), index=True)
    policy_id: Mapped[int] = mapped_column(ForeignKey("hr_leave_policies.id"))
    leave_type: Mapped[str] = mapped_column(String(32))
    entry_type: Mapped[str] = mapped_column(String(24))
    days_delta: Mapped[Decimal] = mapped_column(Numeric(9, 2))
    effective_date: Mapped[datetime] = mapped_column(Date)
    source_type: Mapped[str] = mapped_column(String(32))
    source_id: Mapped[str] = mapped_column(String(100))
    idempotency_key: Mapped[str] = mapped_column(String(160))
    reverses_entry_id: Mapped[int | None] = mapped_column(ForeignKey("hr_leave_ledger_entries.id"), nullable=True)
    reason: Mapped[str] = mapped_column(String(500), default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        Index("uq_hr_leave_ledger_idempotency", "organization_id", "idempotency_key", unique=True),
        Index("uq_hr_leave_ledger_source", "organization_id", "source_type", "source_id", unique=True),
        Index("ix_hr_leave_ledger_employee_balance", "organization_id", "employee_id", "leave_type", "effective_date"),
    )
