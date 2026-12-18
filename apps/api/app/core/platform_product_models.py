"""Normalized Superadmin service packages, tenant product assignments, and provisioning records."""
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON,
    String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def now():
    return datetime.now(timezone.utc)


class ServicePackage(Base):
    __tablename__ = "service_packages"

    id: Mapped[int] = mapped_column(primary_key=True)
    package_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    product_key: Mapped[str] = mapped_column(String(100), default="onecore-education", index=True)
    included_modules: Mapped[list] = mapped_column(JSON, default=list)
    permitted_modules: Mapped[list] = mapped_column(JSON, default=list)
    max_users: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_students: Mapped[int | None] = mapped_column(Integer, nullable=True)
    storage_limit_gb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    support_level: Mapped[str] = mapped_column(String(32), default="standard")
    subscription_term_months: Mapped[int] = mapped_column(Integer, default=12)
    is_system: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    __table_args__ = (
        CheckConstraint("max_users IS NULL OR max_users > 0", name="ck_service_package_max_users"),
        CheckConstraint("max_students IS NULL OR max_students > 0", name="ck_service_package_max_students"),
        CheckConstraint("storage_limit_gb IS NULL OR storage_limit_gb > 0", name="ck_service_package_storage_gb"),
        CheckConstraint("subscription_term_months > 0", name="ck_service_package_term_months"),
        CheckConstraint(
            "support_level IN ('standard','priority','dedicated','custom')",
            name="ck_service_package_support_level",
        ),
    )


class TenantProductProfile(Base):
    __tablename__ = "tenant_product_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), unique=True, index=True
    )
    product_key: Mapped[str] = mapped_column(String(100), default="onecore-education", index=True)
    institution_type: Mapped[str] = mapped_column(String(40), default="junior_school", index=True)
    custom_institution_type_name: Mapped[str] = mapped_column(String(120), default="")
    legal_name: Mapped[str] = mapped_column(String(200), default="")
    display_name: Mapped[str] = mapped_column(String(200), default="")
    registration_number: Mapped[str] = mapped_column(String(100), default="")
    county_region: Mapped[str] = mapped_column(String(120), default="")
    contact_email: Mapped[str] = mapped_column(String(320), default="")
    contact_phone: Mapped[str] = mapped_column(String(40), default="")
    website_url: Mapped[str] = mapped_column(String(300), default="")
    logo_url: Mapped[str] = mapped_column(String(500), default="")
    primary_color: Mapped[str] = mapped_column(String(20), default="#b91c2b")
    secondary_color: Mapped[str] = mapped_column(String(20), default="#0f172a")
    default_language: Mapped[str] = mapped_column(String(16), default="en")
    academic_year_label: Mapped[str] = mapped_column(String(64), default="2026")
    grading_system: Mapped[str] = mapped_column(String(32), default="cbc")
    academic_structure_config: Mapped[dict] = mapped_column(JSON, default=dict)
    package_code: Mapped[str] = mapped_column(String(40), default="standard")
    package_limits: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled_education_modules: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="active")
    provisioned_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    provisioned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    __table_args__ = (
        CheckConstraint(
            "institution_type IN ('junior_school','senior_school','combined_school','college','tvet','university','custom','hospital','clinic','pharmacy','laboratory')",
            name="ck_tenant_product_profile_institution_type",
        ),
        CheckConstraint("status IN ('active','suspended')", name="ck_tenant_product_profile_status"),
        Index("ix_tenant_product_profile_product_status", "product_key", "status"),
    )


class TenantProvisioningJob(Base):
    __tablename__ = "tenant_provisioning_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    product_key: Mapped[str] = mapped_column(String(100))
    institution_type: Mapped[str] = mapped_column(String(40))
    package_code: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(24), default="completed")
    request_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    result_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    __table_args__ = (
        CheckConstraint("status IN ('completed','failed')", name="ck_tenant_provisioning_job_status"),
        Index("ix_tenant_provisioning_job_org_created", "organization_id", "created_at"),
    )
