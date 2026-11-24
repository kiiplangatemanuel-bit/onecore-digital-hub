"""Single source of truth for tenant subscription entitlement evaluation.

A catalogue entry describes availability; it does not grant a tenant licence.
A valid tenant subscription is always required. Contract/manual overrides may
extend or deny the active subscription's feature set, but cannot outlive it.
"""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.models import Organization
from app.core.platform_catalog_models import PlatformModule, PlatformProduct, TenantEntitlement
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.services.registration_plans import bos_category_for_key


def _utc(value):
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _in_window(starts_at, expires_at, now):
    starts, expires = _utc(starts_at), _utc(expires_at)
    return (starts is None or starts <= now) and (expires is None or expires > now)


def _enabled_value(value):
    if value is True:
        return True
    if isinstance(value, dict):
        return bool(value.get("enabled", True))
    return False


def _plan_grants(plan_values, snapshot, key, category, product_key):
    """Use the immutable paid contract when present; retain legacy plan fallback."""
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    plan_values = plan_values if isinstance(plan_values, dict) else {}
    frozen = bool(snapshot)
    if frozen:
        modules = snapshot.get("capability_keys", [])
        categories = snapshot.get("solution_categories", [])
        products = snapshot.get("product_keys", [])
        if key in modules or key in categories or (product_key and product_key in products):
            return True
        # Legacy commercial snapshots may only contain a selected category list.
        return bool(category and category in categories)

    modules = plan_values.get("modules", plan_values.get("module_keys", []))
    if modules == "*" or (isinstance(modules, list) and key in modules):
        return True
    if isinstance(modules, dict) and _enabled_value(modules.get(key)):
        return True
    categories = plan_values.get("solution_categories", plan_values.get("categories", []))
    if category and isinstance(categories, list) and category in categories:
        return True
    products = plan_values.get("products", plan_values.get("product_keys", []))
    if product_key and (products == "*" or
            (isinstance(products, list) and product_key in products) or
            (isinstance(products, dict) and _enabled_value(products.get(product_key)))):
        return True
    return _enabled_value(plan_values.get(key))


def resolve_tenant_entitlement(db: Session, organization_id: int, entitlement_key: str) -> dict:
    """Return effective access with subscription, contract and override gates.

    Evaluation order: active tenant -> active subscription term -> active plan ->
    active platform catalogue (for modules) -> contract/manual override or frozen
    commercial package -> legacy plan entitlement. Explicit deny overrides win.
    """
    key = str(entitlement_key or "").strip().lower()
    if not key:
        return {"enabled": False, "limit": None, "source": "invalid_entitlement"}
    now = datetime.now(timezone.utc)
    from app.services.organization_access import resolve_organization_access
    lifecycle = resolve_organization_access(db, organization_id, now)
    if not lifecycle["allowed"]:
        return {"enabled": False, "limit": None, "source": lifecycle["state"]}
    subscription = lifecycle["subscription"]
    plan = lifecycle["plan"]

    module = db.query(PlatformModule).filter_by(module_key=key).first()
    product = db.get(PlatformProduct, module.product_id) if module else None
    if module and (module.status not in {"active", "beta", "deprecated"} or
                   not product or product.status not in {"active", "beta", "deprecated"}):
        return {"enabled": False, "limit": None, "source": "catalogue_unavailable"}

    category = bos_category_for_key(key)
    if not category and module:
        category = bos_category_for_key(module.module_key)
    product_key = product.product_key if product else None

    override = db.query(TenantEntitlement).filter_by(
        organization_id=organization_id, entitlement_key=key
    ).first()
    if override and override.source in {"manual", "contract"}:
        if not _in_window(override.starts_at, override.expires_at, now):
            return {"enabled": False, "limit": override.limit_value, "source": "override_outside_window"}
        return {
            "enabled": bool(override.enabled), "limit": override.limit_value,
            "source": f"{override.source}_override",
        }

    product_override = None
    if product_key:
        product_override = db.query(TenantEntitlement).filter_by(
            organization_id=organization_id, entitlement_key=product_key
        ).first()
    if product_override and product_override.source in {"manual", "contract"}:
        if not _in_window(product_override.starts_at, product_override.expires_at, now):
            return {"enabled": False, "limit": product_override.limit_value, "source": "override_outside_window"}
        return {
            "enabled": bool(product_override.enabled), "limit": product_override.limit_value,
            "source": f"{product_override.source}_product_override",
        }

    category_override = None
    if category:
        category_override = db.query(TenantEntitlement).filter_by(
            organization_id=organization_id, entitlement_key=category
        ).first()
    if category_override and category_override.source in {"manual", "contract"}:
        if not _in_window(category_override.starts_at, category_override.expires_at, now):
            return {"enabled": False, "limit": category_override.limit_value, "source": "override_outside_window"}
        return {
            "enabled": bool(category_override.enabled), "limit": category_override.limit_value,
            "source": f"{category_override.source}_override",
        }

    if override and override.source == "plan":
        if not override.enabled or not _in_window(override.starts_at, override.expires_at, now):
            return {"enabled": False, "limit": override.limit_value, "source": "plan_entitlement_inactive"}

    snapshot = subscription.commercial_snapshot if isinstance(subscription.commercial_snapshot, dict) else {}
    granted = _plan_grants(plan.entitlements, snapshot, key, category, product_key)
    if not granted and category:
        granted = _plan_grants(plan.entitlements, snapshot, category, category, product_key)
    if not granted:
        return {"enabled": False, "limit": None, "source": "not_in_subscription"}
    return {"enabled": True, "limit": override.limit_value if override else None, "source": "subscription_contract" if snapshot else "plan"}
