"""Effective workspace access: subscription modules intersected with membership role and branch scope.

This endpoint is the UI's source of truth. It does not replace endpoint-level
authorization; business APIs must continue enforcing their own permissions.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import Branch, User
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import ALL_TENANT_MODULES, ROLE_PERMISSIONS, branch_scope_ids, has_effective_permission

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
        # Treat naive DB datetimes as UTC; an expired term is not an entitlement.
        end = row.ends_at
        if end is not None:
            if end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
            if end <= now:
                continue
        plan = db.get(SubscriptionPlan, row.plan_id)
        if plan and plan.is_active:
            return row, plan
    return None, None


@router.get("/access")
def workspace_access(
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    role = (membership.role or "").lower()
    subscription, plan = _active_subscription(db, membership.organization_id)
    entitlements = _entitled_modules(plan.entitlements if plan else None)
    allowed_modules = {
        module for module in ALL_TENANT_MODULES
        if module in entitlements and has_effective_permission(db, membership, module, "read")
    }
    if role in {"org_admin", "branch_admin"}:
        allowed_modules.add("customer-admin")
    if role == "org_admin":
        allowed_modules.add("permissions")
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
        "policy": "subscription_entitlements_intersected_with_role_and_member_permissions",
    }
