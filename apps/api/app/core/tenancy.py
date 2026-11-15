from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import User, Membership, Organization, Branch, Record
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.security import current_user, set_verified_organization_context, set_verified_branch_scope
from app.core.host_routing import organization_for_host
from app.core.authorization import (
    ROLE_MODULES, branch_scope_ids, can_access_branch, module_for_request_path,
    request_module_action, has_effective_permission,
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


def _has_active_module_entitlement(db: Session, organization_id: int, module: str) -> bool:
    if module == "customer-admin":
        return True  # tenant administration is always available to authorized admins
    now = datetime.now(timezone.utc)
    rows = db.query(OrganizationSubscription).filter(
        OrganizationSubscription.organization_id == organization_id,
        OrganizationSubscription.status.in_(("active", "trialing")),
    ).order_by(OrganizationSubscription.created_at.desc()).all()
    for row in rows:
        end = row.ends_at
        if end is not None:
            if end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
            if end <= now:
                continue
        plan = db.get(SubscriptionPlan, row.plan_id)
        if plan and plan.is_active and module in _subscription_modules(plan.entitlements):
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


def active_membership(
    request: Request,
    x_organization_id: Annotated[int | None, Header(alias="X-Organization-ID")] = None,
    x_branch_id: Annotated[str | None, Header(alias="X-Branch-ID")] = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    host_org = organization_for_host(db, request.url.hostname or "")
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

    # Operational API paths are checked here so direct HTTP calls cannot bypass
    # the frontend module filter. Unknown/shared routes are intentionally not
    # guessed into a module; they remain subject to their own route permissions.
    resolved = request_module_action(request.url.path, request.method)
    module = resolved[0] if resolved else module_for_request_path(request.url.path)
    if module:
        if not has_effective_permission(db, membership, module, "read"):
            raise HTTPException(403, "Your organization permissions do not grant access to this module")
        if not _has_active_module_entitlement(db, organization_id, module):
            raise HTTPException(403, "This module is not included in the organization's active subscription")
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
