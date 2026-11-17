from types import SimpleNamespace

from app.core.authorization import has_effective_permission


class _Query:
    def __init__(self, row):
        self.row = row

    def filter_by(self, **_kwargs):
        return self

    def first(self):
        return self.row


class _PermissionDB:
    def __init__(self, *, override=None, role_permission=None):
        self.override = override
        self.role_permission = role_permission

    def query(self, model):
        from app.core.models import MembershipPermissionOverride, OrganizationRolePermission
        if model is MembershipPermissionOverride:
            return _Query(self.override)
        if model is OrganizationRolePermission:
            return _Query(self.role_permission)
        raise AssertionError(f"Unexpected permission model: {model}")


def _membership():
    return SimpleNamespace(
        id=42,
        organization_id=7,
        role="staff",
        _effective_permission_cache={},
    )


def test_individual_deny_override_takes_precedence_over_role_allow():
    db = _PermissionDB(
        override=SimpleNamespace(allowed=False),
        role_permission=SimpleNamespace(allowed=True),
    )
    assert has_effective_permission(db, _membership(), "inventory", "read") is False


def test_individual_allow_override_takes_precedence_over_role_deny():
    db = _PermissionDB(
        override=SimpleNamespace(allowed=True),
        role_permission=SimpleNamespace(allowed=False),
    )
    assert has_effective_permission(db, _membership(), "inventory", "read") is True


def test_role_matrix_deny_takes_precedence_over_role_default_allow():
    db = _PermissionDB(role_permission=SimpleNamespace(allowed=False))
    assert has_effective_permission(db, _membership(), "inventory", "read") is False


def test_role_default_is_used_only_when_no_override_or_role_entry_exists():
    db = _PermissionDB()
    assert has_effective_permission(db, _membership(), "inventory", "read") is True
    assert has_effective_permission(db, _membership(), "finance", "read") is False


def test_organization_access_routes_are_registered():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/workspace/organization" in paths
    assert "get" in paths["/api/v1/workspace/organization"]
    assert "put" in paths["/api/v1/workspace/organization"]
    assert "/api/v1/workspace/permissions/roles/{role_code}" in paths
    assert "/api/v1/workspace/permissions/memberships/{membership_id}/overrides/{permission_key}" in paths
    assert "/api/v1/invitations/accept" in paths
    assert "/api/v1/invitations/{invitation_id}" in paths
