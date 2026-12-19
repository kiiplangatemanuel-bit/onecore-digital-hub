"""Normalized OneCore BOS solution and commercial catalogue records."""
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, Integer, JSON, Numeric,
    String, Text, UniqueConstraint, Index, text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def now():
    return datetime.now(timezone.utc)


class PlatformSolutionCategory(Base):
    __tablename__ = "platform_solution_categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    category_key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    workflow: Mapped[str] = mapped_column(Text, default="")
    shared_engines: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="active")
    is_custom: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (
        CheckConstraint("status IN ('draft','active','disabled','deprecated')", name="ck_solution_category_status"),
        Index("ix_solution_category_status_order", "status", "sort_order"),
    )


class PlatformSolutionCapability(Base):
    __tablename__ = "platform_solution_capabilities"
    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("platform_solution_categories.id", ondelete="CASCADE"), nullable=False)
    module_key: Mapped[str] = mapped_column(ForeignKey("platform_modules.module_key", ondelete="RESTRICT"), nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint("category_id", "module_key", name="uq_solution_capability_category_module"),
        UniqueConstraint("module_key", name="uq_solution_capability_single_owner"),
        Index("ix_solution_capability_category", "category_id"),
    )


class PlatformCommercialPackage(Base):
    __tablename__ = "platform_commercial_packages"
    id: Mapped[int] = mapped_column(primary_key=True)
    package_code: Mapped[str] = mapped_column(String(40), index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    discount_percent: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="active")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (
        UniqueConstraint("package_code", "version", name="uq_commercial_package_code_version"),
        CheckConstraint("discount_percent BETWEEN 0 AND 100", name="ck_commercial_package_discount"),
        CheckConstraint("status IN ('draft','active','disabled','retired')", name="ck_commercial_package_status"),
        CheckConstraint("version > 0", name="ck_commercial_package_version"),
    )


class PlatformPackageCategory(Base):
    __tablename__ = "platform_package_categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("platform_commercial_packages.id", ondelete="CASCADE"), nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("platform_solution_categories.id", ondelete="RESTRICT"), nullable=False)
    selection_mode: Mapped[str] = mapped_column(String(16), default="included")
    __table_args__ = (
        UniqueConstraint("package_id", "category_id", name="uq_package_category"),
        CheckConstraint("selection_mode IN ('included','optional')", name="ck_package_category_selection_mode"),
    )


class PlatformSolutionCategoryPrice(Base):
    __tablename__ = "platform_solution_category_prices"
    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("platform_solution_categories.id", ondelete="RESTRICT"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    monthly_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    annual_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="KES")
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)
    approval_status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    approved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approval_reason: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    change_reason: Mapped[str] = mapped_column(String(500), default="")
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint("category_id", "version", name="uq_solution_category_price_version"),
        CheckConstraint("monthly_amount > 0 AND annual_amount > 0", name="ck_solution_category_price_positive"),
        CheckConstraint("approval_status IN ('pending','approved','rejected')", name="ck_solution_category_price_approval_status"),
        CheckConstraint("(approval_status = 'approved' AND approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL) OR (approval_status <> 'approved' AND approved_by_user_id IS NULL AND approved_at IS NULL)", name="ck_solution_category_price_approval_actor"),
        CheckConstraint("currency = upper(currency)", name="ck_solution_category_price_currency_upper"),
        CheckConstraint("effective_to IS NULL OR effective_to > effective_from", name="ck_solution_category_price_effective_window"),
        Index("ix_solution_category_price_current", "category_id", "is_current"),
        Index("uq_solution_category_price_current", "category_id", unique=True,
              postgresql_where=text("is_current = true"),
              sqlite_where=text("is_current = 1")),
    )
