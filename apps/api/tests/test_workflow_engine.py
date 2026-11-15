import pytest
from fastapi import HTTPException

from types import SimpleNamespace
from datetime import datetime, timedelta, timezone

from app.api.workflow_engine import _validated_branch_id, validate_definition
from app.workers.workflow_escalation_delivery import build_escalation_notification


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
    assert result["steps"][0]["escalation_role"] == "org_admin"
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


def test_branch_scoped_membership_cannot_create_organization_wide_definition():
    membership = SimpleNamespace(organization_id=7, branch_scope="branch-a")
    with pytest.raises(HTTPException) as error:
        _validated_branch_id(None, membership, None)
    assert error.value.status_code == 422
    assert "branch_id is required" in error.value.detail



def test_overdue_workflow_creates_one_role_and_user_targeted_notification():
    now = datetime.now(timezone.utc)
    data = {
        "status": "pending", "title": "Approve supplier invoice",
        "module_key": "accounting", "current_step": 0,
        "due_at": (now - timedelta(minutes=10)).isoformat(),
        "steps": [{"name": "Finance review", "escalation_role": "org_admin"}],
        "assignee_user_ids": [12, 13, 12],
    }
    notification = build_escalation_notification(data, now)
    assert notification["notification_type"] == "workflow_escalation"
    assert notification["recipient_role"] == "org_admin"
    assert notification["recipient_user_ids"] == [12, 13]
    assert notification["module_key"] == "accounting"
    data["escalation_sent_at"] = now.isoformat()
    assert build_escalation_notification(data, now) is None


def test_workflow_escalation_skips_future_and_terminal_instances():
    now = datetime.now(timezone.utc)
    data = {
        "status": "pending", "due_at": (now + timedelta(hours=1)).isoformat(),
        "current_step": 0, "steps": [{"name": "Review"}],
    }
    assert build_escalation_notification(data, now) is None
    data["status"] = "approved"
    data["due_at"] = (now - timedelta(hours=1)).isoformat()
    assert build_escalation_notification(data, now) is None


def test_workflow_notification_fanout_respects_branch_scope():
    from app.services.workflow_notifications import _eligible_memberships

    class Query:
        def __init__(self, rows):
            self.rows = rows
        def filter(self, *_args):
            return self
        def all(self):
            return self.rows

    rows = [
        SimpleNamespace(branch_scope="branch-a", is_active=True, organization_id=7),
        SimpleNamespace(branch_scope="branch-b", is_active=True, organization_id=7),
        SimpleNamespace(branch_scope="*", is_active=True, organization_id=7),
        SimpleNamespace(branch_scope="", is_active=True, organization_id=7),
    ]
    class DB:
        def query(self, _model):
            return Query(rows)

    assert _eligible_memberships(DB(), 7, "branch-a") == [rows[0], rows[2]]
    assert _eligible_memberships(DB(), 7, None) == [rows[2]]


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ({"name": "Any", "assignee_user_ids": [10, 11], "approval_mode": "any"}, 1),
        ({"name": "All", "assignee_user_ids": [10, 11], "approval_mode": "all"}, 2),
        ({"name": "Quorum", "assignee_user_ids": [10, 11, 12], "approval_mode": "quorum", "required_approvals": 2}, 2),
    ],
)
def test_parallel_approval_thresholds_are_normalized(step, expected):
    normalized = validate_definition({"name": "Parallel approvals", "steps": [step]})
    assert normalized["steps"][0]["required_approvals"] == expected


@pytest.mark.parametrize(
    "step",
    [
        {"name": "Bad mode", "assignee_role": "manager", "approval_mode": "everyone"},
        {"name": "All role", "assignee_role": "manager", "approval_mode": "all"},
        {"name": "Quorum role", "assignee_role": "manager", "approval_mode": "quorum", "required_approvals": 2},
        {"name": "Quorum too high", "assignee_user_ids": [10, 11], "approval_mode": "quorum", "required_approvals": 3},
        {"name": "Quorum too low", "assignee_user_ids": [10, 11], "approval_mode": "quorum", "required_approvals": 1},
    ],
)
def test_parallel_approval_rejects_invalid_policy(step):
    with pytest.raises(HTTPException) as error:
        validate_definition({"name": "Invalid parallel", "steps": [step]})
    assert error.value.status_code == 422


def test_quorum_requires_distinct_approvers_and_advances_only_at_threshold():
    from app.api.workflow_engine import _apply_step_decision
    now = datetime.now(timezone.utc)
    data = {
        "status": "pending", "current_step": 0, "maker_user_id": 99,
        "steps": [
            {"name": "Finance quorum", "approval_mode": "quorum",
             "required_approvals": 2, "assignee_user_ids": [10, 11, 12]},
            {"name": "Final review", "approval_mode": "any",
             "required_approvals": 1, "assignee_user_ids": [20],
             "assignee_role": None, "sla_hours": 24},
        ],
        "step_approvals": {}, "history": [],
    }
    assert _apply_step_decision(data, 0, 10, "approve", "first", now) is False
    assert data["status"] == "pending" and data["current_step"] == 0
    assert data["step_approvals"]["0"] == [10]
    with pytest.raises(HTTPException) as error:
        _apply_step_decision(data, 0, 10, "approve", "duplicate", now)
    assert error.value.status_code == 409
    assert _apply_step_decision(data, 0, 11, "approve", "second", now) is True
    assert data["current_step"] == 1 and data["assignee_user_ids"] == [20]
    assert len(data["history"]) == 2


def test_all_approval_policy_completes_final_step_at_threshold():
    from app.api.workflow_engine import _apply_step_decision
    now = datetime.now(timezone.utc)
    data = {
        "status": "pending", "current_step": 0,
        "steps": [{"name": "Board", "approval_mode": "all",
                   "required_approvals": 2, "assignee_user_ids": [1, 2]}],
        "step_approvals": {}, "history": [],
    }
    assert _apply_step_decision(data, 0, 1, "approve", "", now) is False
    assert _apply_step_decision(data, 0, 2, "approve", "", now) is True
    assert data["status"] == "approved" and data["completed_at"] == now.isoformat()


def test_parallel_step_rejection_terminates_without_waiting_for_quorum():
    from app.api.workflow_engine import _apply_step_decision
    now = datetime.now(timezone.utc)
    data = {
        "status": "pending", "current_step": 0,
        "steps": [{"name": "Risk review", "approval_mode": "quorum",
                   "required_approvals": 2, "assignee_user_ids": [1, 2, 3]}],
        "step_approvals": {"0": [1]}, "history": [],
    }
    assert _apply_step_decision(data, 0, 2, "reject", "Material risk", now) is True
    assert data["status"] == "rejected"
    assert data["completed_at"] == now.isoformat()
    assert len(data["history"]) == 1



def test_escalation_worker_requires_restricted_database_role():
    from app.workers.workflow_escalation_delivery import _verify_escalation_runtime_role

    class Result:
        def __init__(self, value):
            self.value = value
        def scalar_one(self):
            return self.value
        def mappings(self):
            return self
        def one_or_none(self):
            return self.value

    class DB:
        def __init__(self, role, superuser=False, bypasses_rls=False):
            self.calls = 0
            self.role = role
            self.flags = {"is_superuser": superuser, "bypasses_rls": bypasses_rls}
        def execute(self, _statement):
            self.calls += 1
            return Result(self.role if self.calls == 1 else self.flags)

    _verify_escalation_runtime_role(DB("onecore_api"))
    for db in (DB("postgres"), DB("onecore_api", superuser=True), DB("onecore_api", bypasses_rls=True)):
        with pytest.raises(RuntimeError, match="onecore_api NOBYPASSRLS"):
            _verify_escalation_runtime_role(db)
