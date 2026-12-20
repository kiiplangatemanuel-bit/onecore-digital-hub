"""Product catalogue, versioned platform configuration and tenant entitlements."""
from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def now():
    return datetime.now(timezone.utc)


class PlatformProduct(Base):
    __tablename__ = "platform_products"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(80), default="business")
    status: Mapped[str] = mapped_column(String(20), default="active")
    current_version: Mapped[str] = mapped_column(String(40), default="1.0.0")
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (
        CheckConstraint("status IN ('draft','active','beta','deprecated','disabled')", name="ck_platform_product_status"),
        Index("ix_platform_product_status", "status"),
    )


class PlatformModule(Base):
    __tablename__ = "platform_modules"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("platform_products.id", ondelete="CASCADE"), index=True)
    module_key: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="active")
    version: Mapped[str] = mapped_column(String(40), default="1.0.0")
    dependencies: Mapped[list] = mapped_column(JSON, default=list)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (
        CheckConstraint("status IN ('draft','development','active','beta','deprecated','disabled')", name="ck_platform_module_status"),
        Index("ix_platform_module_product_status", "product_id", "status"),
    )


class PlatformGlobalConfig(Base):
    __tablename__ = "platform_global_configs"
    id: Mapped[int] = mapped_column(primary_key=True)
    config_key: Mapped[str] = mapped_column(String(120), index=True)
    version: Mapped[int] = mapped_column(Integer)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    reason: Mapped[str] = mapped_column(String(500))
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint("config_key", "version", name="uq_platform_config_key_version"),
        Index("ix_platform_config_current", "config_key", "is_current"),
    )


class TenantEntitlement(Base):
    __tablename__ = "tenant_entitlements"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    entitlement_key: Mapped[str] = mapped_column(String(140))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    limit_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(24), default="manual")
    reason: Mapped[str] = mapped_column(String(500))
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (
        UniqueConstraint("organization_id", "entitlement_key", name="uq_tenant_entitlement_key"),
        CheckConstraint("source IN ('plan','manual','contract')", name="ck_tenant_entitlement_source"),
        CheckConstraint("limit_value IS NULL OR limit_value >= 0", name="ck_tenant_entitlement_limit"),
        Index("ix_tenant_entitlement_org_enabled", "organization_id", "enabled"),
    )


class PlatformDocumentSignature(Base):
    """Detached Ed25519 signature over the exact immutable document bytes."""
    __tablename__ = "platform_document_signatures"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_type: Mapped[str] = mapped_column(String(40), nullable=False)
    document_id: Mapped[str] = mapped_column(String(100), nullable=False)
    document_version: Mapped[int] = mapped_column(Integer, nullable=False)
    document_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    signature_b64: Mapped[str] = mapped_column(Text, nullable=False)
    public_key_b64: Mapped[str] = mapped_column(Text, nullable=False)
    key_id: Mapped[str] = mapped_column(String(64), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(24), nullable=False, default="Ed25519")
    signer_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    signed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    storage_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint("document_type", "document_id", "document_version", name="uq_platform_document_signature_version"),
        CheckConstraint("document_version > 0", name="ck_platform_document_signature_version"),
        CheckConstraint("length(document_sha256) = 64", name="ck_platform_document_signature_manifest_hash"),
        CheckConstraint("file_sha256 IS NULL OR length(file_sha256) = 64", name="ck_platform_document_signature_file_hash"),
        CheckConstraint("algorithm = 'Ed25519'", name="ck_platform_document_signature_algorithm"),
        Index("ix_platform_document_signature_hash", "document_sha256"),
    )
