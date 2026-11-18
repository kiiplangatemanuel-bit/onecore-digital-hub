from datetime import datetime, timezone
from types import SimpleNamespace

from app.api.workspace_access import _entitled_modules, _organization_module_activation
from app.core.models import Record
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.tenancy import _has_active_module_entitlement


class _ActivationQuery:
    def __init__(self, row):
        self.row = row

    def filter_by(self, **_kwargs):
        return self

    def first(self):
        return self.row


class _SubscriptionQuery:
    def filter(self, *_args):
        return self

    def order_by(self, *_args):
        return self

    def all(self):
        return [SimpleNamespace(status="active", ends_at=None, plan_id=7)]


class _DB:
    def __init__(self, activation=None):
        self.activation = activation

    def query(self, model):
        if model is OrganizationSubscription:
            return _SubscriptionQuery()
        if model is Record:
            return _ActivationQuery(self.activation)
        raise AssertionError(f"Unexpected query model: {model}")

    def get(self, model, _id):
        assert model is SubscriptionPlan
        return SimpleNamespace(is_active=True, entitlements={"modules": ["finance", "hr"]})


def test_entitlements_accept_only_explicit_module_allow_lists():
    assert _entitled_modules({"modules": ["finance", "hr"]}) == {"finance", "hr"}
    assert _entitled_modules({"modules": {"finance": True, "hr": False}}) == {"finance"}
    assert _entitled_modules({}) == set()


def test_existing_organizations_default_to_all_plan_entitlements():
    assert _organization_module_activation(_DB(), 3, {"finance", "hr"}) == {"finance", "hr"}


def test_organization_activation_is_intersected_with_paid_plan():
    row = SimpleNamespace(data={"enabled_modules": ["finance", "not-a-module"]})
    assert _organization_module_activation(_DB(row), 3, {"finance", "hr"}) == {"finance"}


def test_api_entitlement_guard_rejects_disabled_modules_even_when_plan_includes_them():
    row = SimpleNamespace(data={"enabled_modules": ["finance"]})
    db = _DB(row)
    assert _has_active_module_entitlement(db, 3, "finance") is True
    assert _has_active_module_entitlement(db, 3, "hr") is False


def test_existing_organizations_keep_plan_access_until_admin_saves_activation():
    assert _has_active_module_entitlement(_DB(), 3, "hr") is True


def test_organization_module_activation_routes_are_registered():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/workspace/modules" in paths
    assert "get" in paths["/api/v1/workspace/modules"]
    assert "put" in paths["/api/v1/workspace/modules"]
    assert "/api/v1/admin/platform/organizations/{organization_id}/modules" in paths
    assert "put" in paths["/api/v1/admin/platform/organizations/{organization_id}/modules"]
    assert "/api/v1/admin/platform/modules/{module_id}/publish-request" in paths
    assert "post" in paths["/api/v1/admin/platform/modules/{module_id}/publish-request"]
    assert "/api/v1/admin/platform/modules/{module_id}/publish-approval" in paths
    assert "post" in paths["/api/v1/admin/platform/modules/{module_id}/publish-approval"]
    assert "/api/v1/admin/platform/modules/{module_id}/unpublish" in paths
    assert "post" in paths["/api/v1/admin/platform/modules/{module_id}/unpublish"]
