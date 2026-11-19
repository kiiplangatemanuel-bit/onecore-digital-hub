from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.department_operations import (
    DepartmentIn, TaskIn, _is_department_manager, _require_department_manager,
)


def test_department_contract_requires_real_manager_and_member_ids():
    payload = DepartmentIn(
        name="Finance", code="FIN", manager_user_ids=[12],
        branch_id="branch-a",
    )
    assert payload.code == "FIN"
    assert payload.manager_user_ids == [12]
    with pytest.raises(Exception):
        DepartmentIn(name="F", code="x")


def test_task_contract_rejects_invalid_priority_and_missing_assignee():
    with pytest.raises(Exception):
        TaskIn(department_id=1, title="Close monthly books", assignee_user_id=5, priority="critical")
    with pytest.raises(Exception):
        TaskIn(department_id=1, title="Close monthly books", assignee_user_id=0)


def test_department_manager_is_scoped_to_assigned_department():
    department = SimpleNamespace(data={"manager_user_ids": [12]})
    assert _is_department_manager(department, SimpleNamespace(id=12))
    assert not _is_department_manager(department, SimpleNamespace(id=13))


def test_unassigned_manager_cannot_manage_department():
    department = SimpleNamespace(data={"manager_user_ids": [12]})
    membership = SimpleNamespace(role="manager")
    with pytest.raises(HTTPException) as error:
        _require_department_manager(department, membership, SimpleNamespace(id=13))
    assert error.value.status_code == 403


def test_org_hr_manager_can_review_department():
    department = SimpleNamespace(data={"manager_user_ids": []})
    membership = SimpleNamespace(role="hr_manager")
    _require_department_manager(department, membership, SimpleNamespace(id=20))


def test_department_workflow_routes_are_registered():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/workflows/my-dashboard" in paths
    assert "/api/v1/workflows/departments" in paths
    assert "/api/v1/workflows/departments/{department_id}" in paths
    assert "/api/v1/workflows/departments/{department_id}/restore" in paths
    assert "/api/v1/workflows/department-tasks" in paths
    assert "/api/v1/workflows/department-tasks/{task_id}/submission" in paths
    assert "/api/v1/workflows/department-tasks/{task_id}/review" in paths
    assert "/api/v1/workflows/department-performance" in paths
