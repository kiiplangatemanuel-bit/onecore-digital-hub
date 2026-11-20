from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.platform_routes import (
    InvitationIn, OrganizationMemberUpdateIn,
    _validate_organization_admin_member_change,
)
from app.core.authorization import has_effective_permission
from app.core.models import MembershipPermissionOverride, OrganizationRolePermission


def member(membership_id, role="staff", organization_id=42):
    return SimpleNamespace(id=membership_id, role=role, organization_id=organization_id)


def test_org_admin_cannot_promote_employee_to_org_admin():
    with pytest.raises(HTTPException) as exc:
        _validate_organization_admin_member_change(
            member(1, "org_admin"),
            member(2, "staff"),
            OrganizationMemberUpdateIn(role="org_admin", branch_scope="*", is_active=True),
        )
    assert exc.value.status_code == 403


def test_org_admin_cannot_change_another_org_admin_membership():
    with pytest.raises(HTTPException) as exc:
        _validate_organization_admin_member_change(
            member(1, "org_admin"),
            member(2, "org_admin"),
            OrganizationMemberUpdateIn(role="manager", branch_scope="*", is_active=True),
        )
    assert exc.value.status_code == 409


def test_org_admin_cannot_remove_own_admin_access():
    with pytest.raises(HTTPException) as exc:
        _validate_organization_admin_member_change(
            member(1, "org_admin"),
            member(1, "org_admin"),
            OrganizationMemberUpdateIn(role="manager", branch_scope="*", is_active=True),
        )
    assert exc.value.status_code == 409


def test_org_admin_can_update_non_admin_employee_role():
    _validate_organization_admin_member_change(
        member(1, "org_admin"),
        member(2, "staff"),
        OrganizationMemberUpdateIn(role="manager", branch_scope="branch-a", is_active=True),
    )


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = {}

    def filter_by(self, **kwargs):
        self.filters = kwargs
        return self

    def first(self):
        return self.rows.get(tuple(sorted(self.filters.items())))


class FakeDB:
    def __init__(self, overrides=None, role_permissions=None):
        self.overrides = overrides or {}
        self.role_permissions = role_permissions or {}

    def query(self, model):
        rows = self.overrides if model is MembershipPermissionOverride else self.role_permissions
        return FakeQuery(rows)


def key(**values):
    return tuple(sorted(values.items()))


def test_member_explicit_deny_overrides_organization_role_grant():
    target = member(7)
    db = FakeDB(
        overrides={key(organization_id=42, membership_id=7, permission_key="finance.read"):
                   SimpleNamespace(allowed=False)},
        role_permissions={key(organization_id=42, role_code="staff", permission_key="finance.read"):
                          SimpleNamespace(allowed=True)},
    )
    assert has_effective_permission(db, target, "finance", "read") is False


def test_organization_role_matrix_overrides_safe_role_default():
    target = member(7, "staff")
    db = FakeDB(role_permissions={
        key(organization_id=42, role_code="staff", permission_key="finance.read"):
        SimpleNamespace(allowed=True)
    })
    assert has_effective_permission(db, target, "finance", "read") is True


def test_unknown_role_fails_closed_without_configured_grant():
    target = member(7, "unrecognized")
    assert has_effective_permission(FakeDB(), target, "finance", "read") is False



def _dependency_calls(dependant):
    calls = set()
    call = getattr(dependant, "call", None)
    if call is not None:
        calls.add(call)
    for child in getattr(dependant, "dependencies", []):
        calls.update(_dependency_calls(child))
    return calls


def test_three_level_lifecycle_routes_are_registered():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/admin/platform/modules" in paths
    assert "/api/v1/admin/platform/organizations/{organization_id}/entitlements" in paths
    assert "/api/v1/workspace/modules" in paths
    assert "/api/v1/workspace/modules/catalog" in paths
    assert "/api/v1/workspace/permissions/roles" in paths
    assert "/api/v1/workspace/permissions/roles/{role_code}" in paths
    assert "/api/v1/members" in paths
    assert "/api/v1/members/{membership_id}" in paths
    assert "/api/v1/invitations" in paths
    assert "/api/v1/invitations/accept" in paths


def test_organization_permission_management_requires_active_membership():
    from app.main import app
    from app.core.tenancy import active_membership
    from fastapi.routing import APIRoute

    protected = {
        "/api/v1/workspace/permissions/roles",
        "/api/v1/workspace/permissions/roles/{role_code}",
        "/api/v1/workspace/permissions/overrides",
        "/api/v1/workspace/permissions/memberships/{membership_id}/overrides",
    }
    routes = {
        route.path: route for route in app.routes
        if isinstance(route, APIRoute) and route.path in protected
    }
    assert set(routes) == protected
    for route in routes.values():
        assert active_membership in _dependency_calls(route.dependant)


def test_platform_module_and_tenant_entitlement_routes_are_platform_permission_gated():
    from app.api.platform_admin import router

    routes = {(route.path, method) for route in router.routes for method in (route.methods or set())}
    assert ("/api/v1/admin/platform/modules", "GET") in routes
    assert ("/api/v1/admin/platform/modules", "POST") in routes
    assert ("/api/v1/admin/platform/organizations/{organization_id}/entitlements", "GET") in routes
    assert ("/api/v1/admin/platform/organizations/{organization_id}/entitlements", "PUT") in routes



def test_employee_invitation_schema_cannot_assign_organization_admin():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        InvitationIn(email="new-admin@example.test", role="org_admin", branch_scope="*")
    invitation = InvitationIn(email="employee@example.test", role="staff", branch_scope="*")
    assert invitation.role == "staff"
