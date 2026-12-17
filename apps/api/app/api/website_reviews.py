"""Public website reviews submission, verification, abuse reporting and moderation."""
from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
import jwt
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.models import (
    AuditEvent,
    CustomDomain,
    Membership,
    Organization,
    Record,
    SupportTicket,
    User,
)
from app.core.platform_catalog_models import TenantEntitlement
from app.core.platform_commerce_models import OrganizationSubscription
from app.core.public_rate_limit import enforce_public_write_limit
from app.core.security import (
    current_user,
    require_platform_permission,
    set_verified_organization_context,
    set_verified_user_context,
)
from app.core.tenancy import _has_active_module_entitlement, _within_entitlement_window
from app.core.website_review_models import (
    WEBSITE_REVIEW_CATEGORIES,
    WEBSITE_REVIEW_REPORT_REASONS,
    WEBSITE_REVIEW_STATUSES,
    WebsiteReview,
    WebsiteReviewReport,
)

router = APIRouter(tags=["website reviews"])

_HTML_OR_SCRIPT_RE = re.compile(
    r"<\s*/?\s*[a-zA-Z!]|javascript\s*:|vbscript\s*:|on[a-z]+\s*=",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")

_CATEGORY_MODULE_MAP: dict[str, tuple[str, ...]] = {
    "onecore_websites": ("website",),
    "website_design_development": ("website",),
    "erp_implementations": (
        "finance",
        "accounting",
        "inventory",
        "procurement",
        "hr",
        "pos",
        "crm",
    ),
    "school_management": ("school",),
    "university_management": ("school",),
    "corporate_software": ("workflows", "documents", "reports", "developer", "finance"),
    "ict_consultancy_support": ("support", "workflows", "crm", "finance", "billing"),
}

_CATEGORY_ENTITLEMENT_MAP: dict[str, tuple[str, ...]] = {
    "onecore_websites": ("website", "white-label-branding", "custom-domain"),
    "website_design_development": ("website", "white-label-branding", "custom-domain"),
    "erp_implementations": (
        "finance-accounting",
        "inventory-supply-chain",
        "people-workforce",
        "sales-customer-operations",
    ),
    "school_management": ("education-management", "school"),
    "university_management": ("education-management", "school"),
    "corporate_software": ("platform-intelligence", "finance-accounting"),
    "ict_consultancy_support": ("support", "ict-consultancy"),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _request_id(request: Request | None) -> str:
    if request is None:
        return ""
    value = (request.headers.get("x-request-id") or "").strip()
    return value[:128]


def _clean_text(
    value: str,
    *,
    field_label: str,
    min_len: int,
    max_len: int,
    forbid_email: bool = False,
) -> str:
    raw = str(value or "")
    if any(ord(ch) < 32 and ch not in ("\n", "\r", "\t") for ch in raw):
        raise HTTPException(422, f"{field_label} contains invalid control characters")
    cleaned = re.sub(r"[ \t\r\n]+", " ", raw).strip()
    if len(cleaned) < min_len:
        raise HTTPException(
            422, f"{field_label} must be at least {min_len} characters"
        )
    if len(cleaned) > max_len:
        raise HTTPException(422, f"{field_label} must be at most {max_len} characters")
    if _HTML_OR_SCRIPT_RE.search(cleaned):
        raise HTTPException(422, f"{field_label} cannot contain HTML or script markup")
    if forbid_email and _EMAIL_RE.search(cleaned):
        raise HTTPException(
            422, f"{field_label} must not contain personal email addresses"
        )
    return cleaned


def _validate_category(value: str) -> str:
    normalized = str(value or "").strip()
    if normalized not in WEBSITE_REVIEW_CATEGORIES:
        raise HTTPException(422, "Unsupported product or service category")
    return normalized


def _verify_service_relationship(
    db: Session,
    org: Organization,
    service_category: str,
) -> tuple[bool, str]:
    """Verify organization customer relationship and service-category entitlement."""
    now = _now()

    active_subs = [
        sub
        for sub in db.query(OrganizationSubscription)
        .filter(
            OrganizationSubscription.organization_id == org.id,
            OrganizationSubscription.status.in_(("active", "trialing")),
        )
        .all()
        if _within_entitlement_window(sub.starts_at, sub.ends_at, now)
    ]

    active_entitlements = [
        ent
        for ent in db.query(TenantEntitlement)
        .filter(
            TenantEntitlement.organization_id == org.id,
            TenantEntitlement.enabled.is_(True),
        )
        .all()
        if _within_entitlement_window(ent.starts_at, ent.expires_at, now)
    ]

    active_domain = (
        db.query(CustomDomain)
        .filter(
            CustomDomain.organization_id == org.id,
            CustomDomain.status.in_(("verified", "active")),
        )
        .first()
    )

    website_record = (
        db.query(Record)
        .filter_by(organization_id=org.id, module_key="website")
        .first()
    )

    support_engagement = (
        db.query(SupportTicket).filter_by(organization_id=org.id).first()
    )

    has_customer_relationship = bool(
        active_subs
        or active_entitlements
        or active_domain
        or website_record
        or support_engagement
    )
    if not has_customer_relationship:
        raise HTTPException(
            403,
            "Your organization must have an active OneCore subscription or verified service engagement before submitting a review",
        )

    matched_entitlement_keys = {ent.entitlement_key for ent in active_entitlements}
    for key in _CATEGORY_ENTITLEMENT_MAP.get(service_category, ()):
        if key in matched_entitlement_keys:
            return (
                True,
                f"Verified active {WEBSITE_REVIEW_CATEGORIES[service_category]} entitlement",
            )

    for module_key in _CATEGORY_MODULE_MAP.get(service_category, ()):
        if _has_active_module_entitlement(db, org.id, module_key):
            return (
                True,
                f"Verified active {WEBSITE_REVIEW_CATEGORIES[service_category]} subscription",
            )

    if service_category in {"onecore_websites", "website_design_development"} and (
        active_domain is not None or website_record is not None
    ):
        return (
            True,
            f"Verified active {WEBSITE_REVIEW_CATEGORIES[service_category]} deployment",
        )

    industry = str(org.industry or "").strip().lower()
    if active_subs and (
        (service_category == "school_management" and industry in {"school", "education"})
        or (
            service_category == "university_management"
            and industry in {"university", "higher_education", "education"}
        )
        or (
            service_category == "corporate_software"
            and industry in {"corporate", "enterprise", "finance", "financial"}
        )
        or (
            service_category == "ict_consultancy_support"
            and (support_engagement is not None or bool(active_subs))
        )
    ):
        return (
            True,
            f"Verified active organization subscription for {WEBSITE_REVIEW_CATEGORIES[service_category]}",
        )

    return (
        False,
        "Active organization subscriber; specific service category pending moderator verification",
    )


def _public_review_out(row: WebsiteReview) -> dict:
    reviewed_dt = row.published_at or row.reviewed_at or row.created_at
    return {
        "id": row.id,
        "reviewer_name": row.reviewer_display_name,
        "organization_name": row.organization_name_snapshot,
        "service_category": row.service_category,
        "service_label": WEBSITE_REVIEW_CATEGORIES.get(
            row.service_category, row.service_category
        ),
        "rating": int(row.rating),
        "feedback": row.feedback,
        "reviewed_at": reviewed_dt.isoformat() if reviewed_dt else "",
        "verified": bool(row.verified),
        "verification_label": "Verified Customer" if row.verified else "Unverified",
    }


def _admin_review_out(db: Session, row: WebsiteReview) -> dict:
    open_reports = (
        db.query(WebsiteReviewReport)
        .filter_by(review_id=row.id, status="open")
        .order_by(WebsiteReviewReport.created_at.desc(), WebsiteReviewReport.id.desc())
        .all()
    )
    all_report_count = (
        db.query(func.count(WebsiteReviewReport.id))
        .filter(WebsiteReviewReport.review_id == row.id)
        .scalar()
        or 0
    )
    raw_history = row.moderation_history if isinstance(row.moderation_history, list) else []
    history = [
        {
            "decision": str(entry.get("decision") or ""),
            "actor_role": str(entry.get("actor_role") or "moderator"),
            "reason": str(entry.get("reason") or ""),
            "previous_status": entry.get("previous_status"),
            "new_status": entry.get("new_status"),
            "decided_at": str(entry.get("decided_at") or ""),
        }
        for entry in raw_history
        if isinstance(entry, dict)
    ]
    latest_report = open_reports[0] if open_reports else None
    reviewed_dt = row.published_at or row.reviewed_at or row.created_at
    return {
        "id": row.id,
        "reviewer_name": row.reviewer_display_name,
        "organization_name": row.organization_name_snapshot,
        "service_category": row.service_category,
        "service_label": WEBSITE_REVIEW_CATEGORIES.get(
            row.service_category, row.service_category
        ),
        "rating": int(row.rating),
        "feedback": row.feedback,
        "reviewed_at": reviewed_dt.isoformat() if reviewed_dt else "",
        "verified": bool(row.verified),
        "verification_label": "Verified Customer" if row.verified else "Unverified",
        "verification_basis": row.verification_basis,
        "status": row.status,
        "organization_id": row.organization_id,
        "report_count": int(len(open_reports)),
        "total_report_count": int(all_report_count),
        "last_report_reason": (
            f"{latest_report.reason.replace('_', ' ')}: {latest_report.details}".strip(": ")
            if latest_report
            else None
        ),
        "reports": [
            {
                "id": rep.id,
                "reason": rep.reason,
                "details": rep.details,
                "status": rep.status,
                "created_at": rep.created_at.isoformat() if rep.created_at else "",
            }
            for rep in open_reports[:10]
        ],
        "approval_history": history,
        "created_at": row.created_at.isoformat() if row.created_at else "",
        "updated_at": row.updated_at.isoformat() if row.updated_at else "",
    }


def _optional_authenticated_user(request: Request, db: Session) -> User | None:
    auth_header = (request.headers.get("authorization") or "").strip()
    if not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    if not token:
        return None
    try:
        payload = jwt.decode(
            token, settings.secret_key, algorithms=["HS256"], issuer="onecore-api"
        )
        if payload.get("typ") != "access" or payload.get("mfa_setup_only") is True:
            return None
        user_id = int(payload.get("sub", "0"))
        token_version = int(payload.get("ver", 0))
    except (jwt.InvalidTokenError, ValueError):
        return None
    if user_id <= 0:
        return None
    set_verified_user_context(db, user_id)
    user = db.get(User, user_id)
    if not user or not user.is_active or int(user.auth_version) != token_version:
        return None
    return user


class WebsiteReviewSubmitIn(BaseModel):
    organization_id: int | None = Field(default=None, ge=1)
    organization_name: str = Field(default="", max_length=200)
    reviewer_display_name: str = Field(min_length=2, max_length=120)
    service_category: str = Field(min_length=2, max_length=48)
    rating: int = Field(ge=1, le=5)
    feedback: str = Field(min_length=15, max_length=2000)


class WebsiteReviewReportIn(BaseModel):
    reason: Literal[
        "inaccurate_claim",
        "personal_info",
        "abusive_content",
        "spam_duplicate",
        "other",
    ]
    details: str = Field(default="", max_length=300)


class WebsiteReviewEditIn(BaseModel):
    reviewer_name: str | None = Field(default=None, min_length=2, max_length=120)
    organization_name: str | None = Field(default=None, min_length=2, max_length=200)
    service_category: str | None = Field(default=None, min_length=2, max_length=48)
    rating: int | None = Field(default=None, ge=1, le=5)
    feedback: str | None = Field(default=None, min_length=15, max_length=2000)
    reason: str = Field(min_length=3, max_length=500)


class WebsiteReviewModerateIn(BaseModel):
    action: Literal[
        "approve",
        "reject",
        "archive",
        "remove",
        "restore",
        "dismiss_reports",
    ]
    reason: str = Field(min_length=3, max_length=500)


@router.get("/api/v1/public-site/reviews")
def list_public_website_reviews(
    category: str | None = Query(default=None, max_length=48),
    limit: int = Query(default=4, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=5000),
    db: Session = Depends(get_db),
):
    query = db.query(WebsiteReview).filter(WebsiteReview.status == "approved")
    if category and category != "all":
        normalized_category = _validate_category(category)
        query = query.filter(WebsiteReview.service_category == normalized_category)

    total = int(query.count())
    rows = (
        query.order_by(
            WebsiteReview.published_at.desc(),
            WebsiteReview.created_at.desc(),
            WebsiteReview.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    items = [_public_review_out(row) for row in rows]
    return {
        "items": items,
        "total": total,
        "has_more": (offset + len(items)) < total,
    }


@router.post("/api/v1/public-site/reviews", status_code=201)
def submit_website_review(
    payload: WebsiteReviewSubmitIn,
    request: Request,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    enforce_public_write_limit(request, "public-website-review-submit")
    set_verified_user_context(db, user.id)

    service_category = _validate_category(payload.service_category)
    reviewer_display_name = _clean_text(
        payload.reviewer_display_name,
        field_label="Reviewer display name",
        min_len=2,
        max_len=120,
        forbid_email=True,
    )
    feedback = _clean_text(
        payload.feedback,
        field_label="Feedback",
        min_len=15,
        max_len=2000,
        forbid_email=False,
    )

    memberships = (
        db.query(Membership, Organization)
        .join(Organization, Organization.id == Membership.organization_id)
        .filter(
            Membership.user_id == user.id,
            Membership.is_active.is_(True),
            Organization.is_active.is_(True),
        )
        .all()
    )
    if not memberships:
        raise HTTPException(
            403,
            "Your account must belong to an active organization to submit a review",
        )

    if payload.organization_id is not None:
        match = next(
            (pair for pair in memberships if pair[1].id == payload.organization_id),
            None,
        )
        if match is None:
            raise HTTPException(
                403,
                "You do not have active membership in the selected organization",
            )
        org = match[1]
    elif len(memberships) == 1:
        org = memberships[0][1]
    else:
        raise HTTPException(
            422, "Select which verified organization this review is for"
        )

    set_verified_organization_context(db, org.id)
    verified, verification_basis = _verify_service_relationship(
        db, org, service_category
    )

    existing_active = (
        db.query(WebsiteReview)
        .filter(
            WebsiteReview.organization_id == org.id,
            WebsiteReview.user_id == user.id,
            WebsiteReview.service_category == service_category,
            WebsiteReview.status.in_(("pending_approval", "approved")),
        )
        .first()
    )
    if existing_active is not None:
        raise HTTPException(
            409,
            "You have already submitted an active review for this organization and service",
        )

    row = WebsiteReview(
        organization_id=org.id,
        user_id=user.id,
        service_category=service_category,
        reviewer_display_name=reviewer_display_name,
        organization_name_snapshot=org.name[:200],
        rating=int(payload.rating),
        feedback=feedback,
        verified=verified,
        verification_basis=verification_basis[:160],
        status="pending_approval",
        moderation_history=[],
        reviewed_by_user_id=None,
        reviewed_at=None,
        published_at=None,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409,
            "You have already submitted an active review for this organization and service",
        ) from exc

    req_id = _request_id(request)
    db.add(
        AuditEvent(
            organization_id=org.id,
            actor_user_id=user.id,
            action="public_site.review.submitted",
            resource_type="website_review",
            resource_id=str(row.id),
            detail=(
                f"category={service_category};rating={row.rating};"
                f"verified={row.verified};request_id={req_id}"
            )[:1000],
        )
    )
    db.commit()
    db.refresh(row)

    return {
        "id": row.id,
        "status": row.status,
        "verified": bool(row.verified),
        "message": "Thank you. Your review has been queued for administrator moderation before publication.",
    }


@router.post("/api/v1/public-site/reviews/{review_id}/report")
def report_website_review(
    review_id: int,
    payload: WebsiteReviewReportIn,
    request: Request,
    db: Session = Depends(get_db),
):
    enforce_public_write_limit(request, "public-website-review-report")

    reporter_user = _optional_authenticated_user(request, db)
    review = (
        db.query(WebsiteReview)
        .filter(
            WebsiteReview.id == review_id,
            WebsiteReview.status == "approved",
        )
        .first()
    )
    if review is None:
        raise HTTPException(404, "Published review not found")

    details = ""
    if payload.details and payload.details.strip():
        details = _clean_text(
            payload.details,
            field_label="Report details",
            min_len=1,
            max_len=300,
            forbid_email=False,
        )

    client_host = request.client.host if request.client else "unknown"
    user_agent = (request.headers.get("user-agent") or "")[:120]
    fingerprint_seed = (
        f"user:{reporter_user.id}"
        if reporter_user is not None
        else f"visitor:{client_host}:{user_agent}"
    )
    reporter_fingerprint = hashlib.sha256(
        fingerprint_seed.encode("utf-8")
    ).hexdigest()

    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.review_reporter_fingerprint', :fp, true)"),
            {"fp": reporter_fingerprint},
        )

    existing_open = (
        db.query(WebsiteReviewReport)
        .filter_by(
            review_id=review.id,
            reporter_fingerprint=reporter_fingerprint,
            status="open",
        )
        .first()
    )
    if existing_open is not None:
        raise HTTPException(409, "You have already reported this review")

    report = WebsiteReviewReport(
        review_id=review.id,
        reporter_user_id=reporter_user.id if reporter_user else None,
        reporter_fingerprint=reporter_fingerprint,
        reason=payload.reason,
        details=details,
        status="open",
    )
    db.add(report)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "You have already reported this review") from exc

    req_id = _request_id(request)
    audit_detail = f"report_id={report.id};reason={report.reason};request_id={req_id}"[:1000]
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text(
                "SELECT public.onecore_insert_website_review_report_audit("
                ":review_id, :report_id, :fp, :actor_id, :detail)"
            ),
            {
                "review_id": review.id,
                "report_id": report.id,
                "fp": reporter_fingerprint,
                "actor_id": reporter_user.id if reporter_user else None,
                "detail": audit_detail,
            },
        )
    else:
        db.add(
            AuditEvent(
                organization_id=review.organization_id,
                actor_user_id=reporter_user.id if reporter_user else None,
                action="public_site.review.reported",
                resource_type="website_review",
                resource_id=str(review.id),
                detail=audit_detail,
            )
        )
    db.commit()
    return {"reported": True, "review_id": review.id, "report_id": report.id}


@router.get("/api/v1/admin/public-site/reviews")
def admin_list_website_reviews(
    status: str | None = Query(default=None, max_length=32),
    category: str | None = Query(default=None, max_length=48),
    organization_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=5000),
    user: User = Depends(require_platform_permission("notices.read")),
    db: Session = Depends(get_db),
):
    set_verified_user_context(db, user.id)
    query = db.query(WebsiteReview)

    if status and status != "all":
        if status == "reported":
            reported_ids = (
                db.query(WebsiteReviewReport.review_id)
                .filter(WebsiteReviewReport.status == "open")
                .distinct()
            )
            query = query.filter(WebsiteReview.id.in_(reported_ids))
        elif status in WEBSITE_REVIEW_STATUSES:
            query = query.filter(WebsiteReview.status == status)
        else:
            raise HTTPException(422, "Unsupported review status filter")

    if category and category != "all":
        query = query.filter(WebsiteReview.service_category == _validate_category(category))

    if organization_id is not None:
        query = query.filter(WebsiteReview.organization_id == organization_id)

    rows = (
        query.order_by(WebsiteReview.updated_at.desc(), WebsiteReview.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_admin_review_out(db, row) for row in rows]


@router.patch("/api/v1/admin/public-site/reviews/{review_id}")
def admin_edit_website_review(
    review_id: int,
    payload: WebsiteReviewEditIn,
    request: Request,
    user: User = Depends(require_platform_permission("notices.publish")),
    db: Session = Depends(get_db),
):
    set_verified_user_context(db, user.id)
    reason = _clean_text(
        payload.reason,
        field_label="Moderation edit reason",
        min_len=3,
        max_len=500,
    )

    row = (
        db.query(WebsiteReview)
        .filter(WebsiteReview.id == review_id)
        .with_for_update()
        .first()
    )
    if row is None:
        raise HTTPException(404, "Website review not found")
    if row.status == "removed":
        raise HTTPException(409, "Removed reviews cannot be edited")

    before: dict[str, object] = {}
    after: dict[str, object] = {}

    if payload.reviewer_name is not None:
        clean_name = _clean_text(
            payload.reviewer_name,
            field_label="Reviewer attribution name",
            min_len=2,
            max_len=120,
            forbid_email=True,
        )
        if clean_name != row.reviewer_display_name:
            before["reviewer_name"] = row.reviewer_display_name
            after["reviewer_name"] = clean_name
            row.reviewer_display_name = clean_name

    if payload.organization_name is not None:
        clean_org = _clean_text(
            payload.organization_name,
            field_label="Organization name",
            min_len=2,
            max_len=200,
            forbid_email=True,
        )
        if clean_org != row.organization_name_snapshot:
            before["organization_name"] = row.organization_name_snapshot
            after["organization_name"] = clean_org
            row.organization_name_snapshot = clean_org

    if payload.service_category is not None:
        clean_category = _validate_category(payload.service_category)
        if clean_category != row.service_category:
            before["service_category"] = row.service_category
            after["service_category"] = clean_category
            row.service_category = clean_category

    if payload.rating is not None and int(payload.rating) != int(row.rating):
        before["rating"] = int(row.rating)
        after["rating"] = int(payload.rating)
        row.rating = int(payload.rating)

    if payload.feedback is not None:
        clean_feedback = _clean_text(
            payload.feedback,
            field_label="Review feedback",
            min_len=15,
            max_len=2000,
        )
        if clean_feedback != row.feedback:
            before["feedback"] = row.feedback
            after["feedback"] = clean_feedback
            row.feedback = clean_feedback

    if not after:
        raise HTTPException(422, "No review changes were supplied")

    now = _now()
    history = list(row.moderation_history or [])
    history.append(
        {
            "decision": "edited",
            "actor_user_id": user.id,
            "actor_role": user.platform_role or "moderator",
            "reason": reason,
            "previous_status": row.status,
            "new_status": row.status,
            "decided_at": now.isoformat(),
            "before": before,
            "after": after,
        }
    )
    row.moderation_history = history
    row.updated_at = now

    req_id = _request_id(request)
    db.add(
        AuditEvent(
            organization_id=row.organization_id,
            actor_user_id=user.id,
            action="public_site.review.edited",
            resource_type="website_review",
            resource_id=str(row.id),
            detail=json.dumps(
                {
                    "reason": reason,
                    "before": before,
                    "after": after,
                    "request_id": req_id,
                },
                sort_keys=True,
            )[:2000],
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409,
            "Updating the category conflicts with another active review by the same user and organization",
        ) from exc
    db.refresh(row)
    return _admin_review_out(db, row)


@router.post("/api/v1/admin/public-site/reviews/{review_id}/moderate")
def admin_moderate_website_review(
    review_id: int,
    payload: WebsiteReviewModerateIn,
    request: Request,
    user: User = Depends(require_platform_permission("notices.publish")),
    db: Session = Depends(get_db),
):
    set_verified_user_context(db, user.id)
    reason = _clean_text(
        payload.reason,
        field_label="Moderation reason",
        min_len=3,
        max_len=500,
    )

    row = (
        db.query(WebsiteReview)
        .filter(WebsiteReview.id == review_id)
        .with_for_update()
        .first()
    )
    if row is None:
        raise HTTPException(404, "Website review not found")

    now = _now()
    previous_status = row.status
    action = payload.action
    audit_action = f"public_site.review.{action}"

    if action == "approve":
        if row.status not in {"pending_approval", "rejected", "archived"}:
            raise HTTPException(
                409,
                f"Cannot approve a review from status '{row.status}'",
            )
        row.status = "approved"
        row.reviewed_by_user_id = user.id
        row.reviewed_at = now
        row.published_at = row.published_at or now
        audit_action = "public_site.review.approved"
    elif action == "reject":
        if row.status not in {"pending_approval", "approved"}:
            raise HTTPException(
                409,
                f"Cannot reject a review from status '{row.status}'",
            )
        row.status = "rejected"
        row.reviewed_by_user_id = user.id
        row.reviewed_at = now
        row.published_at = None
        audit_action = "public_site.review.rejected"
    elif action == "archive":
        if row.status not in {"pending_approval", "approved", "rejected"}:
            raise HTTPException(
                409,
                f"Cannot archive a review from status '{row.status}'",
            )
        row.status = "archived"
        row.reviewed_by_user_id = user.id
        row.reviewed_at = now
        audit_action = "public_site.review.archived"
    elif action == "remove":
        if row.status == "removed":
            raise HTTPException(409, "Review is already removed")
        row.status = "removed"
        row.reviewed_by_user_id = user.id
        row.reviewed_at = now
        row.published_at = None
        audit_action = "public_site.review.removed"
    elif action == "restore":
        if row.status not in {"archived", "rejected"}:
            raise HTTPException(
                409,
                "Only archived or rejected reviews can be restored to pending approval",
            )
        row.status = "pending_approval"
        row.reviewed_by_user_id = user.id
        row.reviewed_at = now
        row.published_at = None
        audit_action = "public_site.review.restored"
    elif action == "dismiss_reports":
        open_reports = (
            db.query(WebsiteReviewReport)
            .filter_by(review_id=row.id, status="open")
            .all()
        )
        if not open_reports:
            raise HTTPException(409, "No open reports exist for this review")
        for rep in open_reports:
            rep.status = "dismissed"
            rep.resolved_by_user_id = user.id
            rep.resolved_at = now
            rep.resolution_reason = reason
        audit_action = "public_site.review.reports_dismissed"

    if action in {"reject", "archive", "remove"}:
        open_reports = (
            db.query(WebsiteReviewReport)
            .filter_by(review_id=row.id, status="open")
            .all()
        )
        for rep in open_reports:
            rep.status = "resolved"
            rep.resolved_by_user_id = user.id
            rep.resolved_at = now
            rep.resolution_reason = f"Review {action}d: {reason}"[:500]

    history = list(row.moderation_history or [])
    history.append(
        {
            "decision": action,
            "actor_user_id": user.id,
            "actor_role": user.platform_role or "moderator",
            "reason": reason,
            "previous_status": previous_status,
            "new_status": row.status,
            "decided_at": now.isoformat(),
        }
    )
    row.moderation_history = history
    row.updated_at = now

    req_id = _request_id(request)
    db.add(
        AuditEvent(
            organization_id=row.organization_id,
            actor_user_id=user.id,
            action=audit_action,
            resource_type="website_review",
            resource_id=str(row.id),
            detail=json.dumps(
                {
                    "previous_status": previous_status,
                    "new_status": row.status,
                    "reason": reason,
                    "request_id": req_id,
                },
                sort_keys=True,
            )[:2000],
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409,
            "Another active review already exists for this organization, user and service category",
        ) from exc
    db.refresh(row)
    return _admin_review_out(db, row)
