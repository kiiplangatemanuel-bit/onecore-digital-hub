"""Idempotent initial provisioning for newly activated OneCore tenants.

All writes run in the caller's transaction. Existing role/permission and
subscription entitlement models remain the source of truth; this service only
materializes their initial tenant-scoped state.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.authorization import ROLE_MODULES, ROLE_PERMISSIONS
from app.core.models import (
    AuditEvent, Branch, Membership, Organization, OrganizationRolePermission, Record, User,
)
from app.core.platform_catalog_models import TenantEntitlement
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.security import set_verified_organization_context, set_verified_branch_scope, set_verified_user_context


DEFAULT_BRANCH_CODE = "MAIN"
DEFAULT_BRANCH_NAME = "Head Office"


def _list_values(value):
    if isinstance(value, list):
        return sorted({str(item).strip().lower() for item in value if isinstance(item, str) and item.strip()})
    if isinstance(value, dict):
        return sorted({str(key).strip().lower() for key, enabled in value.items() if enabled is True and str(key).strip()})
    return []



def sync_subscription_entitlements(
    db: Session,
    subscription: OrganizationSubscription,
    plan: SubscriptionPlan,
    actor_user_id: int,
) -> list[str]:
    """Materialize the current plan's entitlements and align their term dates.

    Plan rows are recalculated on renewal or approved plan changes. Explicit
    manual/contract overrides are never modified or removed.
    """
    plan_values = plan.entitlements if isinstance(plan.entitlements, dict) else {}
    snapshot = subscription.commercial_snapshot if isinstance(subscription.commercial_snapshot, dict) else {}
    module_keys = set(_list_values(plan_values.get("modules", plan_values.get("module_keys"))))
    module_keys.update(_list_values(snapshot.get("capability_keys")))
    categories = set(_list_values(plan_values.get("solution_categories", plan_values.get("categories"))))
    categories.update(_list_values(snapshot.get("solution_categories")))
    product_keys = set(_list_values(plan_values.get("products", plan_values.get("product_keys"))))
    entitlement_keys = sorted(module_keys | categories | product_keys)
    if not entitlement_keys:
        raise ValueError("The purchased subscription contains no provisionable entitlements")

    now = datetime.now(timezone.utc)
    existing = {
        row.entitlement_key: row
        for row in db.query(TenantEntitlement).filter_by(
            organization_id=subscription.organization_id
        ).all()
    }
    expected = set(entitlement_keys)
    for key, row in existing.items():
        if row.source == "plan" and key not in expected:
            row.enabled = False
            row.reason = f"Removed from current subscription {subscription.id} / plan {plan.code}"
            row.expires_at = now

    for key in entitlement_keys:
        row = existing.get(key)
        if row is None:
            db.add(TenantEntitlement(
                organization_id=subscription.organization_id, entitlement_key=key,
                enabled=True, source="plan",
                reason=f"Provisioned from subscription {subscription.id} / plan {plan.code}",
                starts_at=subscription.starts_at or now,
                expires_at=subscription.ends_at,
                created_by_user_id=actor_user_id,
            ))
        elif row.source == "plan":
            row.enabled = True
            row.reason = f"Provisioned from subscription {subscription.id} / plan {plan.code}"
            row.starts_at = subscription.starts_at or now
            row.expires_at = subscription.ends_at
            row.created_by_user_id = actor_user_id
    return entitlement_keys

def provision_organization(db: Session, organization_id: int, owner_user_id: int) -> dict:
    """Create the default branch, owner membership, role grants and plan entitlements once.

    The caller must already have validated payment, email verification and company
    review. This function never activates an organization or user by itself.
    """
    organization = db.query(Organization).filter_by(id=organization_id).first()
    if organization is None:
        raise ValueError("Organization does not exist")
    owner = db.query(User).filter_by(
        id=owner_user_id
    ).first()
    if owner is None or organization.owner_user_id != owner_user_id:
        raise ValueError("Provisioning owner does not match the organization owner")
    set_verified_user_context(db, owner_user_id)
    set_verified_organization_context(db, organization_id)

    subscription = db.query(OrganizationSubscription).filter_by(
        organization_id=organization_id, status="active"
    ).order_by(OrganizationSubscription.created_at.desc(), OrganizationSubscription.id.desc()).first()
    if subscription is None:
        raise ValueError("An active subscription is required before organization provisioning")
    plan = db.get(SubscriptionPlan, subscription.plan_id)
    if plan is None or not plan.is_active:
        raise ValueError("The active subscription plan could not be resolved")

    created = {"branch": False, "membership": False, "role_permissions": 0, "entitlements": 0}
    branch = db.query(Branch).filter_by(
        organization_id=organization_id, code=DEFAULT_BRANCH_CODE
    ).first()
    if branch is None:
        branch = Branch(
            id=str(uuid4()), organization_id=organization_id,
            code=DEFAULT_BRANCH_CODE, name=DEFAULT_BRANCH_NAME,
            address="", is_active=True,
        )
        db.add(branch)
        db.flush()
        created["branch"] = True
    elif not branch.is_active:
        raise ValueError("The reserved default branch exists but is inactive")
    set_verified_branch_scope(db, "*")

    membership = db.query(Membership).filter_by(
        organization_id=organization_id, user_id=owner_user_id
    ).first()
    if membership is None:
        membership = Membership(
            organization_id=organization_id, user_id=owner_user_id,
            role="org_admin", branch_scope="*", is_active=True,
        )
        db.add(membership)
        db.flush()
        created["membership"] = True
    else:
        if membership.role != "org_admin":
            raise ValueError("Organization owner membership is not assigned org_admin")
        membership.is_active = True
        membership.branch_scope = "*"

    # Snapshot the existing least-privilege role matrix into the tenant's
    # permission table. Explicit allow rows preserve current defaults while
    # making the initial organization permission set inspectable and editable.
    existing_permissions = {
        (role_code, permission_key)
        for role_code, permission_key in db.query(
            OrganizationRolePermission.role_code,
            OrganizationRolePermission.permission_key,
        ).filter_by(organization_id=organization_id).all()
    }
    for role_code, modules in ROLE_MODULES.items():
        actions = ROLE_PERMISSIONS.get(role_code, set())
        for module in sorted(modules):
            for action in sorted(actions):
                permission_key = f"{module}.{action}"
                if (role_code, permission_key) not in existing_permissions:
                    db.add(OrganizationRolePermission(
                        organization_id=organization_id, role_code=role_code,
                        permission_key=permission_key, allowed=True,
                        updated_by=owner_user_id,
                    ))
                    created["role_permissions"] += 1

    entitlement_keys = sync_subscription_entitlements(
        db, subscription, plan, owner_user_id
    )

    state = {
        "completed": True,
        "provisioning_version": 1,
        "default_branch_id": branch.id,
        "default_branch_code": branch.code,
        "owner_user_id": owner_user_id,
        "subscription_id": subscription.id,
        "plan_code": plan.code,
        "entitlement_keys": entitlement_keys,
        "role_codes": sorted(ROLE_MODULES),
        "completed_at": now.isoformat(),
    }
    marker = db.query(Record).filter_by(
        organization_id=organization_id, module_key="customer-admin",
        record_type="organization_provisioning", branch_id=None,
    ).order_by(Record.id.asc()).first()
    if marker is None:
        db.add(Record(
            organization_id=organization_id, module_key="customer-admin",
            record_type="organization_provisioning", branch_id=None,
            created_by=owner_user_id, data=state,
        ))
    else:
        # Preserve the original completion timestamp on a retry.
        previous = dict(marker.data or {})
        state["completed_at"] = previous.get("completed_at") or state["completed_at"]
        marker.data = state

    if any((created["branch"], created["membership"], created["role_permissions"], created["entitlements"])):
        db.add(AuditEvent(
            actor_user_id=owner_user_id, organization_id=organization_id,
            action="organization.provisioned", resource_type="organization",
            resource_id=str(organization_id),
            detail=(
                f"branch_created={created['branch']};membership_created={created['membership']};"
                f"role_permissions_created={created['role_permissions']};"
                f"entitlements_created={created['entitlements']};subscription_id={subscription.id}"
            ),
        ))
    return {
        "organization_id": organization_id,
        "default_branch": {"id": branch.id, "code": branch.code, "name": branch.name},
        "owner_membership_id": membership.id,
        "role_codes": sorted(ROLE_MODULES),
        "entitlement_keys": entitlement_keys,
        "created": created,
        "completed": True,
    }
