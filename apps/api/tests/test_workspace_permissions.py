import pytest

from app.core.authorization import has_effective_permission, request_module_action


class _Query:
    def __init__(self, model, override, role_permission):
        self.model = model
        self.override = override
        self.role_permission = role_permission

    def filter_by(self, **kwargs):
        return self

    def first(self):
        from app.core.models import MembershipPermissionOverride
        return self.override if self.model is MembershipPermissionOverride else self.role_permission


class _DB:
    def __init__(self, override=None, role_permission=None):
        self.override = override
        self.role_permission = role_permission

    def query(self, model):
        return _Query(model, self.override, self.role_permission)


def _membership(role="staff"):
    from types import SimpleNamespace
    return SimpleNamespace(id=8, organization_id=3, role=role)


def test_member_deny_override_takes_precedence_over_role_allow():
    from types import SimpleNamespace
    db = _DB(
        override=SimpleNamespace(allowed=False),
        role_permission=SimpleNamespace(allowed=True),
    )
    assert not has_effective_permission(db, _membership(), "crm", "read")


def test_role_permission_overrides_safe_role_default():
    from types import SimpleNamespace

    db = _DB(role_permission=SimpleNamespace(allowed=True))
    assert has_effective_permission(db, _membership(), "finance", "read")


def test_role_default_is_used_when_no_explicit_entries_exist():
    db = _DB()
    assert has_effective_permission(db, _membership(), "crm", "read")
    assert not has_effective_permission(db, _membership(), "finance", "read")
    assert not has_effective_permission(db, _membership("unknown"), "crm", "read")


def test_http_method_maps_to_permission_action():
    assert request_module_action("/api/v1/crm/leads", "GET") == ("crm", "read")
    assert request_module_action("/api/v1/crm/leads", "POST") == ("crm", "create")
    assert request_module_action("/api/v1/accounting/journals/4/post", "POST") == ("finance", "update")
    assert request_module_action("/api/v1/inventory/products/4", "DELETE") == ("inventory", "delete")
    assert request_module_action("/api/v1/workflows/department-tasks", "POST") == ("workflows", "update")


def test_workspace_permission_admin_routes_are_registered():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/workspace/dashboard" in paths
    assert "/api/v1/workspace/permissions/overrides" in paths
    assert "/api/v1/workspace/permissions/roles" in paths
    assert "/api/v1/workspace/permissions/roles/{role_code}" in paths
    assert "/api/v1/workspace/permissions/memberships/{membership_id}/overrides/{permission_key}" in paths


def test_role_matrix_replacement_endpoint_is_documented():
    from app.main import app

    operation = app.openapi()["paths"]["/api/v1/workspace/permissions/roles/{role_code}"]["put"]
    assert operation["responses"]["200"]


def test_permission_key_validation_rejects_unknown_modules():
    from fastapi import HTTPException
    from app.api.workspace_permissions import _validate_permission_key

    assert _validate_permission_key("finance.read") == "finance.read"
    with pytest.raises(HTTPException):
        _validate_permission_key("platform-admin.read")


@pytest.mark.parametrize("module", [
    "finance", "billing", "crm", "pos", "hr", "inventory", "procurement",
    "workflows", "school", "hospital", "pharmacy", "laboratory", "sacco",
    "property", "hotel", "restaurant", "industry", "documents", "reports", "website",
])
@pytest.mark.parametrize(
    ("method", "expected_action"),
    [("GET", "read"), ("POST", "create"), ("PATCH", "update"), ("DELETE", "delete")],
)
def test_route_permission_mapping_covers_every_tenant_module(module, method, expected_action):
    from app.core.authorization import request_module_action

    resolved = request_module_action(f"/api/v1/{module}/acceptance-resource", method)
    assert resolved == (module, expected_action)


def test_workflow_sensitive_routes_require_manage_or_update_not_create():
    from app.core.authorization import request_module_action

    assert request_module_action("/api/v1/workflows/definitions/12", "PUT") == ("workflows", "manage")
    assert request_module_action("/api/v1/workflows/instances/12/migrate", "POST") == ("workflows", "manage")
    assert request_module_action("/api/v1/workflows/instances/12/decision", "POST") == ("workflows", "update")
    assert request_module_action("/api/v1/workflows/department-tasks", "POST") == ("workflows", "update")
