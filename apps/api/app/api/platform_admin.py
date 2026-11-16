"""Restricted OneCore platform administration APIs."""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, Membership, Organization, User
from app.core.identity_models import PlatformPermissionOverride
from app.core.platform_control_models import PlatformFeatureFlag
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPayment, SubscriptionPlan
from app.core.security import (require_root_superadmin, require_platform_permission, platform_permissions_for_role, platform_permissions_for_user, PLATFORM_PERMISSION_CATALOG)

router = APIRouter(prefix="/api/v1/admin/platform", tags=["platform administration"])

# Platform roles are application-level privileges, separate from tenant membership roles.
# Only Root Superadmin can assign enabled roles. MFA is enforced by the existing security.py policy;
# permission overrides are persisted in the identity schema and are separately audited.
PLATFORM_ROLE_CATALOG = [
    {"code": "root_superadmin", "name": "Root Superadmin", "scope": "Platform-wide governance and emergency authority; assigned only through secure bootstrap.", "assignable": False},
    {"code": "platform_admin", "name": "Platform Admin", "scope": "General platform operations, customer lifecycle and commercial administration.", "assignable": True},
    {"code": "security_admin", "name": "Security Admin", "scope": "Trust and security portal review workflows and security governance.", "assignable": True},
    {"code": "cms_admin", "name": "CMS Admin", "scope": "Platform notices, announcements and two-person publishing workflows.", "assignable": True},
    {"code": "support_admin", "name": "Support Admin", "scope": "Support queue administration within support-specific authorization boundaries.", "assignable": True},
    {"code": "developer_api_admin", "name": "Developer/API Admin", "scope": "Developer verification, API governance and integration administration.", "assignable": True},
    {"code": "maintenance_admin", "name": "Maintenance Admin", "scope": "Maintenance windows and service operations.", "assignable": True},
    {"code": "incident_commander", "name": "Incident Commander", "scope": "Incident coordination, escalation and response.", "assignable": True},
    {"code": "release_manager", "name": "Release Manager", "scope": "Release coordination, approvals and rollout governance.", "assignable": True},
    {"code": "analytics_admin", "name": "Analytics Admin", "scope": "Privacy-preserving platform analytics and reporting.", "assignable": True},
    {"code": "recruitment_admin", "name": "Recruitment Admin", "scope": "Careers and recruitment portal workflow administration.", "assignable": True},
]
PLATFORM_ROLE_CODES = tuple(role["code"] for role in PLATFORM_ROLE_CATALOG)


class PlatformRoleIn(BaseModel):
    platform_role: Literal[
        "platform_admin", "security_admin", "cms_admin", "support_admin",
        "developer_api_admin", "maintenance_admin", "incident_commander",
        "release_manager", "analytics_admin", "recruitment_admin",
    ]
    reason: str = Field(min_length=3, max_length=500)


class PlatformPermissionOverrideIn(BaseModel):
    permission: str = Field(min_length=3, max_length=120)
    effect: Literal["grant", "revoke", "inherit"]
    reason: str = Field(min_length=3, max_length=500)


def _audit(db, actor, org_id, action, kind, resource_id, detail=""):
    db.add(AuditEvent(actor_user_id=actor.id, organization_id=org_id, action=action,
                      resource_type=kind, resource_id=str(resource_id), detail=detail))


def _org(row, members=0):
    return {"id": row.id, "name": row.name, "slug": row.slug, "industry": row.industry,
            "country": row.country, "currency": row.currency, "is_active": row.is_active,
            "created_at": row.created_at.isoformat(), "member_count": members}


def _user(row, membership_count=0):
    return {"id": row.id, "email": row.email, "full_name": row.full_name,
            "platform_role": row.platform_role, "is_active": row.is_active,
            "created_at": row.created_at.isoformat(), "organization_count": membership_count}



@router.get("/roles")
def list_platform_roles(user: User = Depends(require_platform_permission("identity.roles.read"))):
    """Return the supported privileged roles without exposing tenant membership roles."""
    return [{**role, "permissions": sorted(platform_permissions_for_role(role["code"]))} for role in PLATFORM_ROLE_CATALOG]


@router.get("/permissions/me")
def get_my_platform_permissions(
    user: User = Depends(require_platform_permission("dashboard.read")),
    db: Session = Depends(get_db),
):
    """Return the authenticated administrator role and its effective allow-list."""
    permissions = sorted(platform_permissions_for_user(user, db))
    return {"platform_role": user.platform_role, "permissions": permissions, "root": "*" in permissions}


@router.get("/users/{user_id}/permissions")
def get_user_platform_permissions(
    user_id: int,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    """Root-only inspection of role defaults and individual permission overrides."""
    target = db.query(User).filter_by(id=user_id).first()
    if not target:
        raise HTTPException(404, "User not found")
    overrides = db.query(PlatformPermissionOverride).filter_by(user_id=user_id).order_by(
        PlatformPermissionOverride.permission
    ).all()
    return {
        "user_id": target.id,
        "platform_role": target.platform_role,
        "role_permissions": sorted(platform_permissions_for_role(target.platform_role)),
        "effective_permissions": sorted(platform_permissions_for_user(target, db)),
        "overrides": [
            {"permission": item.permission, "effect": item.effect, "reason": item.reason,
             "granted_by_user_id": item.granted_by_user_id,
             "updated_at": item.updated_at.isoformat()}
            for item in overrides
        ],
    }


@router.put("/users/{user_id}/permissions")
def set_user_platform_permission_override(
    user_id: int,
    payload: PlatformPermissionOverrideIn,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    """Root-only grant, revoke or inherit a permission, with reason and audit evidence."""
    permission = payload.permission.strip().lower()
    if permission not in PLATFORM_PERMISSION_CATALOG:
        raise HTTPException(422, "Unknown platform permission")
    target = db.query(User).filter_by(id=user_id).with_for_update().first()
    if not target:
        raise HTTPException(404, "User not found")
    if target.id == user.id:
        raise HTTPException(409, "You cannot override your own Root Superadmin permissions")
    if target.platform_role == "root_superadmin":
        raise HTTPException(409, "Root Superadmin permissions are immutable")
    override = db.query(PlatformPermissionOverride).filter_by(
        user_id=target.id, permission=permission
    ).with_for_update().first()
    previous = override.effect if override else "inherit"
    if payload.effect == "inherit":
        if override:
            db.delete(override)
    elif override:
        override.effect = payload.effect
        override.reason = payload.reason.strip()
        override.granted_by_user_id = user.id
    else:
        db.add(PlatformPermissionOverride(
            user_id=target.id, permission=permission, effect=payload.effect,
            reason=payload.reason.strip(), granted_by_user_id=user.id,
        ))
    target.auth_version = (target.auth_version or 0) + 1
    _audit(
        db, user, None, "platform.user_permission_override_changed", "user", target.id,
        f"permission={permission};from={previous};to={payload.effect};reason={payload.reason.strip()}",
    )
    db.commit()
    db.refresh(target)
    return {
        "user_id": target.id,
        "permission": permission,
        "effect": payload.effect,
        "effective_permissions": sorted(platform_permissions_for_user(target, db)),
        "auth_version": target.auth_version,
    }



@router.patch("/users/{user_id}/role")
def set_platform_user_role(
    user_id: int,
    payload: PlatformRoleIn,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    """Root-only role assignment. auth_version invalidates every previously issued token."""
    row = db.query(User).filter_by(id=user_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "User not found")
    if row.id == user.id:
        raise HTTPException(409, "You cannot change your own platform role")
    if row.platform_role == "root_superadmin":
        raise HTTPException(409, "Root Superadmin accounts are managed through secure bootstrap")
    if row.platform_role == payload.platform_role:
        return _user(row)
    previous_role = row.platform_role or "none"
    row.platform_role = payload.platform_role
    row.auth_version = (row.auth_version or 0) + 1
    _audit(
        db, user, None, "platform.user_role_changed", "user", row.id,
        f"from={previous_role};to={payload.platform_role};reason={payload.reason.strip()}",
    )
    db.commit()
    db.refresh(row)
    return _user(row)


@router.get("/overview")
def platform_overview(user: User = Depends(require_platform_permission("dashboard.read")), db: Session = Depends(get_db)):
    permissions = platform_permissions_for_role(user.platform_role)
    result = {
        "users": db.query(func.count(User.id)).scalar() or 0,
        "active_users": db.query(func.count(User.id)).filter_by(is_active=True).scalar() or 0,
        "organizations": db.query(func.count(Organization.id)).scalar() or 0,
        "active_organizations": db.query(func.count(Organization.id)).filter_by(is_active=True).scalar() or 0,
        "memberships": db.query(func.count(Membership.id)).filter_by(is_active=True).scalar() or 0,
        "recent_audit_events": db.query(func.count(AuditEvent.id)).filter(
            AuditEvent.created_at >= datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        ).scalar() or 0,
    }
    # Financial metrics are returned only to roles explicitly granted subscription access.
    if "*" in permissions or "subscriptions.read" in permissions or "payments.read" in permissions:
        result["pending_subscription_payments"] = db.query(func.count(SubscriptionPayment.id)).filter_by(status="pending_verification").scalar() or 0
        result["active_subscriptions"] = db.query(func.count(OrganizationSubscription.id)).filter_by(status="active").scalar() or 0
    return result


@router.get("/organizations")
def list_platform_organizations(q: str = Query(default="", max_length=120),
                                active: bool | None = None, limit: int = Query(default=100, ge=1, le=500),
                                user: User = Depends(require_platform_permission("organizations.read")), db: Session = Depends(get_db)):
    query = db.query(Organization)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(Organization.name.ilike(term), Organization.slug.ilike(term)))
    if active is not None:
        query = query.filter_by(is_active=active)
    rows = query.order_by(Organization.created_at.desc()).limit(limit).all()
    counts = dict(db.query(Membership.organization_id, func.count(Membership.id)).filter(
        Membership.is_active.is_(True), Membership.organization_id.in_([x.id for x in rows])
    ).group_by(Membership.organization_id).all()) if rows else {}
    return [_org(x, counts.get(x.id, 0)) for x in rows]


class OrganizationStatusIn(BaseModel):
    is_active: bool
    reason: str = Field(min_length=3, max_length=500)


@router.patch("/organizations/{organization_id}/status")
def set_organization_status(organization_id: int, payload: OrganizationStatusIn,
                             user: User = Depends(require_platform_permission("organizations.manage")), db: Session = Depends(get_db)):
    row = db.query(Organization).filter_by(id=organization_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Organization not found")
    if row.is_active == payload.is_active:
        return _org(row)
    row.is_active = payload.is_active
    _audit(db, user, row.id, "platform.organization_status_changed", "organization", row.id,
           f"is_active={payload.is_active};reason={payload.reason.strip()}")
    db.commit(); db.refresh(row)
    return _org(row)


@router.get("/users")
def list_platform_users(q: str = Query(default="", max_length=120),
                        active: bool | None = None, limit: int = Query(default=100, ge=1, le=500),
                        user: User = Depends(require_platform_permission("identity.users.read")), db: Session = Depends(get_db)):
    query = db.query(User)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(User.email.ilike(term), User.full_name.ilike(term)))
    if active is not None:
        query = query.filter_by(is_active=active)
    rows = query.order_by(User.created_at.desc()).limit(limit).all()
    counts = dict(db.query(Membership.user_id, func.count(Membership.id)).filter(
        Membership.is_active.is_(True), Membership.user_id.in_([x.id for x in rows])
    ).group_by(Membership.user_id).all()) if rows else {}
    return [_user(x, counts.get(x.id, 0)) for x in rows]


class UserStatusIn(BaseModel):
    is_active: bool
    reason: str = Field(min_length=3, max_length=500)


@router.patch("/users/{user_id}/status")
def set_user_status(user_id: int, payload: UserStatusIn,
                    user: User = Depends(require_platform_permission("identity.users.manage")), db: Session = Depends(get_db)):
    row = db.query(User).filter_by(id=user_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "User not found")
    if row.id == user.id and not payload.is_active:
        raise HTTPException(409, "You cannot deactivate your own active administrator account")
    if row.platform_role == "root_superadmin":
        raise HTTPException(403, "Root Superadmin accounts cannot be suspended through this endpoint")
    if row.platform_role == "platform_admin" and user.platform_role != "root_superadmin":
        raise HTTPException(403, "Only a Root Superadmin can suspend another platform administrator")
    if row.is_active != payload.is_active:
        row.is_active = payload.is_active
        row.auth_version = (row.auth_version or 0) + 1
        _audit(db, user, None, "platform.user_status_changed", "user", row.id,
               f"is_active={payload.is_active};reason={payload.reason.strip()}")
        db.commit(); db.refresh(row)
    return _user(row)


@router.get("/audit")
def platform_audit(q: str = Query(default="", max_length=120),
                   limit: int = Query(default=200, ge=1, le=500),
                   user: User = Depends(require_platform_permission("audit.read")), db: Session = Depends(get_db)):
    query = db.query(AuditEvent)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(AuditEvent.action.ilike(term), AuditEvent.resource_type.ilike(term),
                                 AuditEvent.resource_id.ilike(term), AuditEvent.detail.ilike(term)))
    rows = query.order_by(AuditEvent.created_at.desc()).limit(limit).all()
    return [{"id": x.id, "organization_id": x.organization_id, "actor_user_id": x.actor_user_id,
             "action": x.action, "resource_type": x.resource_type, "resource_id": x.resource_id,
             "detail": x.detail, "created_at": x.created_at.isoformat()} for x in rows]


@router.get("/subscriptions")
def list_platform_subscriptions(status: str = Query(default="all"),
                                user: User = Depends(require_platform_permission("subscriptions.read")), db: Session = Depends(get_db)):
    query = db.query(OrganizationSubscription)
    if status != "all":
        query = query.filter_by(status=status)
    rows = query.order_by(OrganizationSubscription.created_at.desc()).limit(500).all()
    plans = {x.id: x for x in db.query(SubscriptionPlan).filter(
        SubscriptionPlan.id.in_([r.plan_id for r in rows])).all()} if rows else {}
    orgs = {x.id: x for x in db.query(Organization).filter(
        Organization.id.in_([r.organization_id for r in rows])).all()} if rows else {}
    return [{"id": x.id, "organization_id": x.organization_id,
             "organization": orgs[x.organization_id].name if x.organization_id in orgs else "Unknown",
             "plan": plans[x.plan_id].name if x.plan_id in plans else "Unknown",
             "status": x.status, "starts_at": x.starts_at.isoformat() if x.starts_at else None,
             "ends_at": x.ends_at.isoformat() if x.ends_at else None,
             "created_at": x.created_at.isoformat()} for x in rows]


class PlanIn(BaseModel):
    code: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=4000)
    amount: Decimal = Field(ge=0, le=100000000)
    currency: str = Field(default="KES", pattern=r"^[A-Z]{3}$")
    interval: Literal["monthly", "yearly"] = "monthly"
    entitlements: dict = Field(default_factory=dict)
    is_active: bool = True


def _plan(row):
    return {"id": row.id, "code": row.code, "name": row.name, "description": row.description,
            "amount": str(row.amount), "currency": row.currency, "interval": row.interval,
            "entitlements": row.entitlements or {}, "is_active": row.is_active}


@router.get("/subscription-plans")
def admin_list_plans(user: User = Depends(require_platform_permission("subscriptions.manage")), db: Session = Depends(get_db)):
    return [_plan(x) for x in db.query(SubscriptionPlan).order_by(SubscriptionPlan.created_at.desc()).all()]


@router.post("/subscription-plans", status_code=201)
def create_plan(payload: PlanIn, user: User = Depends(require_platform_permission("subscriptions.manage")), db: Session = Depends(get_db)):
    if db.query(SubscriptionPlan).filter_by(code=payload.code).first():
        raise HTTPException(409, "A plan with this code already exists")
    row = SubscriptionPlan(**payload.model_dump())
    db.add(row)
    _audit(db, user, None, "platform.subscription_plan_created", "subscription_plan", payload.code)
    db.commit(); db.refresh(row)
    return _plan(row)


@router.patch("/subscription-plans/{plan_id}")
def update_plan(plan_id: int, payload: PlanIn, user: User = Depends(require_platform_permission("subscriptions.manage")), db: Session = Depends(get_db)):
    row = db.query(SubscriptionPlan).filter_by(id=plan_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Subscription plan not found")
    if row.code != payload.code and db.query(SubscriptionPlan).filter_by(code=payload.code).first():
        raise HTTPException(409, "A plan with this code already exists")
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    _audit(db, user, None, "platform.subscription_plan_updated", "subscription_plan", row.id, row.code)
    db.commit(); db.refresh(row)
    return _plan(row)


class PlatformFeatureFlagIn(BaseModel):
    flag_key: str = Field(min_length=3, max_length=120, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=1000)
    scope_type: Literal["global", "product", "module", "tenant", "user", "developer"] = "global"
    scope_id: str = Field(default="", max_length=120)
    is_enabled: bool = False
    rollout_percentage: int = Field(default=100, ge=0, le=100)
    conditions: dict = Field(default_factory=dict)
    starts_at: datetime | None = None
    expires_at: datetime | None = None
    reason: str = Field(min_length=3, max_length=500)

    @classmethod
    def model_validate(cls, obj, *args, **kwargs):
        result = super().model_validate(obj, *args, **kwargs)
        if result.scope_type == "global" and result.scope_id:
            raise ValueError("Global flags must have an empty scope_id")
        if result.scope_type != "global" and not result.scope_id.strip():
            raise ValueError("Scoped flags require a scope_id")
        if result.starts_at and result.expires_at and result.expires_at <= result.starts_at:
            raise ValueError("expires_at must be later than starts_at")
        unknown = set(result.conditions) - {"countries", "plans"}
        if unknown:
            raise ValueError("Only country and subscription-plan conditions are supported")
        for key in ("countries", "plans"):
            values = result.conditions.get(key, [])
            if not isinstance(values, list) or any(not isinstance(value, str) or not value.strip() for value in values):
                raise ValueError(f"{key} must be a list of non-empty strings")
        return result


def _feature_flag(row):
    return {
        "id": row.id, "flag_key": row.flag_key, "name": row.name,
        "description": row.description, "scope_type": row.scope_type,
        "scope_id": row.scope_id, "is_enabled": row.is_enabled,
        "rollout_percentage": row.rollout_percentage, "conditions": row.conditions or {},
        "starts_at": row.starts_at.isoformat() if row.starts_at else None,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "reason": row.reason, "updated_by_user_id": row.updated_by_user_id,
        "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
    }


@router.get("/feature-flags")
def list_platform_feature_flags(
    user: User = Depends(require_platform_permission("feature_flags.read")),
    db: Session = Depends(get_db),
):
    rows = db.query(PlatformFeatureFlag).order_by(
        PlatformFeatureFlag.flag_key, PlatformFeatureFlag.scope_type, PlatformFeatureFlag.scope_id
    ).limit(1000).all()
    return [_feature_flag(row) for row in rows]


@router.post("/feature-flags", status_code=201)
def create_platform_feature_flag(
    payload: PlatformFeatureFlagIn,
    user: User = Depends(require_platform_permission("feature_flags.manage")),
    db: Session = Depends(get_db),
):
    values = payload.model_dump()
    values["flag_key"] = values["flag_key"].strip().lower()
    values["scope_id"] = values["scope_id"].strip()
    if db.query(PlatformFeatureFlag).filter_by(
        flag_key=values["flag_key"], scope_type=values["scope_type"], scope_id=values["scope_id"]
    ).first():
        raise HTTPException(409, "A feature flag already exists for this key and scope")
    row = PlatformFeatureFlag(**values, updated_by_user_id=user.id)
    db.add(row)
    _audit(db, user, None, "platform.feature_flag_created", "feature_flag", values["flag_key"],
           f"scope={values['scope_type']}:{values['scope_id']};enabled={values['is_enabled']};rollout={values['rollout_percentage']};reason={values['reason']}")
    db.commit()
    db.refresh(row)
    return _feature_flag(row)


@router.patch("/feature-flags/{flag_id}")
def update_platform_feature_flag(
    flag_id: int,
    payload: PlatformFeatureFlagIn,
    user: User = Depends(require_platform_permission("feature_flags.manage")),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformFeatureFlag).filter_by(id=flag_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Feature flag not found")
    values = payload.model_dump()
    values["flag_key"] = values["flag_key"].strip().lower()
    values["scope_id"] = values["scope_id"].strip()
    duplicate = db.query(PlatformFeatureFlag).filter(
        PlatformFeatureFlag.id != flag_id,
        PlatformFeatureFlag.flag_key == values["flag_key"],
        PlatformFeatureFlag.scope_type == values["scope_type"],
        PlatformFeatureFlag.scope_id == values["scope_id"],
    ).first()
    if duplicate:
        raise HTTPException(409, "A feature flag already exists for this key and scope")
    previous = f"{row.flag_key}:{row.scope_type}:{row.scope_id}:enabled={row.is_enabled}:rollout={row.rollout_percentage}"
    for key, value in values.items():
        setattr(row, key, value)
    row.updated_by_user_id = user.id
    _audit(db, user, None, "platform.feature_flag_updated", "feature_flag", row.id,
           f"from={previous};to={row.flag_key}:{row.scope_type}:{row.scope_id}:enabled={row.is_enabled}:rollout={row.rollout_percentage};reason={row.reason}")
    db.commit()
    db.refresh(row)
    return _feature_flag(row)
