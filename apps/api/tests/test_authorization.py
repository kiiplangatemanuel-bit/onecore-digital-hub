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
