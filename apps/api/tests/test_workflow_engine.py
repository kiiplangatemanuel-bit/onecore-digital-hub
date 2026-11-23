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


def test_workflow_definition_supports_parallel_any_all_and_quorum_steps():
    definition = validate_definition({
        "name": "Parallel approval",
        "steps": [
            {"key": "finance", "name": "Finance", "assignee_user_ids": [1, 2], "approval_mode": "all"},
            {"key": "risk", "name": "Risk", "assignee_user_ids": [3, 4, 5], "approval_mode": "any"},
            {"key": "board", "name": "Board", "assignee_user_ids": [6, 7, 8], "approval_mode": "quorum", "quorum": 2},
        ],
    })
    assert [step["key"] for step in definition["steps"]] == ["finance", "risk", "board"]
    assert [step["approval_mode"] for step in definition["steps"]] == ["all", "any", "quorum"]
    assert definition["steps"][2]["quorum"] == 2


@pytest.mark.parametrize("steps", [
    [{"key": "same", "name": "A", "assignee_role": "manager"},
     {"key": "same", "name": "B", "assignee_role": "manager"}],
    [{"name": "Bad mode", "assignee_role": "manager", "approval_mode": "majority"}],
    [{"name": "Bad quorum", "assignee_user_ids": [1, 2], "approval_mode": "quorum", "quorum": 3}],
    [{"name": "Zero quorum", "assignee_role": "manager", "approval_mode": "quorum", "quorum": 0}],
])


def test_workflow_definition_rejects_ambiguous_parallel_approval_rules(steps):
    with pytest.raises(HTTPException) as error:
        validate_definition({"name": "Invalid approvals", "steps": steps})
    assert error.value.status_code == 422




def test_all_approval_mode_waits_for_every_assignee_and_rejects_a_no_vote():
    from app.api.workflow_engine import _record_parallel_decision

    step = {"approval_mode": "all", "eligible_user_ids": [1, 2], "decisions": {}}
    assert _record_parallel_decision(step, 1, "approve") == "pending"
    assert _record_parallel_decision(step, 2, "approve") == "approved"

    rejected = {"approval_mode": "all", "eligible_user_ids": [1, 2], "decisions": {}}
    assert _record_parallel_decision(rejected, 1, "reject") == "rejected"




def test_any_approval_mode_advances_on_first_approval_but_waits_after_one_rejection():
    from app.api.workflow_engine import _record_parallel_decision

    step = {"approval_mode": "any", "eligible_user_ids": [1, 2], "decisions": {}}
    assert _record_parallel_decision(step, 1, "reject") == "pending"
    assert _record_parallel_decision(step, 2, "approve") == "approved"

    all_reject = {"approval_mode": "any", "eligible_user_ids": [1, 2], "decisions": {}}
    assert _record_parallel_decision(all_reject, 1, "reject") == "pending"
    assert _record_parallel_decision(all_reject, 2, "reject") == "rejected"




def test_quorum_approval_advances_at_threshold_and_rejects_when_threshold_impossible():
    from app.api.workflow_engine import _record_parallel_decision

    step = {"approval_mode": "quorum", "quorum": 2, "eligible_user_ids": [1, 2, 3], "decisions": {}}
    assert _record_parallel_decision(step, 1, "approve") == "pending"
    assert _record_parallel_decision(step, 2, "approve") == "approved"

    impossible = {"approval_mode": "quorum", "quorum": 2, "eligible_user_ids": [1, 2, 3], "decisions": {}}
    assert _record_parallel_decision(impossible, 1, "reject") == "pending"
    assert _record_parallel_decision(impossible, 2, "reject") == "rejected"




def test_parallel_decisions_reject_duplicate_and_ineligible_approvers():
    from app.api.workflow_engine import _record_parallel_decision

    step = {"approval_mode": "all", "eligible_user_ids": [1, 2], "decisions": {}}
    _record_parallel_decision(step, 1, "approve")
    with pytest.raises(HTTPException) as duplicate:
        _record_parallel_decision(step, 1, "approve")
    assert duplicate.value.status_code == 409
    with pytest.raises(HTTPException) as outsider:
        _record_parallel_decision(step, 3, "approve")
    assert outsider.value.status_code == 403




def test_workflow_version_update_and_migration_routes_are_registered():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/workflows/definitions/{definition_id}" in paths
    assert "put" in paths["/api/v1/workflows/definitions/{definition_id}"]
    assert "/api/v1/workflows/instances/{instance_id}/migrate" in paths
    assert "post" in paths["/api/v1/workflows/instances/{instance_id}/migrate"]




def test_escalation_worker_rejects_privileged_or_wrong_database_roles():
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




def test_workflow_management_actions_require_manage_permission():
    from app.core.authorization import request_module_action

    assert request_module_action("/api/v1/workflows/definitions/42", "PUT") == ("workflows", "manage")
    assert request_module_action("/api/v1/workflows/instances/42/migrate", "POST") == ("workflows", "manage")




def test_parallel_role_assignees_are_frozen_to_active_branch_memberships():
    from app.api.workflow_engine import _resolve_step_assignees
    from app.core.models import Membership

    rows = [
        SimpleNamespace(user_id=1, role="manager", branch_scope="branch-a"),
        SimpleNamespace(user_id=2, role="manager", branch_scope="branch-b"),
        SimpleNamespace(user_id=3, role="manager", branch_scope="*"),
    ]

    class Query:
        def __init__(self, values, filters=()):
            self.values = values
            self.filters = filters
        def join(self, *_args):
            return self
        def filter(self, *filters):
            return Query(self.values, self.filters + filters)
        def all(self):
            values = self.values
            for condition in self.filters:
                left = getattr(condition, "left", None)
                key = getattr(left, "key", None)
                right = getattr(condition, "right", None)
                expected = getattr(right, "value", None)
                if key == "user_id" and isinstance(expected, (list, tuple, set)):
                    values = [row for row in values if row.user_id in expected]
                elif key == "role" and isinstance(expected, str):
                    values = [row for row in values if row.role == expected]
            return values

    class DB:
        def query(self, model):
            assert model is Membership
            return Query(rows)

    step = {
        "name": "Branch review", "assignee_user_ids": [1],
        "assignee_role": "manager", "approval_mode": "quorum", "quorum": 2,
    }
    resolved = _resolve_step_assignees(DB(), 7, "branch-a", step)
    assert resolved["eligible_user_ids"] == [1, 3]




def test_parallel_quorum_rejects_when_branch_has_too_few_eligible_approvers():
    from app.api.workflow_engine import _resolve_step_assignees
    from app.core.models import Membership

    class Query:
        def join(self, *_args):
            return self
        def filter(self, *_filters):
            return self
        def all(self):
            return [SimpleNamespace(user_id=1, role="manager", branch_scope="branch-a")]

    class DB:
        def query(self, model):
            assert model is Membership
            return Query()

    with pytest.raises(HTTPException, match="quorum exceeds"):
        _resolve_step_assignees(
            DB(), 7, "branch-a",
            {"name": "Board", "assignee_user_ids": [], "assignee_role": "manager",
             "approval_mode": "quorum", "quorum": 2},
        )


@pytest.mark.parametrize("step", [
    {"approval_mode": "any", "eligible_user_ids": [], "decisions": {}},
    {"approval_mode": "any", "eligible_user_ids": [1, 1], "decisions": {}},
    {"approval_mode": "quorum", "eligible_user_ids": [1, 2], "required_approvals": 3, "decisions": {}},
    {"approval_mode": "quorum", "eligible_user_ids": [1, 2], "required_approvals": True, "decisions": {}},
    {"approval_mode": "unknown", "eligible_user_ids": [1, 2], "decisions": {}},
    {"approval_mode": "any", "eligible_user_ids": [1, 2], "decisions": {"99": "approve"}},
    {"approval_mode": "any", "eligible_user_ids": [1, 2], "decisions": {"2": "maybe"}},
])
def test_parallel_decision_rejects_corrupt_persisted_step_state(step):
    from app.api.workflow_engine import _record_parallel_decision

    with pytest.raises(HTTPException) as error:
        _record_parallel_decision(step, 1, "approve")
    assert error.value.status_code == 409


def test_parallel_decision_rejects_invalid_decision_before_mutating_step():
    from app.api.workflow_engine import _record_parallel_decision

    step = {"approval_mode": "any", "eligible_user_ids": [1, 2], "decisions": {}}
    with pytest.raises(HTTPException) as error:
        _record_parallel_decision(step, 1, "skip")
    assert error.value.status_code == 422
    assert step["decisions"] == {}


def test_parallel_decision_supports_legacy_assignee_ids_without_empty_set_fallback():
    from app.api.workflow_engine import _record_parallel_decision

    legacy = {"approval_mode": "any", "assignee_user_ids": [7], "decisions": {}}
    assert _record_parallel_decision(legacy, 7, "approve") == "approved"

    missing = {"approval_mode": "any", "assignee_user_ids": [], "decisions": {}}
    with pytest.raises(HTTPException) as error:
        _record_parallel_decision(missing, 99, "approve")
    assert error.value.status_code == 409


@pytest.mark.parametrize(
    "mode,eligible,required,sequence,expected",
    [
        ("any", [1, 2], None, [(1, "reject")], "pending"),
        ("any", [1, 2], None, [(1, "reject"), (2, "reject")], "rejected"),
        ("any", [1, 2], None, [(1, "approve")], "approved"),
        ("all", [1, 2], None, [(1, "approve")], "pending"),
        ("all", [1, 2], None, [(1, "approve"), (2, "approve")], "approved"),
        ("all", [1, 2], None, [(1, "reject")], "rejected"),
        ("quorum", [1, 2, 3], 2, [(1, "approve")], "pending"),
        ("quorum", [1, 2, 3], 2, [(1, "approve"), (2, "approve")], "approved"),
        ("quorum", [1, 2, 3], 2, [(1, "reject"), (2, "reject")], "rejected"),
    ],
)
def test_parallel_any_all_and_quorum_decision_outcomes(mode, eligible, required, sequence, expected):
    from app.api.workflow_engine import _record_parallel_decision

    step = {"approval_mode": mode, "eligible_user_ids": eligible, "decisions": {}}
    if required is not None:
        step["required_approvals"] = required
    result = None
    for user_id, decision in sequence:
        result = _record_parallel_decision(step, user_id, decision)
    assert result == expected

def test_workflow_approver_directory_filters_to_active_selected_branch():
    from app.api.workflow_engine import _workflow_approver_options

    rows = [
        (SimpleNamespace(is_active=True, role="manager", branch_scope="branch-a"),
         SimpleNamespace(id=10, is_active=True, email="a@example.test", full_name="Branch A")),
        (SimpleNamespace(is_active=True, role="manager", branch_scope="branch-b"),
         SimpleNamespace(id=11, is_active=True, email="b@example.test", full_name="Branch B")),
        (SimpleNamespace(is_active=True, role="org_admin", branch_scope="*"),
         SimpleNamespace(id=12, is_active=True, email="admin@example.test", full_name="Org Admin")),
        (SimpleNamespace(is_active=False, role="manager", branch_scope="branch-a"),
         SimpleNamespace(id=13, is_active=True, email="inactive-membership@example.test", full_name="Inactive Membership")),
        (SimpleNamespace(is_active=True, role="manager", branch_scope="branch-a"),
         SimpleNamespace(id=14, is_active=False, email="disabled-user@example.test", full_name="Disabled User")),
    ]

    branch_a = _workflow_approver_options(rows, "branch-a")
    assert [item["user_id"] for item in branch_a] == [10, 12]
    organization_wide = _workflow_approver_options(rows, None)
    assert [item["user_id"] for item in organization_wide] == [12]

def test_workflow_approver_directory_route_is_registered():
    from app.main import app

    assert "/api/v1/workflows/approvers" in app.openapi()["paths"]



@pytest.mark.parametrize(
    ("maker_checker", "maker_user_id", "actor_user_id", "expected_status"),
    [
        (True, 41, 41, 403),
        (True, 41, 42, None),
        (False, 41, 41, None),
        (True, None, 41, None),
    ],
)
def test_workflow_maker_checker_requires_independent_approver(
    maker_checker, maker_user_id, actor_user_id, expected_status
):
    from app.api.workflow_engine import _assert_maker_checker_separation

    data = {"maker_checker": maker_checker, "maker_user_id": maker_user_id}
    if expected_status:
        with pytest.raises(HTTPException) as denied:
            _assert_maker_checker_separation(data, actor_user_id)
        assert denied.value.status_code == expected_status
    else:
        _assert_maker_checker_separation(data, actor_user_id)
