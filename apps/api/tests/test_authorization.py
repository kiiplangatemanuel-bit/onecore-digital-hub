from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app.core.authorization import (
    require_permission, branch_scope_ids, can_access_branch,
    module_for_request_path, request_module_action,
)

def member(role="staff", scope="*"):
    return SimpleNamespace(role=role, branch_scope=scope)

def test_role_permissions_are_least_privilege():
    require_permission(member("staff"), "read")
    require_permission(member("staff"), "create")
    with pytest.raises(HTTPException) as exc:
        require_permission(member("staff"), "delete")
    assert exc.value.status_code == 403

def test_unknown_role_has_no_permissions():
    with pytest.raises(HTTPException):
        require_permission(member("unexpected"), "read")

def test_wildcard_branch_scope():
    m = member("org_admin", "*")
    assert branch_scope_ids(m) is None
    assert can_access_branch(m, "branch-a")
    assert can_access_branch(m, None)

def test_limited_branch_scope():
    m = member("staff", "branch-a, branch-b")
    assert branch_scope_ids(m) == ["branch-a", "branch-b"]
    assert can_access_branch(m, "branch-a")
    assert not can_access_branch(m, "branch-c")
    assert not can_access_branch(m, None)

def test_empty_branch_scope_denies_all_branches():
    m = member("staff", "")
    assert branch_scope_ids(m) == []
    assert not can_access_branch(m, "branch-a")



@pytest.mark.parametrize(
    ("path", "method", "expected"),
    [
        ("/api/v1/industry/property/leases", "POST", ("industry", "create")),
        ("/api/v1/industry/property/leases/10", "PATCH", ("industry", "update")),
        ("/api/v1/industry/property/leases/10/transition", "POST", ("industry", "update")),
        ("/api/v1/workflows/definitions", "POST", ("workflows", "manage")),
        ("/api/v1/workflows/instances", "POST", ("workflows", "create")),
        ("/api/v1/workflows/instances/10/decision", "POST", ("workflows", "update")),
        ("/api/v1/accounting/invoices", "GET", ("billing", "read")),
        ("/api/v1/pharmacy-lab/claims", "POST", ("billing", "create")),
        ("/api/v1/integrations/mpesa/settlements/10", "POST", ("finance", "create")),
    ],
)
def test_operational_api_paths_resolve_to_expected_module_actions(path, method, expected):
    assert request_module_action(path, method) == expected


def test_branch_selection_narrows_wildcard_membership_to_selected_branch():
    m = member("org_admin", "*")
    m._active_branch_id = "branch-a"
    assert branch_scope_ids(m) == ["branch-a"]
    assert can_access_branch(m, "branch-a")
    assert can_access_branch(m, None)
    assert not can_access_branch(m, "branch-b")


def test_unselected_wildcard_membership_retains_all_branch_access():
    m = member("org_admin", "*")
    assert branch_scope_ids(m) is None
    assert can_access_branch(m, "branch-a")
    assert can_access_branch(m, "branch-b")


@pytest.mark.parametrize(
    ("path", "expected_module"),
    [
        ("/api/v1/school/students", "school"),
        ("/api/v1/hospital/admissions", "hospital"),
        ("/api/v1/healthcare/patients", "hospital"),
        ("/api/v1/pharmacy/dispenses", "pharmacy"),
        ("/api/v1/pharmacy-lab/stock", "pharmacy"),
        ("/api/v1/laboratory/orders", "laboratory"),
        ("/api/v1/lab/orders", "laboratory"),
        ("/api/v1/sacco/loans", "sacco"),
        ("/api/v1/property/leases", "property"),
        ("/api/v1/hotel/reservations", "hotel"),
        ("/api/v1/restaurant/orders", "restaurant"),
        ("/api/v1/industry/services/jobs", "industry"),
        ("/api/v1/developer/credentials", "developer"),
        ("/api/v1/integrations/webhooks", "developer"),
        ("/api/v1/branches", "customer-admin"),
    ],
)
def test_business_api_route_families_are_mapped_to_entitlements(path, expected_module):
    assert module_for_request_path(path) == expected_module


def test_unknown_or_public_auth_paths_are_not_misclassified_as_tenant_modules():
    assert module_for_request_path("/api/v1/auth/login") is None
    assert module_for_request_path("/api/v1/auth/mfa/challenge") is None
    assert module_for_request_path("/api/v1/provider/callback") is None


def test_branch_scope_validation_rejects_duplicate_and_malformed_ids():
    from app.core.security import set_verified_branch_scope

    db = SimpleNamespace(info={}, bind=None)
    with pytest.raises(ValueError, match="Invalid verified branch scope"):
        set_verified_branch_scope(db, "branch-a,branch-a")
    with pytest.raises(ValueError, match="Invalid verified branch scope"):
        set_verified_branch_scope(db, "branch-a,,branch-b")
    with pytest.raises(ValueError, match="Invalid verified branch scope"):
        set_verified_branch_scope(db, "branch/a")


def test_branch_scope_validation_normalizes_verified_ids():
    from app.core.security import set_verified_branch_scope

    db = SimpleNamespace(info={}, bind=None)
    set_verified_branch_scope(db, " branch-a , branch_b-2 ")
    assert db.info["onecore_branch_scope"] == "branch-a,branch_b-2"


def test_selected_branch_keeps_organization_wide_rows_but_denies_other_branches():
    m = member("org_admin", "branch-a,branch-b")
    m._active_branch_id = "branch-a"
    assert can_access_branch(m, None)
    assert can_access_branch(m, "branch-a")
    assert not can_access_branch(m, "branch-b")
    assert branch_scope_ids(m) == ["branch-a"]


def _dependency_calls(dependant):
    calls = {dependant.call}
    for child in dependant.dependencies:
        calls.update(_dependency_calls(child))
    return calls


def test_all_mapped_tenant_api_routes_require_verified_membership_context():
    from fastapi.routing import APIRoute
    from app.main import app
    from app.core.tenancy import active_membership

    uncovered = []
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api/v1/"):
            continue
        if module_for_request_path(route.path) is None:
            continue
        calls = _dependency_calls(route.dependant)
        if active_membership not in calls:
            uncovered.append(f"{','.join(sorted(route.methods or []))} {route.path}")

    assert not uncovered, (
        "Tenant module routes must pass through active_membership for server-side "
        "entitlement, effective permission, tenant and branch context checks. "
        "Move public callbacks/platform-only routes outside tenant module prefixes "
        "or add an explicit, separately tested authentication boundary: "
        + "; ".join(sorted(uncovered))
    )


@pytest.mark.parametrize(
    ("role", "module", "allowed_actions", "denied_actions"),
    [
        ("hospital_clinician", "hospital", {"read", "create", "update"}, {"delete", "manage"}),
        ("hospital_nurse", "hospital", {"read", "create", "update"}, {"delete", "manage"}),
        ("hospital_receptionist", "hospital", {"read", "create"}, {"update", "delete", "manage"}),
        ("pharmacist", "pharmacy", {"read", "create", "update"}, {"delete", "manage"}),
        ("laboratory_technician", "laboratory", {"read", "create", "update"}, {"delete", "manage"}),
        ("hotel_receptionist", "hotel", {"read", "create", "update"}, {"delete", "manage"}),
        ("hotel_manager", "hotel", {"read", "create", "update"}, {"delete", "manage"}),
        ("property_officer", "property", {"read", "create", "update"}, {"delete", "manage"}),
        ("property_manager", "property", {"read", "create", "update"}, {"delete", "manage"}),
        ("finance_controller", "finance", {"read", "create", "update"}, {"delete", "manage"}),
        ("finance_approver", "finance", {"read", "update"}, {"create", "delete", "manage"}),
    ],
)
def test_industry_role_matrix_is_explicit_and_least_privilege(role, module, allowed_actions, denied_actions):
    from app.core.authorization import ROLE_MODULES, ROLE_PERMISSIONS

    assert module in ROLE_MODULES[role]
    assert ROLE_PERMISSIONS[role] == allowed_actions
    for action in allowed_actions:
        require_permission(member(role), action)
    for action in denied_actions:
        with pytest.raises(HTTPException) as exc:
            require_permission(member(role), action)
        assert exc.value.status_code == 403


@pytest.mark.parametrize(
    ("role", "forbidden_module"),
    [
        ("hospital_clinician", "finance"),
        ("hospital_nurse", "billing"),
        ("pharmacist", "finance"),
        ("laboratory_technician", "finance"),
        ("hotel_receptionist", "finance"),
        ("property_officer", "finance"),
        ("finance_approver", "hospital"),
    ],
)
def test_industry_roles_do_not_receive_unrelated_module_access(role, forbidden_module):
    from app.core.authorization import ROLE_MODULES

    assert forbidden_module not in ROLE_MODULES[role]



@pytest.mark.parametrize(
    ("scope", "selected", "expected"),
    [
        ("branch-a", "branch-b", []),
        ("", "branch-a", []),
        ("branch-a,branch-b", "branch-b", ["branch-b"]),
        ("*", "branch-b", ["branch-b"]),
    ],
)
def test_selected_branch_never_expands_membership_scope(scope, selected, expected):
    m = member("staff", scope)
    m._active_branch_id = selected
    assert branch_scope_ids(m) == expected


def test_unauthorized_selected_branch_denies_branch_and_organization_wide_records():
    m = member("staff", "branch-a")
    m._active_branch_id = "branch-b"
    assert not can_access_branch(m, "branch-b")
    assert not can_access_branch(m, None)



@pytest.mark.parametrize(
    ("scope", "selected", "branch_id", "expected"),
    [
        ("branch-a", "branch-b", "branch-b", False),
        ("branch-a", "branch-b", None, False),
        ("", "branch-a", "branch-a", False),
        ("branch-a,branch-b", "branch-b", "branch-a", False),
        ("branch-a,branch-b", "branch-b", "branch-b", True),
        ("*", "branch-b", "branch-b", True),
        ("*", "branch-b", "branch-c", False),
        ("*", "branch-b", None, True),
    ],
)
def test_branch_access_is_intersection_of_membership_and_selected_context(
    scope, selected, branch_id, expected
):
    m = member("org_admin", scope)
    m._active_branch_id = selected
    assert can_access_branch(m, branch_id) is expected


@pytest.mark.parametrize(
    ("path", "method", "expected"),
    [
        ("/api/v1/accounting/journals", "GET", ("finance", "read")),
        ("/api/v1/accounting/journals", "POST", ("finance", "create")),
        ("/api/v1/accounting/journals/7/approve", "POST", ("finance", "update")),
        ("/api/v1/accounting/journals/7", "DELETE", ("finance", "delete")),
        ("/api/v1/inventory/movements", "POST", ("inventory", "create")),
        ("/api/v1/inventory/movements/7/reverse", "POST", ("inventory", "update")),
        ("/api/v1/hospital/admissions", "POST", ("hospital", "create")),
        ("/api/v1/pharmacy/dispenses/7", "POST", ("pharmacy", "update")),
        ("/api/v1/laboratory/orders", "POST", ("laboratory", "create")),
        ("/api/v1/hotel/reservations/7/settle", "POST", ("hotel", "update")),
        ("/api/v1/property/leases/7", "PATCH", ("property", "update")),
    ],
)
def test_sensitive_route_families_have_explicit_module_action_requirements(path, method, expected):
    assert request_module_action(path, method) == expected


def test_finance_approver_cannot_create_but_can_submit_approval_action():
    from app.core.authorization import ROLE_MODULES, ROLE_PERMISSIONS

    role = "finance_approver"
    assert "finance" in ROLE_MODULES[role]
    assert "create" not in ROLE_PERMISSIONS[role]
    assert "update" in ROLE_PERMISSIONS[role]
    with pytest.raises(HTTPException) as denied:
        require_permission(member(role), "create")
    assert denied.value.status_code == 403
    require_permission(member(role), "update")
