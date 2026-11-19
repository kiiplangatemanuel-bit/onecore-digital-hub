"""Root-Superadmin controls and aggregate reporting for OneCore AI usage."""
from datetime import datetime, timezone
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, Organization, Record, User
from app.core.platform_catalog_models import PlatformGlobalConfig, TenantEntitlement
from app.core.security import require_root_superadmin
from app.services.ai_usage_policy import (
    GLOBAL_KEY, ORG_KEY, effective_ai_policy, platform_controls,
)

router = APIRouter(prefix="/api/v1/ai-usage-admin", tags=["superadmin-ai-usage"])


class PlatformAIControlsIn(BaseModel):
    enabled: bool
    default_monthly_tokens: int | None = Field(default=None, ge=0, le=1_000_000_000)
    reason: str = Field(min_length=3, max_length=500)


class OrganizationAIControlsIn(BaseModel):
    enabled: bool
    monthly_tokens: int | None = Field(default=None, ge=0, le=1_000_000_000)
    reason: str = Field(min_length=3, max_length=500)


def _audit(db, user, action: str, resource_type: str, resource_id: str, reason: str):
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=None, action=action,
        resource_type=resource_type, resource_id=str(resource_id),
        detail=reason.strip()[:500],
    ))


@router.get("/overview")
def ai_usage_overview(user: User = Depends(require_root_superadmin), db: Session = Depends(get_db)):
    # The root guard runs first. This trusted context is restricted to aggregate
    # AI usage and the existing organisation/entitlement models.
    db.execute(text("SELECT set_config('app.ai_worker', 'true', true)"))
    organizations = db.query(Organization).order_by(Organization.name.asc()).limit(1000).all()
    items = []
    total_requests = total_tokens = 0
    for organization in organizations:
        policy = effective_ai_policy(db, organization.id)
        total_requests += policy["requests_this_month"]
        total_tokens += policy["tokens_this_month"]
        items.append({
            "organization_id": organization.id, "organization_name": organization.name,
            "organization_active": bool(organization.is_active),
            **policy,
        })
    return {
        "platform": platform_controls(db),
        "organizations": items,
        "organization_count": len(items),
        "requests_this_month": total_requests,
        "tokens_this_month": total_tokens,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.put("/platform")
def update_platform_ai_controls(payload: PlatformAIControlsIn,
                                user: User = Depends(require_root_superadmin),
                                db: Session = Depends(get_db)):
    latest = db.query(func.max(PlatformGlobalConfig.version)).filter_by(config_key=GLOBAL_KEY).scalar() or 0
    db.query(PlatformGlobalConfig).filter_by(config_key=GLOBAL_KEY, is_current=True).update({"is_current": False})
    value = {
        "enabled": payload.enabled,
        "default_monthly_tokens": payload.default_monthly_tokens,
        "reason": payload.reason.strip(),
    }
    row = PlatformGlobalConfig(
        config_key=GLOBAL_KEY, version=latest + 1, value=value,
        reason=payload.reason.strip(), is_current=True, created_by_user_id=user.id,
    )
    db.add(row)
    _audit(db, user, "onecore_ai.platform_controls_updated", "ai_platform", "global", payload.reason)
    db.commit()
    return {"platform": value, "version": row.version}


@router.put("/organizations/{organization_id}")
def update_organization_ai_controls(organization_id: int, payload: OrganizationAIControlsIn,
                                    user: User = Depends(require_root_superadmin),
                                    db: Session = Depends(get_db)):
    organization = db.query(Organization).filter_by(id=organization_id).first()
    if not organization:
        raise HTTPException(404, "Organization not found")
    row = db.query(TenantEntitlement).filter_by(
        organization_id=organization_id, entitlement_key=ORG_KEY
    ).with_for_update().first()
    now = datetime.now(timezone.utc)
    if row is None:
        row = TenantEntitlement(
            organization_id=organization_id, entitlement_key=ORG_KEY,
            enabled=payload.enabled, limit_value=payload.monthly_tokens,
            source="manual", reason=payload.reason.strip(),
            starts_at=now, expires_at=None, created_by_user_id=user.id,
        )
        db.add(row)
    else:
        row.enabled = payload.enabled
        row.limit_value = payload.monthly_tokens
        row.source = "manual"
        row.reason = payload.reason.strip()
        row.starts_at = now
        row.expires_at = None
        row.updated_at = now
    _audit(db, user, "onecore_ai.organization_controls_updated", "organization",
           str(organization_id), payload.reason)
    db.commit()
    return {
        "organization_id": organization_id, "enabled": row.enabled,
        "monthly_tokens": row.limit_value, "reason": row.reason,
    }
