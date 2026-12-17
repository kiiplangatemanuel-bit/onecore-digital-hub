"""PostgreSQL models for customer website reviews and abuse reports."""
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


WEBSITE_REVIEW_CATEGORIES: dict[str, str] = {
    "onecore_websites": "OneCore websites",
    "website_design_development": "Website design and development services",
    "erp_implementations": "ERP implementations",
    "school_management": "School management systems",
    "university_management": "University management systems",
    "corporate_software": "Corporate software solutions",
    "ict_consultancy_support": "ICT consultancy and support",
}

WEBSITE_REVIEW_STATUSES = (
    "pending_approval",
    "approved",
    "rejected",
    "archived",
    "removed",
)

WEBSITE_REVIEW_REPORT_REASONS = (
    "inaccurate_claim",
    "personal_info",
    "abusive_content",
    "spam_duplicate",
    "other",
)


class WebsiteReview(Base):
    __tablename__ = "website_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    service_category: Mapped[str] = mapped_column(String(48), nullable=False)
    reviewer_display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    organization_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    feedback: Mapped[str] = mapped_column(Text, nullable=False)
    verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    verification_basis: Mapped[str] = mapped_column(
        String(160), nullable=False, default="", server_default=""
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="pending_approval",
        server_default="pending_approval",
    )
    moderation_history: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now, onupdate=now
    )

    __table_args__ = (
        CheckConstraint(
            "service_category IN ('onecore_websites','website_design_development','erp_implementations','school_management','university_management','corporate_software','ict_consultancy_support')",
            name="ck_website_reviews_category",
        ),
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_website_reviews_rating"),
        CheckConstraint(
            "length(trim(feedback)) >= 15 AND length(feedback) <= 2000",
            name="ck_website_reviews_feedback_len",
        ),
        CheckConstraint(
            "length(trim(reviewer_display_name)) >= 2",
            name="ck_website_reviews_reviewer_nonempty",
        ),
        CheckConstraint(
            "length(trim(organization_name_snapshot)) >= 2",
            name="ck_website_reviews_org_nonempty",
        ),
        CheckConstraint(
            "status IN ('pending_approval','approved','rejected','archived','removed')",
            name="ck_website_reviews_status",
        ),
        Index(
            "ix_website_reviews_public_feed",
            "status",
            "service_category",
            "published_at",
        ),
        Index(
            "uq_website_reviews_active_org_user_service",
            "organization_id",
            "user_id",
            "service_category",
            unique=True,
            sqlite_where=text("status IN ('pending_approval', 'approved')"),
            postgresql_where=text("status IN ('pending_approval', 'approved')"),
        ),
    )


class WebsiteReviewReport(Base):
    __tablename__ = "website_review_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    review_id: Mapped[int] = mapped_column(
        ForeignKey("website_reviews.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reporter_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reporter_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str] = mapped_column(String(40), nullable=False)
    details: Mapped[str] = mapped_column(
        String(300), nullable=False, default="", server_default=""
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open", server_default="open"
    )
    resolved_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolution_reason: Mapped[str] = mapped_column(
        String(500), nullable=False, default="", server_default=""
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now
    )

    __table_args__ = (
        CheckConstraint(
            "reason IN ('inaccurate_claim','personal_info','abusive_content','spam_duplicate','other')",
            name="ck_website_review_reports_reason",
        ),
        CheckConstraint(
            "status IN ('open','dismissed','resolved')",
            name="ck_website_review_reports_status",
        ),
        Index("ix_website_review_reports_review_status", "review_id", "status"),
        Index(
            "uq_website_review_reports_open_fingerprint",
            "review_id",
            "reporter_fingerprint",
            unique=True,
            sqlite_where=text("status = 'open'"),
            postgresql_where=text("status = 'open'"),
        ),
    )
