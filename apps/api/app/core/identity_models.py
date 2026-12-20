"""Account-owned identity records that are not scoped to a business tenant."""
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class UserSession(Base):
    """One revocable OneCore bearer-token session for one account and device."""

    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    auth_version: Mapped[int] = mapped_column(Integer, nullable=False)
    auth_method: Mapped[str] = mapped_column(String(24), nullable=False, default="password")
    mfa_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    device_name: Mapped[str] = mapped_column(String(120), nullable=False, default="", server_default="")
    user_agent: Mapped[str] = mapped_column(String(512), nullable=False, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_reason: Mapped[str] = mapped_column(String(120), nullable=False, default="", server_default="")
    refresh_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    previous_refresh_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    refresh_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refresh_rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_user_sessions_user_created", "user_id", "created_at"),
        Index("ix_user_sessions_user_active", "user_id", "revoked_at", "expires_at"),
        Index(
            "uq_user_sessions_refresh_token_hash",
            "refresh_token_hash",
            unique=True,
            postgresql_where=text("refresh_token_hash IS NOT NULL"),
            sqlite_where=text("refresh_token_hash IS NOT NULL"),
        ),
    )


class PortalAuthorizationAssurance(Base):
    """MFA assurance inherited by a one-time PKCE portal authorization code."""

    __tablename__ = "portal_authorization_assurance"

    portal_code_id: Mapped[int] = mapped_column(
        ForeignKey("portal_authorization_codes.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mfa_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)



class IdentityEmailDelivery(Base):
    """Encrypted, account-owned transactional email queued for asynchronous delivery."""

    __tablename__ = "identity_email_deliveries"
    __table_args__ = (
        UniqueConstraint("user_id", "event_key", name="uq_identity_email_user_event"),
        CheckConstraint(
            "purpose IN ('email_verification', 'password_reset', 'workflow_assignment', 'workflow_escalation', 'organization_registration', 'payroll_payslip', 'document_lifecycle_reminder', 'client_project_invitation')",
            name="ck_identity_email_purpose",
        ),
        CheckConstraint(
            "status IN ('pending', 'sending', 'delivered', 'failed', 'cancelled')",
            name="ck_identity_email_status",
        ),
        CheckConstraint(
            "provider_delivery_status IN ('pending','accepted','delivered','bounced','complained','delayed','failed')",
            name="ck_identity_email_provider_delivery_status",
        ),
        CheckConstraint("attempts >= 0", name="ck_identity_email_attempts"),
        Index(
            "ix_identity_email_delivery_due",
            "status",
            "next_attempt_at",
            "updated_at",
        ),
        Index(
            "ix_identity_email_delivery_user_purpose",
            "user_id",
            "purpose",
            "status",
        ),
        Index(
            "uq_identity_email_provider_message_id",
            "provider_message_id",
            unique=True,
            postgresql_where=text("provider_message_id IS NOT NULL"),
            sqlite_where=text("provider_message_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    event_key: Mapped[str] = mapped_column(String(180), nullable=False)
    # Recipient, subject, body and one-time link are Fernet-encrypted as one payload.
    payload_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default="pending"
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    provider_delivery_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", server_default="pending")
    last_error: Mapped[str] = mapped_column(String(120), nullable=False, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)



class PlatformPermissionOverride(Base):
    """Audited per-user grant/revoke layered over the user's platform role."""
    __tablename__ = "platform_permission_overrides"
    __table_args__ = (
        UniqueConstraint("user_id", "permission", name="uq_platform_permission_override_user_permission"),
        CheckConstraint("effect IN ('grant', 'revoke')", name="ck_platform_permission_override_effect"),
        Index("ix_platform_permission_override_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    permission: Mapped[str] = mapped_column(String(120), nullable=False)
    effect: Mapped[str] = mapped_column(String(12), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    granted_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)

class PlatformStaffInvitation(Base):
    """Single-use invitation granting a platform role only after mailbox proof."""
    __tablename__ = "platform_staff_invitations"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_platform_staff_invitation_token_hash"),
        CheckConstraint("status IN ('pending','accepted','revoked','expired')", name="ck_platform_staff_invitation_status"),
        Index("ix_platform_staff_invitation_email_status", "email", "status"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    platform_role: Mapped[str] = mapped_column(String(40), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)

