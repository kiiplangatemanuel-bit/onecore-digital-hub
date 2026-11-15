"""Organization-managed role permissions and individual membership overrides."""
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import (
    AuditEvent, Membership, MembershipPermissionOverride, OrganizationRolePermission, User,
)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import (
    ALL_TENANT_MODULES, ROLE_MODULES, ROLE_PERMISSIONS,
)

router = APIRouter(prefix="/api/v1/workspace/permissions", tags=["workspace permissions"])
ACTIONS = {"read", "create", "update", "delete", "manage"}
KEY_PATTERN = re.compile(r"^([a-z][a-z0-9_-]*)\.(read|create|update|delete|manage)$")


class PermissionEntry(BaseModel):
    permission_key: str = Field(min_length=3, max_length=140)
    allowed: bool


class RolePermissionMatrixIn(BaseModel):
    permissions: list[PermissionEntry] = Field(default_factory=list, max_length=200)


class MembershipOverrideIn(BaseModel):
    allowed: bool
    reason: str = Field(min_length=3, max_length=500)


def _require_org_admin(membership):
    if (membership.role or "").lower() != "org_admin":
        raise HTTPException(403, "Organization administrator role required")


def _validate_permission_key(value: str) -> str:
    match = KEY_PATTERN.fullmatch(value.strip().lower())
    if not match or match.group(1) not in ALL_TENANT_MODULES:
        raise HTTPException(422, "Permission must use a supported module.action key")
    return value.strip().lower()


def _default_matrix(role: str) -> dict[str, bool]:
    modules = ROLE_MODULES.get(role, set())
    actions = ROLE_PERMISSIONS.get(role, set())
    return {
        f"{module}.{action}": action in actions
        for module in sorted(ALL_TENANT_MODULES)
        for action in sorted(ACTIONS)
        if module in modules
    }


def _audit(db, user, organization_id, action, resource_type, resource_id, detail):
    db.add(AuditEvent(
        organization_id=organization_id,
        actor_user_id=user.id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        detail=detail[:4000],
    ))


@router.get("/roles")
def list_role_permissions(
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    role_codes = sorted(set(ROLE_MODULES) | {membership.role})
    rows = db.query(OrganizationRolePermission).filter_by(
        organization_id=membership.organization_id,
    ).all()
    configured = {(row.role_code, row.permission_key): bool(row.allowed) for row in rows}
    return [{
        "role": role,
        "permissions": {
            f"{module}.{action}": configured.get(
                (role, f"{module}.{action}"),
                module in ROLE_MODULES.get(role, set()) and action in ROLE_PERMISSIONS.get(role, set()),
            )
            for module in sorted(ALL_TENANT_MODULES)
            for action in sorted(ACTIONS)
        },
    } for role in role_codes]


@router.put("/roles/{role_code}")
def replace_role_permission_matrix(
    role_code: str,
    payload: RolePermissionMatrixIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    role = role_code.strip().lower()
    if role not in ROLE_MODULES or role == "org_admin":
        raise HTTPException(422, "Unknown or protected organization role")
    normalized = {
        f"{module}.{action}": False
        for module in ALL_TENANT_MODULES
        for action in ACTIONS
    }
    submitted = set()
    for item in payload.permissions:
        key = _validate_permission_key(item.permission_key)
        if key in submitted:
            raise HTTPException(422, f"Duplicate permission key: {key}")
        submitted.add(key)
        normalized[key] = item.allowed

    db.query(OrganizationRolePermission).filter_by(
        organization_id=membership.organization_id, role_code=role,
    ).delete(synchronize_session=False)
    for key, allowed in normalized.items():
        db.add(OrganizationRolePermission(
            organization_id=membership.organization_id,
            role_code=role,
            permission_key=key,
            allowed=allowed,
            updated_by=user.id,
        ))
    _audit(
        db, user, membership.organization_id, "workspace.role_permissions_replaced",
        "organization_role", role,
        f"permission_count={len(normalized)}",
    )
    db.commit()
    return {"role": role, "permissions": normalized, "updated": True}




@router.get("/overrides")
def list_all_membership_overrides(
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    rows = db.query(MembershipPermissionOverride, Membership).join(
        Membership, Membership.id == MembershipPermissionOverride.membership_id
    ).filter(
        MembershipPermissionOverride.organization_id == membership.organization_id,
        Membership.organization_id == membership.organization_id,
    ).order_by(MembershipPermissionOverride.updated_at.desc()).limit(1000).all()
    return [{
        "membership_id": override.membership_id,
        "user_id": target.user_id,
        "role": target.role,
        "permission_key": override.permission_key,
        "allowed": override.allowed,
        "reason": override.reason,
        "updated_at": override.updated_at.isoformat() if override.updated_at else None,
    } for override, target in rows]


@router.get("/memberships/{membership_id}/overrides")
def list_membership_overrides(
    membership_id: int,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    target = db.query(Membership).filter_by(
        id=membership_id, organization_id=membership.organization_id,
    ).first()
    if not target:
        raise HTTPException(404, "Membership not found")
    rows = db.query(MembershipPermissionOverride).filter_by(
        organization_id=membership.organization_id, membership_id=membership_id,
    ).order_by(MembershipPermissionOverride.permission_key).all()
    return [{
        "permission_key": row.permission_key,
        "allowed": row.allowed,
        "reason": row.reason,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    } for row in rows]


@router.put("/memberships/{membership_id}/overrides/{permission_key:path}")
def set_membership_override(
    membership_id: int,
    permission_key: str,
    payload: MembershipOverrideIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    key = _validate_permission_key(permission_key)
    target = db.query(Membership).filter_by(
        id=membership_id, organization_id=membership.organization_id, is_active=True,
    ).first()
    if not target:
        raise HTTPException(404, "Active membership not found")
    if target.id == membership.id or (target.role or "").lower() == "org_admin":
        raise HTTPException(409, "Overrides cannot change an organization administrator's own or peer access")
    row = db.query(MembershipPermissionOverride).filter_by(
        organization_id=membership.organization_id,
        membership_id=membership_id,
        permission_key=key,
    ).with_for_update().first()
    if row:
        row.allowed = payload.allowed
        row.reason = payload.reason.strip()
        row.updated_by = user.id
    else:
        row = MembershipPermissionOverride(
            organization_id=membership.organization_id,
            membership_id=membership_id,
            permission_key=key,
            allowed=payload.allowed,
            reason=payload.reason.strip(),
            updated_by=user.id,
        )
        db.add(row)
    _audit(
        db, user, membership.organization_id, "workspace.member_permission_overridden",
        "membership", membership_id,
        f"permission={key};allowed={payload.allowed};reason={payload.reason.strip()}",
    )
    db.commit()
    return {"membership_id": membership_id, "permission_key": key, "allowed": payload.allowed}


@router.delete("/memberships/{membership_id}/overrides/{permission_key:path}")
def remove_membership_override(
    membership_id: int,
    permission_key: str,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    key = _validate_permission_key(permission_key)
    row = db.query(MembershipPermissionOverride).filter_by(
        organization_id=membership.organization_id,
        membership_id=membership_id,
        permission_key=key,
    ).first()
    if not row:
        raise HTTPException(404, "Permission override not found")
    target = db.query(Membership).filter_by(
        id=membership_id, organization_id=membership.organization_id,
    ).first()
    if not target:
        raise HTTPException(404, "Membership not found")
    if target.id == membership.id or (target.role or "").lower() == "org_admin":
        raise HTTPException(409, "Overrides cannot change an organization administrator's own or peer access")
    db.delete(row)
    _audit(
        db, user, membership.organization_id, "workspace.member_permission_override_removed",
        "membership", membership_id, f"permission={key}",
    )
    db.commit()
    return {"membership_id": membership_id, "permission_key": key, "removed": True}
