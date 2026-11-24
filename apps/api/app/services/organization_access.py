"""Shared organisation and subscription lifecycle evaluation.

This service is read-only: it never silently activates, renews, suspends or
cancels an organisation. Lifecycle mutations remain explicit audited workflows.
"""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.models import Organization
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan


def as_utc(value):
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def subscription_term_state(subscription, now=None):
    now = now or datetime.now(timezone.utc)
    starts = as_utc(subscription.starts_at)
    ends = as_utc(subscription.ends_at)
    if starts is not None and starts > now:
        return "scheduled"
    if ends is not None and ends <= now:
        return "expired"
    return "in_term"


def resolve_organization_access(db: Session, organization_id: int, now=None, allow_suspended: bool = False) -> dict:
    """Resolve tenant lifecycle eligibility independently from role permissions."""
    now = now or datetime.now(timezone.utc)
    organization = db.query(Organization).filter_by(id=organization_id).first()
    if organization is None:
        return {"allowed": False, "state": "organization_missing", "organization": None,
                "subscription": None, "plan": None}

    if not organization.is_active:
        return {"allowed": False, "state": "organization_suspended", "organization": organization,
                "subscription": None, "plan": None}

    subscriptions = db.query(OrganizationSubscription).filter_by(
        organization_id=organization_id
    ).order_by(OrganizationSubscription.created_at.desc(), OrganizationSubscription.id.desc()).all()
    eligible = [row for row in subscriptions if row.status in {"active", "trialing"}]
    if not eligible:
        latest = subscriptions[0] if subscriptions else None
        state = "subscription_missing" if latest is None else f"subscription_{latest.status}"
        return {"allowed": False, "state": state, "organization": organization,
                "subscription": latest, "plan": None}

    # Prefer the newest currently valid subscription. Do not allow an expired
    # newest contract to mask an older active contract if both legitimately overlap.
    for subscription in eligible:
        term = subscription_term_state(subscription, now)
        if term != "in_term":
            continue
        plan = db.get(SubscriptionPlan, subscription.plan_id)
        if not plan or not plan.is_active:
            continue
        return {"allowed": True, "state": "active", "organization": organization,
                "subscription": subscription, "plan": plan}

    newest = eligible[0]
    term = subscription_term_state(newest, now)
    plan = db.get(SubscriptionPlan, newest.plan_id)
    if term == "scheduled":
        state = "subscription_scheduled"
    elif term == "expired":
        state = "subscription_expired"
    elif not plan or not plan.is_active:
        state = "subscription_plan_inactive"
    else:
        state = "subscription_unavailable"
    return {"allowed": False, "state": state, "organization": organization,
            "subscription": newest, "plan": plan}
