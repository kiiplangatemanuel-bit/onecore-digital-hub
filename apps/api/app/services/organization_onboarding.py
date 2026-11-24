"""End-to-end readiness checks for BOS organisation activation and first login.

Readiness is evidence-based: only categories included in the frozen subscription
contract are required. The other catalogue categories remain visible as
not_selected and are never silently enabled.
"""
from app.core.models import Branch, Membership, Organization, OrganizationRolePermission, Record
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.services.organization_access import resolve_organization_access
from app.services.entitlement_service import resolve_tenant_entitlement
from app.services.registration_plans import BOS_CATEGORIES, BOS_CATEGORY_NAMES


def _keys(value):
    if isinstance(value, list):
        return {str(item).strip().lower() for item in value if isinstance(item, str) and item.strip()}
    if isinstance(value, dict):
        return {str(key).strip().lower() for key, enabled in value.items() if enabled is True}
    return set()


def organization_onboarding_readiness(db, organization_id: int) -> dict:
    """Return all nine category states plus required organisation setup gates."""
    lifecycle = resolve_organization_access(db, organization_id)
    organization = db.get(Organization, organization_id)
    if organization is None:
        return {"ready": False, "state": "organization_missing", "gates": {}, "categories": []}

    subscription = lifecycle.get("subscription")
    plan = lifecycle.get("plan")
    snapshot = subscription.commercial_snapshot if subscription and isinstance(subscription.commercial_snapshot, dict) else {}
    plan_values = plan.entitlements if plan and isinstance(plan.entitlements, dict) else {}
    selected = _keys(snapshot.get("solution_categories"))
    if not snapshot:
        selected = _keys(plan_values.get("solution_categories", plan_values.get("categories")))

    provisioning = db.query(Record).filter_by(
        organization_id=organization_id, module_key="customer-admin",
        record_type="organization_provisioning", branch_id=None,
    ).order_by(Record.id.asc()).first()
    setup = db.query(Record).filter_by(
        organization_id=organization_id, module_key="customer-admin",
        record_type="organization_setup", branch_id=None,
    ).order_by(Record.id.desc()).first()
    branches = db.query(Branch).filter_by(organization_id=organization_id, is_active=True).all()
    owner_membership = db.query(Membership).filter_by(
        organization_id=organization_id, user_id=organization.owner_user_id,
        role="org_admin", is_active=True,
    ).first()
    permission_rows = db.query(OrganizationRolePermission).filter_by(
        organization_id=organization_id, role_code="org_admin", allowed=True,
    ).count()

    categories = []
    missing_categories = []
    for key, capabilities in BOS_CATEGORIES.items():
        included = key in selected
        entitlement = resolve_tenant_entitlement(db, organization_id, key) if included and lifecycle["allowed"] else {"enabled": False, "source": lifecycle["state"] if not lifecycle["allowed"] else "not_selected"}
        state = "not_selected" if not included else ("ready" if entitlement["enabled"] else "entitlement_missing")
        categories.append({
            "key": key, "name": BOS_CATEGORY_NAMES.get(key, key),
            "included": included, "ready": state == "ready",
            "state": state, "entitlement_source": entitlement.get("source"),
            "capability_count": len(capabilities),
        })
        if included and state != "ready":
            missing_categories.append(key)

    gates = {
        "subscription_active": bool(lifecycle["allowed"]),
        "provisioning_complete": bool(provisioning and (provisioning.data or {}).get("completed")),
        "default_branch_available": bool(branches),
        "owner_membership_active": bool(owner_membership),
        "owner_role_permissions_seeded": permission_rows > 0,
        "first_login_setup_saved": bool(setup and (setup.data or {}).get("completed")),
        "selected_categories_entitled": not missing_categories,
    }
    missing_gates = [key for key, passed in gates.items() if not passed]
    return {
        "ready": not missing_gates,
        "state": "ready" if not missing_gates else "setup_required",
        "organization_id": organization_id,
        "subscription_state": lifecycle.get("state"),
        "selected_categories": sorted(selected),
        "categories": categories,
        "gates": gates,
        "missing_gates": missing_gates,
        "missing_categories": missing_categories,
        "default_branch_id": (provisioning.data or {}).get("default_branch_id") if provisioning else None,
        "owner_membership_id": owner_membership.id if owner_membership else None,
    }
