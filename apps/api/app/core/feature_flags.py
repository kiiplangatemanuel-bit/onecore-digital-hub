"""Deterministic evaluation of centrally managed feature flags."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.platform_control_models import PlatformFeatureFlag


_SCOPE_ORDER = {"global": 0, "product": 1, "module": 2, "tenant": 3, "developer": 4, "user": 5}


def _matches_conditions(flag: PlatformFeatureFlag, *, country: str | None, plan_code: str | None) -> bool:
    conditions = flag.conditions or {}
    countries = conditions.get("countries")
    plans = conditions.get("plans")
    if countries and (not country or country.upper() not in {str(value).upper() for value in countries}):
        return False
    if plans and (not plan_code or plan_code not in {str(value) for value in plans}):
        return False
    return True


def _in_rollout(flag: PlatformFeatureFlag, subject: str) -> bool:
    if flag.rollout_percentage <= 0:
        return False
    if flag.rollout_percentage >= 100:
        return True
    digest = hashlib.sha256(f"{flag.flag_key}:{flag.scope_type}:{flag.scope_id}:{subject}".encode()).hexdigest()
    return int(digest[:8], 16) % 100 < flag.rollout_percentage


def is_feature_enabled(
    db: Session,
    flag_key: str,
    *,
    user_id: int | None = None,
    tenant_id: int | None = None,
    product: str | None = None,
    module: str | None = None,
    developer_id: int | None = None,
    country: str | None = None,
    plan_code: str | None = None,
    now: datetime | None = None,
) -> bool:
    """Resolve the most-specific matching flag; disabled overrides beat global defaults."""
    moment = now or datetime.now(timezone.utc)
    candidates = db.query(PlatformFeatureFlag).filter_by(flag_key=flag_key).all()
    ids = {
        "product": product,
        "module": module,
        "tenant": str(tenant_id) if tenant_id is not None else None,
        "developer": str(developer_id) if developer_id is not None else None,
        "user": str(user_id) if user_id is not None else None,
        "global": "",
    }
    matching = [
        flag for flag in candidates
        if flag.scope_type in ids
        and ids[flag.scope_type] is not None
        and flag.scope_id == ids[flag.scope_type]
        and (flag.starts_at is None or flag.starts_at <= moment)
        and (flag.expires_at is None or flag.expires_at > moment)
        and _matches_conditions(flag, country=country, plan_code=plan_code)
    ]
    if not matching:
        return False
    flag = max(matching, key=lambda item: (_SCOPE_ORDER[item.scope_type], item.updated_at or item.created_at))
    if not flag.is_enabled:
        return False
    # Rollout cohorts must follow the selected flag scope. A tenant-scoped
    # flag must be stable for the tenant even when the caller supplies a user ID;
    # developer/product/module scopes follow their own stable identifier too.
    subject_by_scope = {
        "global": user_id if user_id is not None else tenant_id if tenant_id is not None else developer_id if developer_id is not None else "global",
        "product": product,
        "module": module,
        "tenant": tenant_id,
        "developer": developer_id,
        "user": user_id,
    }
    subject = subject_by_scope[flag.scope_type]
    if subject is None:
        return False
    return _in_rollout(flag, str(subject))
