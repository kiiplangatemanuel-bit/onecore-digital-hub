"""Developer API access requests and approval state."""
from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def now():
    return datetime.now(timezone.utc)


class DeveloperAccessRequest(Base):
    __tablename__ = "developer_access_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    requested_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    requested_scopes: Mapped[list] = mapped_column(JSON, default=list)
    requested_environment: Mapped[str] = mapped_column(String(20), default="sandbox")
    business_justification: Mapped[str] = mapped_column(Text, default="")
    review_reason: Mapped[str] = mapped_column(String(500), default="")
    reviewed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (
        Index("ix_developer_access_org_created", "organization_id", "created_at"),
        Index("uq_developer_access_pending_org", "organization_id", unique=True, postgresql_where=(status == "pending"), sqlite_where=(status == "pending")),
    )
