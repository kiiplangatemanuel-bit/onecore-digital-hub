"""Effective workspace access: subscription modules intersected with membership role and branch scope.

This endpoint is the UI's source of truth. It does not replace endpoint-level
authorization; business APIs must continue enforcing their own permissions.
"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, Branch, Organization, Record, User
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.platform_catalog_models import PlatformModule
from app.core.module_registry import MODULE_BY_KEY, grouped_module_catalog
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import ALL_TENANT_MODULES, ROLE_PERMISSIONS, branch_scope_ids, has_effective_permission
from app.core.tenancy import _has_active_module_entitlement

router = APIRouter(prefix="/api/v1/workspace", tags=["workspace access"])

ALWAYS_AVAILABLE = {"support", "customer-admin"}
PLATFORM_ROLES = {"root_superadmin", "platform_admin"}


def _entitled_modules(entitlements: dict | None) -> set[str]:
    """Read an explicit module allow-list; absent/invalid lists fail closed."""
    value = (entitlements or {}).get("modules", (entitlements or {}).get("module_keys"))
    if value == "*":
        return set(ALL_TENANT_MODULES)
    if isinstance(value, dict):
        return {str(key).strip().lower() for key, enabled in value.items() if enabled is True}
    if isinstance(value, list):
        return {str(item).strip().lower() for item in value if isinstance(item, str) and item.strip()}
    return set()


def _active_subscription(db: Session, organization_id: int):
    now = datetime.now(timezone.utc)
    rows = db.query(OrganizationSubscription).filter(
        OrganizationSubscription.organization_id == organization_id,
        OrganizationSubscription.status.in_(("active", "trialing")),
    ).order_by(OrganizationSubscription.created_at.desc()).all()
    for row in rows:
        # Match the API entitlement guard: a future-dated subscription is not
        # active yet, and a naive database timestamp is interpreted as UTC.
        start = row.starts_at
        end = row.ends_at
        if start is not None and start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if end is not None and end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        if (start is not None and start > now) or (end is not None and end <= now):
            continue
        plan = db.get(SubscriptionPlan, row.plan_id)
        if plan and plan.is_active:
            return row, plan
    return None, None



class OrganizationProfileUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    industry: str | None = Field(default=None, min_length=2, max_length=100)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    timezone: str | None = Field(default=None, min_length=1, max_length=80)
    mfa_required: bool | None = None

    @field_validator("name", "industry", "country", "currency", "timezone", mode="before")
    @classmethod
    def normalize_profile_strings(cls, value):
        if value is None:
            return value
        if not isinstance(value, str):
            raise ValueError("Organization profile fields must be strings")
        value = value.strip()
        if not value:
            raise ValueError("Organization profile fields cannot be blank")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value):
        if value is None:
            return value
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Timezone must be a valid IANA timezone") from exc
        return value


@router.get("/organization")
def get_organization_profile(membership=Depends(active_membership), db: Session = Depends(get_db)):
    _require_org_admin(membership)
    organization = db.get(Organization, membership.organization_id)
    if organization is None or not organization.is_active:
        raise HTTPException(404, "Organization not found")
    return {
        "id": organization.id, "name": organization.name, "slug": organization.slug,
        "industry": organization.industry, "country": organization.country,
        "currency": organization.currency, "timezone": organization.timezone,
        "mfa_required": bool(organization.mfa_required),
        "created_at": organization.created_at.isoformat(),
    }


@router.put("/organization")
def update_organization_profile(
    payload: OrganizationProfileUpdateIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    organization = db.query(Organization).filter_by(
        id=membership.organization_id, is_active=True
    ).with_for_update().first()
    if organization is None:
        raise HTTPException(404, "Organization not found")
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(422, "Provide at least one organization profile field to update")
    before = {key: getattr(organization, key) for key in changes}
    for key, value in changes.items():
        setattr(organization, key, value.strip() if isinstance(value, str) else value)
    db.flush()
    after = {key: getattr(organization, key) for key in changes}
    changed = {key: {"from": before[key], "to": after[key]} for key in changes if before[key] != after[key]}
    if changed:
        db.add(AuditEvent(
            actor_user_id=user.id, organization_id=organization.id,
            action="workspace.organization_security_setting_updated" if "mfa_required" in changed else "workspace.organization_profile_updated",
            resource_type="organization", resource_id=str(organization.id),
            detail=str(changed),
        ))
    db.commit()
    db.refresh(organization)
    return {
        "id": organization.id, "name": organization.name, "slug": organization.slug,
        "industry": organization.industry, "country": organization.country,
        "currency": organization.currency, "timezone": organization.timezone,
        "mfa_required": bool(organization.mfa_required),
        "updated": bool(changed),
    }


class ModuleActivationIn(BaseModel):
    modules: list[str] = Field(default_factory=list, max_length=100)


def _organization_module_activation(db: Session, organization_id: int, entitled: set[str]) -> set[str]:
    row = db.query(Record).filter_by(
        organization_id=organization_id, module_key="customer-admin",
        record_type="module_activation", branch_id=None,
    ).first()
    if row is None:
        return set(entitled)
    configured = (row.data or {}).get("enabled_modules", [])
    if not isinstance(configured, list):
        return set()
    return set(configured) & set(entitled)


def _role_administration_modules(role: str) -> set[str]:
    """Organization-wide administration screens belong only to org_admin."""
    if (role or "").lower() == "org_admin":
        return {"customer-admin", "permissions"}
    return set()


def _require_org_admin(membership):
    if (membership.role or "").lower() != "org_admin":
        raise HTTPException(403, "Organization administrator role required")


@router.get("/audit")
def get_organization_audit(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=100000),
    action: str | None = Query(default=None, max_length=120),
    resource_type: str | None = Query(default=None, max_length=80),
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    query = db.query(AuditEvent).filter_by(organization_id=membership.organization_id)
    if action:
        query = query.filter(AuditEvent.action == action.strip())
    if resource_type:
        query = query.filter(AuditEvent.resource_type == resource_type.strip())
    rows = query.order_by(AuditEvent.id.desc()).offset(offset).limit(limit).all()
    return [
        {
            "id": row.id, "actor_user_id": row.actor_user_id, "action": row.action,
            "resource_type": row.resource_type, "resource_id": row.resource_id,
            "detail": row.detail, "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


@router.get("/modules/catalog")
def get_organization_module_catalog(
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Return canonical groups with independent entitlement, activation and user access flags."""
    _require_org_admin(membership)
    entitled = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, membership.organization_id, module)
    }
    enabled = _organization_module_activation(db, membership.organization_id, entitled)
    readable = {
        module for module in enabled
        if has_effective_permission(db, membership, module, "read")
    }
    platform_rows = db.query(PlatformModule).filter(
        PlatformModule.module_key.in_(list(ALL_TENANT_MODULES))
    ).all()
    platform_status = {row.module_key: row.status for row in platform_rows}
    return {
        "groups": grouped_module_catalog(entitled, enabled, readable, platform_status),
        "access_model": {
            "entitlement": "platform_subscription_or_superadmin_grant",
            "organization_activation": "organization_admin_configuration",
            "user_permission": "membership_role_and_individual_override",
            "module_activation_grants_user_access": False,
        },
    }


@router.get("/modules")
def list_organization_modules(membership=Depends(active_membership), db: Session = Depends(get_db)):
    _require_org_admin(membership)
    subscription, plan = _active_subscription(db, membership.organization_id)
    entitled = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, membership.organization_id, module)
    }
    enabled = _organization_module_activation(db, membership.organization_id, entitled)
    return {
        "subscription_status": subscription.status if subscription else "no_active_subscription",
        "plan_code": plan.code if plan else None,
        "entitled_modules": sorted(entitled),
        "enabled_modules": sorted(enabled),
        "available_to_activate": sorted(entitled - enabled),
        "not_entitled": sorted(set(ALL_TENANT_MODULES) - entitled),
    }


@router.put("/modules")
def replace_organization_modules(payload: ModuleActivationIn, membership=Depends(active_membership),
                                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_org_admin(membership)
    normalized = [value.strip().lower() for value in payload.modules]
    if any(not value for value in normalized) or len(normalized) != len(set(normalized)):
        raise HTTPException(422, "Module keys must be non-empty and unique")
    subscription, plan = _active_subscription(db, membership.organization_id)
    entitled = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, membership.organization_id, module)
    }
    requested = set(normalized)
    unsupported = requested - entitled
    if unsupported:
        raise HTTPException(403, f"Modules are not included in the active subscription: {', '.join(sorted(unsupported))}")
    missing_dependencies = {
        dependency
        for module in requested
        for dependency in MODULE_BY_KEY[module]["dependencies"]
        if dependency not in requested
    }
    if missing_dependencies:
        raise HTTPException(422, f"Enable required shared modules first: {', '.join(sorted(missing_dependencies))}")
    # Serialize first-write and update operations per organization.
    db.query(Organization).filter_by(id=membership.organization_id).with_for_update().first()
    row = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="customer-admin",
        record_type="module_activation", branch_id=None,
    ).with_for_update().first()
    if row is None:
        row = Record(organization_id=membership.organization_id, module_key="customer-admin",
                     record_type="module_activation", branch_id=None, created_by=user.id,
                     data={"enabled_modules": sorted(requested), "updated_by_user_id": user.id,
                           "updated_at": datetime.now(timezone.utc).isoformat()})
        db.add(row)
    else:
        row.data = {"enabled_modules": sorted(requested), "updated_by_user_id": user.id,
                    "updated_at": datetime.now(timezone.utc).isoformat()}
    db.flush()
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
                      action="workspace.organization_modules_updated", resource_type="module_activation",
                      resource_id=str(row.id or "new"), detail=f"enabled={','.join(sorted(requested))}"))
    db.commit()
    return {"enabled_modules": sorted(requested), "entitled_modules": sorted(entitled), "updated": True}


@router.get("/access")
def workspace_access(
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    role = (membership.role or "").lower()
    subscription, plan = _active_subscription(db, membership.organization_id)
    entitlements = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, membership.organization_id, module)
    }
    enabled_modules = _organization_module_activation(db, membership.organization_id, entitlements)
    allowed_modules = {
        module for module in ALL_TENANT_MODULES
        if module in enabled_modules and has_effective_permission(db, membership, module, "read")
    }
    allowed_modules.update(_role_administration_modules(role))
    allowed = sorted(allowed_modules | {"support"})

    if user.platform_role in PLATFORM_ROLES:
        allowed = sorted(set(allowed) | {"platform-admin"})

    branch_ids = branch_scope_ids(membership, include_selected=False)
    branch_query = db.query(Branch).filter_by(
        organization_id=membership.organization_id, is_active=True
    )
    if branch_ids is not None:
        branch_query = branch_query.filter(Branch.id.in_(branch_ids)) if branch_ids else branch_query.filter(False)
    branches = branch_query.order_by(Branch.name).all()

    return {
        "organization_id": membership.organization_id,
        "membership_id": membership.id,
        "role": role,
        "platform_role": user.platform_role,
        "subscription": {
            "status": subscription.status if subscription else "no_active_subscription",
            "plan_code": plan.code if plan else None,
            "ends_at": subscription.ends_at.isoformat() if subscription and subscription.ends_at else None,
        },
        "modules": allowed,
        "module_count": len(allowed),
        "branch_scope": "*" if branch_ids is None else branch_ids,
        "branches": [{"id": item.id, "code": item.code, "name": item.name} for item in branches],
        "actions": sorted(ROLE_PERMISSIONS.get(role, set())),
        "policy": "subscription_entitlements_intersected_with_org_module_activation_role_and_member_permissions",
    }
