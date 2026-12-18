"""OneCore tenant isolation and request-scoped database security.

This module resolves the authenticated organisation and branch scope for every
request, validates subscription entitlements and permissions, and establishes
the PostgreSQL RLS organisation context. Tenant isolation is enforced in both
the API and database using organisation_id, app.organization_id, branch scope,
and NOBYPASSRLS runtime roles.
"""

from datetime import datetime, timezone
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import User, Membership, Organization, Branch, Record
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.platform_catalog_models import PlatformModule, PlatformProduct, TenantEntitlement
from app.core.platform_product_models import TenantProductProfile
from app.core.product_registry import education_submodule_for_request
from app.core.security import current_user, set_verified_organization_context, set_verified_branch_scope
from app.core.host_routing import organization_for_host
from app.services.registration_plans import bos_category_for_key
from app.core.authorization import (
    ROLE_MODULES, branch_scope_ids, can_access_branch, module_for_request_path,
    request_module_action, has_effective_permission, ALL_TENANT_MODULES,
    school_student_path_allowed,
)


def _subscription_modules(entitlements: dict | None) -> set[str]:
    value = (entitlements or {}).get("modules", (entitlements or {}).get("module_keys"))
    if value == "*":
        from app.core.authorization import ALL_TENANT_MODULES
        return set(ALL_TENANT_MODULES)
    if isinstance(value, dict):
        return {str(key).strip().lower() for key, enabled in value.items() if enabled is True}
    if isinstance(value, list):
        return {item.strip().lower() for item in value if isinstance(item, str) and item.strip()}
    return set()


def _within_entitlement_window(starts_at, expires_at, now):
    """Normalize database timestamps and enforce inclusive start/exclusive expiry."""
    starts = starts_at
    expires = expires_at
    if starts is not None and starts.tzinfo is None:
        starts = starts.replace(tzinfo=timezone.utc)
    if expires is not None and expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return (starts is None or starts <= now) and (expires is None or expires > now)


def _catalog_module(db: Session, module: str):
    """Return the module and parent product records for lifecycle enforcement."""
    return db.query(PlatformModule).filter_by(module_key=module).first()


def _catalog_module_available(db: Session, module: str):
    """Return (available, product_key); missing legacy entries use plan-only licensing."""
    catalog_module = _catalog_module(db, module)
    if catalog_module is None:
        return True, None
    if catalog_module.status not in {"active", "beta", "deprecated"}:
        return False, None
    product = db.get(PlatformProduct, catalog_module.product_id)
    if not product or product.status not in {"active", "beta", "deprecated"}:
        return False, None
    return True, product.product_key


def _active_override(db: Session, organization_id: int, key: str, now):
    override = db.query(TenantEntitlement).filter_by(
        organization_id=organization_id, entitlement_key=key
    ).first()
    if override is None:
        return None
    if not _within_entitlement_window(override.starts_at, override.expires_at, now):
        return False
    return bool(override.enabled)


def _plan_includes_module(entitlements: dict | None, module: str, product_key: str | None) -> bool:
    values = entitlements or {}
    modules = values.get("modules", values.get("module_keys", []))
    if modules == "*" or (isinstance(modules, list) and module in modules):
        return True
    # Category entitlements are the commercial boundary in OneCore BOS.
    # Keep legacy module lists valid while allowing category-only plans to
    # grant every internal capability belonging to the subscribed solution.
    categories = values.get("solution_categories", values.get("categories", []))
    category = bos_category_for_key(module)
    if isinstance(categories, list) and category and category in categories:
        return True
    if isinstance(modules, dict):
        module_value = modules.get(module, False)
        if module_value is True or (isinstance(module_value, dict) and bool(module_value.get("enabled", True))):
            return True
    products = values.get("products", values.get("product_keys", []))
    if module == "ai" and (
        products == "*" or
        (isinstance(products, list) and "onecore-business-suite" in products) or
        (isinstance(products, dict) and products.get("onecore-business-suite") is True)
    ):
        return True
    if product_key and (products == "*" or (isinstance(products, list) and product_key in products)):
        return True
    if product_key and isinstance(products, dict):
        product_value = products.get(product_key, False)
        if product_value is True or (isinstance(product_value, dict) and bool(product_value.get("enabled", True))):
            return True
    # Backwards-compatible plans may name an individual product or module key.
    direct = values.get(module, values.get(product_key, False) if product_key else False)
    if direct is True:
        return True
    if isinstance(direct, dict):
        return bool(direct.get("enabled", True))
    return False


def _has_active_module_entitlement(db: Session, organization_id: int, module: str) -> bool:
    """Enforce product lifecycle, module/product overrides and subscription at the API boundary.

    A module-specific override takes precedence over its parent-product override;
    either explicit override takes precedence over plan licensing. A disabled
    product/module is a hard platform kill switch and cannot be overridden by a
    tenant contract grant.
    """
    if module == "customer-admin":
        return True  # tenant administration is always available to authorized admins
    available, product_key = _catalog_module_available(db, module)
    if not available:
        return False

    now = datetime.now(timezone.utc)
    module_override = _active_override(db, organization_id, module, now)
    if module_override is not None:
        return module_override
    category = bos_category_for_key(module)
    if category:
        category_override = _active_override(db, organization_id, category, now)
        if category_override is not None:
            return category_override
    if product_key:
        product_override = _active_override(db, organization_id, product_key, now)
        if product_override is not None:
            return product_override
    rows = db.query(OrganizationSubscription).filter(
        OrganizationSubscription.organization_id == organization_id,
        OrganizationSubscription.status.in_(("active", "trialing")),
    ).order_by(OrganizationSubscription.created_at.desc()).all()
    for row in rows:
        if not _within_entitlement_window(row.starts_at, row.ends_at, now):
            continue
        plan = db.get(SubscriptionPlan, row.plan_id)
        if not plan or not plan.is_active:
            continue
        if not _plan_includes_module(plan.entitlements, module, product_key):
            continue
        activation = db.query(Record).filter_by(
            organization_id=organization_id, module_key="customer-admin",
            record_type="module_activation", branch_id=None,
        ).first()
        if activation is not None:
            enabled = (activation.data or {}).get("enabled_modules", [])
            if not isinstance(enabled, list) or module not in enabled:
                continue
        return True
    return False

NON_EDUCATION_INDUSTRY_MODULES = frozenset({
    "hospital", "pharmacy", "laboratory", "sacco", "property", "hotel", "restaurant", "industry",
})


def _enforce_tenant_product_submodule_access(
    db: Session, organization_id: int, module: str | None, path: str
) -> None:
    """Enforce product boundaries and granular edu.* activation for provisioned tenants."""
    profile = db.query(TenantProductProfile).filter_by(organization_id=organization_id).first()
    if profile is None:
        return
    if profile.status != "active":
        raise HTTPException(403, "This institution's product subscription is currently suspended")
    if profile.product_key == "onecore-education" and module in NON_EDUCATION_INDUSTRY_MODULES:
        raise HTTPException(
            403,
            "This industry module is unavailable and not part of your OneCore Education subscription",
        )
    submodule = education_submodule_for_request(path)
    if submodule:
        enabled = set(profile.enabled_education_modules or [])
        if submodule not in enabled:
            raise HTTPException(
                403,
                f"Module '{submodule}' is disabled for this institution",
            )


def active_membership(
    request: Request,
    x_organization_id: Annotated[int | None, Header(alias="X-Organization-ID")] = None,
    x_branch_id: Annotated[str | None, Header(alias="X-Branch-ID")] = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    # API calls normally terminate on the shared Render API hostname, while the
    # browser Origin remains the organisation's custom staff hostname. Resolve
    # that verified origin only when the actual API host is a shared OneCore
    # host. organization_for_host accepts only active, TLS-ready DB mappings.
    host_org = organization_for_host(db, request.url.hostname or "")
    if host_org is None:
        origin = request.headers.get("origin", "")
        try:
            parsed_origin = urlsplit(origin)
            if parsed_origin.scheme in {"http", "https"} and parsed_origin.hostname:
                try:
                    host_org = organization_for_host(db, parsed_origin.hostname)
                except HTTPException as exc:
                    # Unregistered preview hosts remain ordinary shared-app
                    # origins and continue to require explicit membership.
                    # Only an active custom-domain mapping may pin a tenant.
                    if exc.status_code != 404:
                        raise
                    host_org = None
        except ValueError:
            host_org = None
    if host_org is not None:
        if x_organization_id is not None and x_organization_id != host_org.id:
            raise HTTPException(404, "Organization not found for this host")
        organization_id = host_org.id
    else:
        organization_id = x_organization_id
    if organization_id is None:
        raise HTTPException(400, "X-Organization-ID is required on the shared OneCore host")
    membership = db.query(Membership).filter_by(
        user_id=user.id, organization_id=organization_id, is_active=True
    ).first()
    org = db.get(Organization, organization_id)
    if not membership or not org or not org.is_active:
        raise HTTPException(403, "No active access to this organization")

    # Bind the verified user and tenant before reading subscription or permission rows protected by RLS.
    from app.core.security import set_verified_user_context
    set_verified_user_context(db, user.id)
    set_verified_organization_context(db, organization_id)
    if host_org is not None:
        # A verified host is still subject to the live subscription/feature gate.
        # This also blocks access immediately if a plan expires or Superadmin
        # suspends the custom-domain entitlement without changing user roles.
        from app.api.platform_admin import tenant_entitlement_state
        if not tenant_entitlement_state(db, organization_id, "custom-domain").get("enabled"):
            raise HTTPException(404, "This organisation's custom domain is not enabled")

    # Operational API paths are checked here so direct HTTP calls cannot bypass
    # the frontend module filter. Unknown/shared routes are intentionally not
    # guessed into a module; they remain subject to their own route permissions.
    if (membership.role or "").lower() == "school_student" and not school_student_path_allowed(
        request.url.path, request.method
    ):
        raise HTTPException(403, "School student accounts can only access their linked student portal.")
    resolved = request_module_action(request.url.path, request.method)
    module = resolved[0] if resolved else module_for_request_path(request.url.path)
    if module:
        if not has_effective_permission(db, membership, module, "read"):
            raise HTTPException(403, "Your organization permissions do not grant access to this module")
        if not _has_active_module_entitlement(db, organization_id, module):
            raise HTTPException(403, "This module is not included in the organization's active subscription")
        _enforce_tenant_product_submodule_access(db, organization_id, module, request.url.path)
        effective_actions = {
            action for action in ("read", "create", "update", "delete", "manage")
            if has_effective_permission(db, membership, module, action)
        }
        membership._effective_permissions = effective_actions
        if resolved and resolved[1] not in effective_actions:
            raise HTTPException(403, f"Your organization permissions do not allow {resolved[1]} access to {module}")

    # A selected branch is resolved server-side against both tenant ownership
    # and the membership's branch allow-list. Handlers must still apply this
    # context to their data queries; the request state is the canonical value.
    if x_branch_id:
        if not can_access_branch(membership, x_branch_id):
            raise HTTPException(403, "Your membership is not authorized for this branch")
        branch = db.query(Branch).filter_by(
            id=x_branch_id, organization_id=organization_id, is_active=True
        ).first()
        if not branch:
            raise HTTPException(404, "Branch not found")
        request.state.active_branch_id = branch.id
        membership._active_branch_id = branch.id
    else:
        request.state.active_branch_id = None
        membership._active_branch_id = None

    # Enforce membership scope at the PostgreSQL row-security boundary. A
    # selected branch narrows the scope to that branch; no selection preserves
    # only the membership's explicitly assigned branch list.
    verified_scope = str(x_branch_id) if x_branch_id else (getattr(membership, "branch_scope", "") or "")
    set_verified_branch_scope(db, verified_scope)

    return membership
