"""Normalized provider catalogue and tenant integration configuration models."""
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def _now():
    return datetime.now(timezone.utc)


class IntegrationProvider(Base):
    __tablename__ = "integration_providers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(180))
    category: Mapped[str] = mapped_column(String(60), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    capabilities: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="draft", index=True)
    is_available: Mapped[bool] = mapped_column(Boolean, default=False)
    certification_reference: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class OrganizationIntegrationAssignment(Base):
    __tablename__ = "organization_integration_assignments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("integration_providers.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(24), default="assigned")
    branch_scope: Mapped[list] = mapped_column(JSON, default=list)
    assigned_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (UniqueConstraint("organization_id", "provider_id", name="uq_org_integration_assignment"),)


class OrganizationIntegration(Base):
    __tablename__ = "organization_integrations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("integration_providers.id", ondelete="RESTRICT"), index=True)
    environment: Mapped[str] = mapped_column(String(16), default="sandbox")
    status: Mapped[str] = mapped_column(String(24), default="draft", index=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    secret_manager_ref: Mapped[str] = mapped_column(String(500), default="")
    credentials_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    configured_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    __table_args__ = (UniqueConstraint("organization_id", "provider_id", name="uq_org_integration_config"),)


class IntegrationVerificationEvent(Base):
    __tablename__ = "integration_verification_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("organization_integrations.id", ondelete="CASCADE"), index=True)
    environment: Mapped[str] = mapped_column(String(16))
    outcome: Mapped[str] = mapped_column(String(24))
    summary: Mapped[str] = mapped_column(String(500), default="")
    actor_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (Index("ix_integration_verification_org_created", "organization_id", "created_at"),)


class PlatformIntegrationCredential(Base):
    __tablename__ = "platform_integration_credentials"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    environment: Mapped[str] = mapped_column(String(16), default="production")
    encrypted_payload: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    configured_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class OrganizationIntegrationSecret(Base):
    __tablename__ = "organization_integration_secrets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    provider_key: Mapped[str] = mapped_column(String(100), index=True)
    environment: Mapped[str] = mapped_column(String(16), default="sandbox")
    encrypted_payload: Mapped[str] = mapped_column(Text)
    configured_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    __table_args__ = (UniqueConstraint("organization_id", "provider_key", name="uq_org_integration_secret"),)


class OrganizationBrandProfile(Base):
    __tablename__ = "organization_brand_profiles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(180), default="")
    logo_url: Mapped[str] = mapped_column(String(1000), default="")
    primary_color: Mapped[str] = mapped_column(String(7), default="#1F4B99")
    support_email: Mapped[str] = mapped_column(String(320), default="")
    support_phone: Mapped[str] = mapped_column(String(32), default="")
    sender_name: Mapped[str] = mapped_column(String(120), default="")
    sender_email: Mapped[str] = mapped_column(String(320), default="")
    website_url: Mapped[str] = mapped_column(String(500), default="")
    updated_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class OrganizationMessageTemplate(Base):
    __tablename__ = "organization_message_templates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(16))
    template_key: Mapped[str] = mapped_column(String(100))
    version: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(160))
    subject: Mapped[str] = mapped_column(String(250), default="")
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    variables: Mapped[list] = mapped_column(JSON, default=list)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    __table_args__ = (
        UniqueConstraint("organization_id", "channel", "template_key", "version", name="uq_org_message_template_version"),
        Index("ix_org_message_template_lookup", "organization_id", "channel", "template_key", "status"),
    )
