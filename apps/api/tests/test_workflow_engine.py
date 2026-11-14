import pytest
from fastapi import HTTPException

from types import SimpleNamespace

from app.api.workflow_engine import _validated_branch_id, validate_definition


def test_workflow_definition_normalizes_sequential_maker_checker_steps():
    result = validate_definition({
        "name": "Purchase approval",
        "module_keys": ["procurement", "accounting", "procurement"],
        "maker_checker": True,
        "steps": [
            {"name": "Department review", "assignee_role": "manager", "sla_hours": 24},
            {"name": "Finance approval", "assignee_user_ids": [12, 13], "sla_hours": 48},
        ],
    })
    assert result["status"] == "active"
    assert result["maker_checker"] is True
    assert result["module_keys"] == ["accounting", "procurement"]
    assert result["steps"][0]["assignee_role"] == "manager"
    assert result["steps"][1]["assignee_user_ids"] == [12, 13]


@pytest.mark.parametrize("payload", [
    {"name": "", "steps": [{"name": "Approve", "assignee_role": "manager"}]},
    {"name": "Missing steps", "steps": []},
    {"name": "No assignee", "steps": [{"name": "Approve"}]},
    {"name": "Invalid SLA", "steps": [{"name": "Approve", "assignee_role": "manager", "sla_hours": 0}]},
    {"name": "Bad IDs", "steps": [{"name": "Approve", "assignee_user_ids": ["12"]}]},
])
def test_workflow_definition_rejects_invalid_approval_chains(payload):
    with pytest.raises(HTTPException) as error:
        validate_definition(payload)
    assert error.value.status_code == 422


def test_workflow_definition_rejects_more_than_twenty_steps():
    with pytest.raises(HTTPException) as error:
        validate_definition({
            "name": "Too many steps",
            "steps": [{"name": f"Step {i}", "assignee_role": "manager"} for i in range(21)],
        })
    assert error.value.status_code == 422



def test_branch_scoped_workflow_requires_explicit_branch():
    membership = SimpleNamespace(organization_id=7, branch_scope="branch-a")
    with pytest.raises(HTTPException) as error:
        _validated_branch_id(None, membership, None)
    assert error.value.status_code == 422
    assert "branch_id is required" in error.value.detail


def test_unrestricted_membership_can_create_organization_wide_workflow():
    membership = SimpleNamespace(organization_id=7, branch_scope="*")
    assert _validated_branch_id(None, membership, None) is None
