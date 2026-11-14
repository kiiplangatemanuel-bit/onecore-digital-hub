from app.api.workspace_access import (
    ALL_TENANT_MODULES,
    ROLE_MODULES,
    _entitled_modules,
)


def test_module_entitlements_fail_closed_when_missing_or_malformed():
    assert _entitled_modules(None) == set()
    assert _entitled_modules({}) == set()
    assert _entitled_modules({"modules": "finance,hr"}) == set()


def test_module_entitlements_accept_explicit_list_and_boolean_map():
    assert _entitled_modules({"modules": ["finance", "hr", "finance"]}) == {"finance", "hr"}
    assert _entitled_modules({"modules": {"finance": True, "hr": False, "pos": 1}}) == {"finance"}
    assert _entitled_modules({"modules": "*"}) == ALL_TENANT_MODULES


def test_role_module_grants_are_narrower_than_subscription_entitlements():
    assert "finance" in ROLE_MODULES["org_admin"]
    assert "finance" not in ROLE_MODULES["staff"]
    assert "pos" in ROLE_MODULES["staff"]
    assert "platform-admin" not in ALL_TENANT_MODULES


def test_workspace_access_route_is_registered():
    from app.main import app

    assert "/api/v1/workspace/access" in app.openapi()["paths"]
