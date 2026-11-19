"""Central OneCore AI access and subscription usage policy.

This module is deliberately API-side: browser controls are presentation only.
"""
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.models import Record
from app.core.platform_catalog_models import PlatformGlobalConfig, TenantEntitlement
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan


GLOBAL_KEY = "onecore_ai_controls"
ORG_KEY = "onecore_ai_access"


def _aware(value):
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def platform_controls(db: Session) -> dict:
    row = db.query(PlatformGlobalConfig).filter_by(
        config_key=GLOBAL_KEY, is_current=True
    ).order_by(PlatformGlobalConfig.version.desc()).first()
    value = dict(row.value or {}) if row else {}
    return {
        "enabled": value.get("enabled", True) is True,
        "default_monthly_tokens": value.get("default_monthly_tokens"),
        "reason": str(value.get("reason") or ""),
        "version": row.version if row else 0,
    }


def platform_ai_enabled(db: Session) -> bool:
    return platform_controls(db)["enabled"]


def _plan_ai_values(entitlements: dict) -> tuple[bool | None, int | None]:
    """Return explicit plan AI enablement and optional monthly token cap."""
    value = entitlements.get("onecore_ai", entitlements.get("ai"))
    if value is None:
        return None, None
    if isinstance(value, bool):
        return value, None
    if not isinstance(value, dict):
        return None, None
    enabled = value.get("enabled")
    if enabled is not None:
        enabled = enabled is True
    limit = value.get("monthly_tokens", value.get("monthly_ai_tokens"))
    try:
        limit = int(limit) if limit is not None else None
    except (TypeError, ValueError):
        limit = None
    if limit is not None:
        limit = max(0, limit)
    return enabled, limit


def _active_subscription_and_plan(db: Session, organization_id: int):
    now = datetime.now(timezone.utc)
    rows = db.query(OrganizationSubscription).filter(
        OrganizationSubscription.organization_id == organization_id,
        OrganizationSubscription.status.in_(("active", "trialing")),
    ).order_by(OrganizationSubscription.created_at.desc()).all()
    for row in rows:
        starts, ends = _aware(row.starts_at), _aware(row.ends_at)
        if starts and starts > now:
            continue
        if ends and ends <= now:
            continue
        plan = db.get(SubscriptionPlan, row.plan_id)
        if plan and plan.is_active:
            return row, plan
    return None, None


def _org_override(db: Session, organization_id: int):
    row = db.query(TenantEntitlement).filter_by(
        organization_id=organization_id, entitlement_key=ORG_KEY
    ).first()
    if row is None:
        return None, None
    now = datetime.now(timezone.utc)
    starts, ends = _aware(row.starts_at), _aware(row.expires_at)
    if (starts and starts > now) or (ends and ends <= now):
        return False, None
    return bool(row.enabled), row.limit_value


def _monthly_usage(db: Session, organization_id: int) -> tuple[int, int]:
    now = datetime.now(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    rows = db.query(Record).filter_by(
        organization_id=organization_id, module_key="onecore_ai", record_type="ai_usage"
    ).all()
    requests = tokens = 0
    for row in rows:
        data = row.data or {}
        try:
            created = datetime.fromisoformat(str(data.get("created_at", "")).replace("Z", "+00:00"))
            created = _aware(created)
        except (TypeError, ValueError):
            continue
        if created and created >= start:
            requests += 1
            try:
                tokens += max(0, int(data.get("total_tokens") or 0))
            except (TypeError, ValueError):
                continue
    return requests, tokens


def effective_ai_policy(db: Session, organization_id: int) -> dict:
    """Resolve global kill switch, subscription, tenant override and current usage."""
    global_cfg = platform_controls(db)
    subscription, plan = _active_subscription_and_plan(db, organization_id)
    override_enabled, override_limit = _org_override(db, organization_id)
    plan_enabled, plan_limit = _plan_ai_values((plan.entitlements or {}) if plan else {})
    requests, used_tokens = _monthly_usage(db, organization_id)
    limits = [
        value for value in (
            global_cfg["default_monthly_tokens"], plan_limit, override_limit
        ) if isinstance(value, int) and value >= 0
    ]
    limit = min(limits) if limits else None
    reasons = []
    enabled = global_cfg["enabled"]
    if not enabled:
        reasons.append("AI has been disabled platform-wide by Superadmin")
    if subscription is None:
        enabled = False
        reasons.append("The organisation does not have an active AI-eligible subscription")
    if plan_enabled is False:
        enabled = False
        reasons.append("The current subscription plan does not include AI")
    if override_enabled is False:
        enabled = False
        reasons.append("AI has been disabled for this organisation by Superadmin")
    if limit is not None and used_tokens >= limit:
        enabled = False
        reasons.append("The organisation has reached its monthly AI token allowance")
    return {
        "enabled": bool(enabled), "reason": reasons[0] if reasons else None,
        "requests_this_month": requests, "tokens_this_month": used_tokens,
        "monthly_token_limit": limit, "remaining_tokens": max(0, limit - used_tokens) if limit is not None else None,
        "subscription_status": subscription.status if subscription else "inactive",
        "plan_code": plan.code if plan else None,
        "platform_enabled": global_cfg["enabled"],
        "override_enabled": override_enabled,
    }


def enforce_ai_access(db: Session, organization_id: int) -> dict:
    policy = effective_ai_policy(db, organization_id)
    if not policy["enabled"]:
        status = 503 if not policy["platform_enabled"] else 403
        raise HTTPException(status, policy["reason"] or "OneCore AI is not available for this organisation")
    return policy


def enforce_platform_ai_access(db: Session):
    if not platform_ai_enabled(db):
        raise HTTPException(503, "OneCore AI is temporarily disabled by platform administration")
