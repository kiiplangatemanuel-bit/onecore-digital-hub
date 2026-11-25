from app.api.workspace_access import ALL_TENANT_MODULES, _entitled_modules
from app.core.authorization import ROLE_MODULES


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
    assert "customer-admin" in ALL_TENANT_MODULES


def test_workspace_access_route_is_registered():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/workspace/access" in paths
    assert "/api/v1/workspace/audit" in paths
    assert "get" in paths["/api/v1/workspace/audit"]
    assert "delete" not in paths["/api/v1/workspace/audit"]


def test_operational_api_paths_resolve_to_entitlement_modules():
    from app.core.authorization import module_for_request_path, request_module_action

    assert request_module_action("/api/v1/workspace/organization", "GET") == ("customer-admin", "read")
    assert request_module_action("/api/v1/workspace/organization", "PUT") == ("customer-admin", "update")
    assert request_module_action("/api/v1/workspace/modules", "PUT") == ("customer-admin", "update")
    assert request_module_action("/api/v1/workspace/audit", "GET") == ("customer-admin", "read")
    assert module_for_request_path("/api/v1/accounting/journals") == "finance"
    assert module_for_request_path("/api/v1/accounting/invoices") == "billing"
    assert module_for_request_path("/api/v1/subscriptions/current") == "billing"
    assert module_for_request_path("/api/v1/crm/leads") == "crm"
    assert module_for_request_path("/api/v1/school/learners") == "school"
    assert module_for_request_path("/api/v1/lab/orders") == "laboratory"
    assert module_for_request_path("/api/v1/pharmacy-lab/claims/3/decision") == "billing"
    assert module_for_request_path("/api/v1/integrations/mpesa/stk") == "billing"
    assert module_for_request_path("/api/v1/integrations/mpesa/settlements/import") == "finance"
    assert module_for_request_path("/api/v1/branches") == "customer-admin"
    assert module_for_request_path("/api/v1/workspace/organization") == "customer-admin"
    assert module_for_request_path("/api/v1/workspace/modules") == "customer-admin"
    assert module_for_request_path("/api/v1/workspace/audit") == "customer-admin"
    assert module_for_request_path("/api/v1/workspace/access") is None
    assert module_for_request_path("/api/v1/records/finance") == "finance"
    assert module_for_request_path("/api/v1/finance/journals") == "finance"
    assert module_for_request_path("/api/v1/pharmacy/dispense") == "pharmacy"
    assert module_for_request_path("/api/v1/workspace/access") is None
    assert module_for_request_path("/api/v1/auth/me") is None


def test_verified_branch_scope_is_transaction_local_and_validated():
    from types import SimpleNamespace
    import pytest
    from app.core.security import set_verified_branch_scope

    executed = []
    db = SimpleNamespace(
        info={},
        bind=SimpleNamespace(dialect=SimpleNamespace(name="postgresql")),
        execute=lambda statement, params=None: executed.append((str(statement), params)),
    )
    set_verified_branch_scope(db, "branch-a,branch-b")
    assert db.info["onecore_branch_scope"] == "branch-a,branch-b"
    assert executed[-1][1] == {"branch_scope": "branch-a,branch-b"}

    with pytest.raises(ValueError):
        set_verified_branch_scope(db, "branch-a,,branch-b")
    with pytest.raises(ValueError):
        set_verified_branch_scope(db, "branch-a;DROP")


def test_branch_scope_policy_targets_only_the_api_runtime_role():
    from pathlib import Path

    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0076_branch_scope_rls.py"
    source = migration.read_text(encoding="utf-8")
    assert "'onecore_api'" in source
    assert "'onecore_ci_runtime'" in source
    assert "AS RESTRICTIVE FOR ALL TO {policy_roles}" in source
    assert "AS RESTRICTIVE FOR ALL TO PUBLIC" not in source
    assert "current_setting('app.branch_scope', true)" in source


def test_dashboard_branch_filter_supports_organization_wide_catalog_models():
    from types import SimpleNamespace
    from app.api.workspace_dashboard import _branch_filter

    class Query:
        def filter(self, expression):
            self.filtered = True
            return self

    query = Query()
    model_without_branch = SimpleNamespace(id=1)
    assert _branch_filter(query, model_without_branch, ["branch-a"]) is query
    assert not hasattr(query, "filtered")


def test_selected_branch_overrides_membership_branch_scope():
    from types import SimpleNamespace
    from app.core.authorization import branch_scope_ids, can_access_branch

    membership = SimpleNamespace(branch_scope="*", _active_branch_id="branch-2")
    assert branch_scope_ids(membership) == ["branch-2"]
    assert can_access_branch(membership, "branch-2")
    assert can_access_branch(membership, None)  # organization-wide records remain visible
    assert not can_access_branch(membership, "branch-1")


def _dependency_names(dependant):
    names = set()
    call = getattr(dependant, "call", None)
    if call is not None:
        names.add(getattr(call, "__name__", call.__class__.__name__))
    for child in getattr(dependant, "dependencies", []):
        names.update(_dependency_names(child))
    return names


def test_business_api_routes_are_bound_to_effective_entitlement_dependency():
    from fastapi.routing import APIRoute
    from app.main import app
    from app.core.authorization import module_for_request_path

    token_authenticated_exceptions = (
        "/api/v1/integrations/mpesa/callbacks/",
        "/api/v1/procurement/supplier-settlements/callbacks/",
        "/api/v1/crm/unsubscribe/",
        "/api/v1/files/shared/",
    )
    api_key_only = {"/api/v1/developer/v1/organization"}
    business_prefixes = (
        "/api/v1/accounting", "/api/v1/billing", "/api/v1/inventory",
        "/api/v1/procurement", "/api/v1/pos", "/api/v1/crm",
        "/api/v1/school", "/api/v1/hospital", "/api/v1/healthcare",
        "/api/v1/pharmacy", "/api/v1/pharmacy-lab", "/api/v1/lab",
        "/api/v1/laboratory", "/api/v1/sacco", "/api/v1/property",
        "/api/v1/hotel", "/api/v1/restaurant", "/api/v1/industry",
        "/api/v1/hr", "/api/v1/payroll", "/api/v1/workflows",
        "/api/v1/ai", "/api/v1/developer", "/api/v1/documents",
        "/api/v1/files", "/api/v1/reports", "/api/v1/operations/audit",
        "/api/v1/integrations", "/api/v1/subscriptions",
        "/api/v1/branches", "/api/v1/members", "/api/v1/invitations",
        "/api/v1/workspace/organization", "/api/v1/workspace/modules", "/api/v1/workspace/audit",
        "/api/v1/domains", "/api/v1/branding", "/api/v1/platform/programme",
        "/api/v1/records/",
    )
    unclassified = []
    unguarded = []
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api/v1/"):
            continue
        if any(route.path == prefix or route.path.startswith(prefix + "/") for prefix in business_prefixes):
            if not module_for_request_path(route.path):
                unclassified.append(f"{','.join(sorted(route.methods or []))} {route.path}")
                continue
        if not module_for_request_path(route.path):
            continue
        if route.path in api_key_only or any(route.path.startswith(p) for p in token_authenticated_exceptions):
            continue
        if "active_membership" not in _dependency_names(route.dependant):
            unguarded.append(f"{','.join(sorted(route.methods or []))} {route.path}")
    assert not unclassified, "Business routes missing module entitlement classification: " + ", ".join(unclassified)
    assert not unguarded, "Business routes missing server-side entitlement dependency: " + ", ".join(unguarded)


def test_dashboard_workflow_query_applies_branch_scope_before_limit():
    from types import SimpleNamespace
    from app.api.workspace_dashboard import _workflow_task_query

    calls = []

    class Query:
        def filter_by(self, **kwargs):
            calls.append("filter_by")
            return self

        def filter(self, expression):
            calls.append("filter")
            return self

        def order_by(self, expression):
            calls.append("order_by")
            return self

        def limit(self, value):
            calls.append(("limit", value))
            return self

    db = SimpleNamespace(query=lambda model: Query())
    query = _workflow_task_query(db, 42, ["branch-a"])
    assert isinstance(query, Query)
    assert calls == ["filter_by", "filter", "order_by", ("limit", 500)]


def test_organization_module_activation_supports_multiple_entitlements_without_two_module_cap():
    from types import SimpleNamespace
    from app.api.workspace_access import ModuleActivationIn, _organization_module_activation

    selected = ["finance", "hr", "inventory", "procurement", "school"]
    payload = ModuleActivationIn(modules=selected)
    assert payload.modules == selected

    class Query:
        def filter_by(self, **kwargs):
            return self

        def first(self):
            return SimpleNamespace(data={"enabled_modules": selected + ["ai", "platform-admin"]})

    class DB:
        def query(self, model):
            return Query()

    enabled = _organization_module_activation(DB(), 42, set(selected))
    assert enabled == set(selected)
    assert len(enabled) == 5


def test_onecore_ai_and_platform_administration_are_not_tenant_module_entitlements():
    assert "ai" not in ALL_TENANT_MODULES
    assert "platform-admin" not in ALL_TENANT_MODULES


def test_sacco_specialist_roles_receive_only_sacco_module_and_least_privilege_actions():
    from app.core.authorization import ROLE_MODULES, ROLE_PERMISSIONS

    expected = {
        "sacco_manager": {"read", "create", "update"},
        "sacco_officer": {"read", "create"},
        "sacco_kyc_approver": {"read", "update"},
        "sacco_treasurer": {"read", "create", "update"},
        "sacco_auditor": {"read"},
        "sacco_credit_officer": {"read", "create", "update"},
        "sacco_credit_approver": {"read", "update"},
        "sacco_guarantor_verifier": {"read", "update"},
    }
    for role, actions in expected.items():
        assert ROLE_PERMISSIONS[role] == actions
        assert ROLE_MODULES[role] == {"sacco"}


def test_sacco_specialist_roles_are_supported_by_both_invitation_contracts():
    from app.api.platform_routes import InvitationIn
    from app.api.platform_admin import PlatformInvitationIn

    roles = (
        "sacco_officer", "sacco_manager", "sacco_kyc_approver", "sacco_treasurer",
        "sacco_auditor", "sacco_credit_officer", "sacco_credit_approver",
        "sacco_guarantor_verifier",
    )
    for index, role in enumerate(roles):
        email = f"sacco-role-{index}@example.test"
        assert InvitationIn(email=email, role=role).role == role
        assert PlatformInvitationIn(email=email, role=role, reason="Approved SACCO access").role == role


def test_organization_administration_module_is_not_granted_to_branch_admins():
    from app.core.authorization import ROLE_MODULES
    from app.api.workspace_access import _role_administration_modules

    assert "customer-admin" in ROLE_MODULES["org_admin"]
    assert "customer-admin" not in ROLE_MODULES["branch_admin"]
    assert _role_administration_modules("org_admin") == {"customer-admin", "permissions"}
    assert _role_administration_modules("branch_admin") == set()
    assert _role_administration_modules("manager") == set()
    assert "platform-admin" not in ROLE_MODULES["org_admin"]
    assert "platform-admin" not in ROLE_MODULES["branch_admin"]



def test_workspace_catalog_groups_configured_capabilities_into_nine_solutions(monkeypatch):
    from types import SimpleNamespace
    from app.api import workspace_access
    from app.core.authorization import ALL_TENANT_MODULES, module_for_request_path
    from app.core.models import Record
    from app.core.platform_catalog_models import PlatformModule
    from app.core.platform_solution_models import PlatformSolutionCategory, PlatformSolutionCapability
    from app.services.registration_plans import BOS_CATEGORIES, BOS_CATEGORY_NAMES

    category_rows = [
        SimpleNamespace(id=index, category_key=key, name=BOS_CATEGORY_NAMES[key], sort_order=index)
        for index, key in enumerate(BOS_CATEGORIES, start=1)
    ]
    capability_rows = [
        SimpleNamespace(category_id=index, module_key=module_key)
        for index, (category_key, module_keys) in enumerate(BOS_CATEGORIES.items(), start=1)
        for module_key in module_keys & ALL_TENANT_MODULES
    ]

    class Query:
        def __init__(self, rows):
            self.rows = rows

        def filter_by(self, **_kwargs):
            return self

        def filter(self, *_args, **_kwargs):
            return self

        def first(self):
            return None

        def order_by(self, *_args):
            return self

        def all(self):
            return self.rows

    class DB:
        def query(self, model):
            if model is Record:
                return Query([])
            if model is PlatformModule:
                return Query([
                    SimpleNamespace(module_key=key, status="active")
                    for key in ALL_TENANT_MODULES
                ])
            if model is PlatformSolutionCategory:
                return Query(category_rows)
            if model is PlatformSolutionCapability:
                return Query(capability_rows)
            raise AssertionError(f"Unexpected catalogue query: {model}")

    monkeypatch.setattr(workspace_access, "_has_active_module_entitlement", lambda _db, _org, _key: True)
    monkeypatch.setattr(workspace_access, "has_effective_permission", lambda _db, _membership, _key, _action: True)
    from app.main import app
    result = workspace_access.get_organization_module_catalog(
        request=SimpleNamespace(app=app),
        membership=SimpleNamespace(organization_id=71, role="org_admin"),
        db=DB(),
    )

    assert len(result["solutions"]) == 9
    assert {solution["key"] for solution in result["solutions"]} == {
        "finance-accounting", "people-workforce", "inventory-supply-chain",
        "sales-customer-operations", "education-management", "healthcare-management",
        "hospitality-property", "financial-institutions", "platform-intelligence",
    }
    capabilities = [
        capability
        for solution in result["solutions"]
        for capability in solution["capabilities"]
    ]
    assert capabilities
    assert all(item["available"] for item in capabilities)
    assert all(item["workspace_path"] == f"/app/{item['key']}" for item in capabilities)
    route_paths = [getattr(route, "path", "") for route in app.routes]
    for item in capabilities:
        assert item["api_operations"]
        for operation in item["api_operations"]:
            assert module_for_request_path(operation["path"]) == item["key"]
            assert operation["path"] in route_paths
