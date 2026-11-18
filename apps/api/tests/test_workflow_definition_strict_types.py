import pytest
from fastapi import HTTPException

from app.api.workflow_engine import validate_definition


@pytest.mark.parametrize("maker_checker", ["false", "true", 0, 1, None, [], {}])
def test_workflow_definition_rejects_non_boolean_maker_checker(maker_checker):
    with pytest.raises(HTTPException) as error:
        validate_definition({
            "name": "Purchase approval",
            "maker_checker": maker_checker,
            "steps": [{"name": "Manager review", "assignee_role": "manager"}],
        })
    assert error.value.status_code == 422
    assert "maker_checker must be a boolean" in error.value.detail


@pytest.mark.parametrize("payload", [
    {"name": None, "steps": [{"name": "Review", "assignee_role": "manager"}]},
    {"name": "Approval", "description": {"unexpected": "object"}, "steps": [{"name": "Review", "assignee_role": "manager"}]},
    {"name": "Approval", "steps": [{"name": None, "assignee_role": "manager"}]},
    {"name": "Approval", "steps": [{"name": "Review", "key": 123, "assignee_role": "manager"}]},
    {"name": "Approval", "steps": [{"name": "Review", "assignee_role": {"role": "manager"}}]},
    {"name": "Approval", "steps": [{"name": "Review", "assignee_role": "manager", "assignee_user_ids": [True]}]},
    {"name": "Approval", "steps": [{"name": "Review", "assignee_role": "manager", "sla_hours": True}]},
    {"name": "Approval", "steps": [{"name": "Review", "assignee_role": "manager", "escalation_role": []}]},
    {"name": "Approval", "steps": [{"name": "Review", "assignee_role": "manager", "approval_mode": []}]},
])
def test_workflow_definition_rejects_coercible_or_invalid_types(payload):
    with pytest.raises(HTTPException) as error:
        validate_definition(payload)
    assert error.value.status_code == 422


def test_workflow_definition_accepts_null_optional_role_and_description():
    result = validate_definition({
        "name": "Approval",
        "description": None,
        "steps": [{"name": "Finance", "assignee_role": None, "assignee_user_ids": [12]}],
    })
    assert result["description"] == ""
    assert result["steps"][0]["assignee_role"] is None
