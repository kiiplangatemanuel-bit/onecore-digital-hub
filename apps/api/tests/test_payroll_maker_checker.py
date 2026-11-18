import pytest
from fastapi import HTTPException

from app.api.hr_payroll import assert_approval_actor


@pytest.mark.parametrize("role", ["org_admin", "payroll_approver"])
@pytest.mark.parametrize("actor_field", ["creator", "submitter"])
def test_payroll_maker_cannot_approve_own_work_for_any_role(role, actor_field):
    actor_id = 41
    creator_id = actor_id if actor_field == "creator" else 42
    submitter_id = actor_id if actor_field == "submitter" else 43
    membership = type("Membership", (), {"role": role})()

    with pytest.raises(HTTPException) as error:
        assert_approval_actor(
            membership, actor_id, creator_id, submitter_id, "payroll run"
        )

    assert error.value.status_code == 409


def test_different_authorized_payroll_approver_can_approve():
    membership = type("Membership", (), {"role": "payroll_approver"})()

    # This helper enforces separation of duties; endpoint role checks still
    # decide whether the different user is authorized to approve.
    assert_approval_actor(membership, 44, 41, 42, "payroll run")


class _CountQuery:
    def __init__(self, count):
        self.count = count

    def filter(self, *args, **kwargs):
        return self

    def scalar(self):
        return self.count


class _CountDb:
    def __init__(self, active_members):
        self.active_members = active_members

    def query(self, *args, **kwargs):
        return _CountQuery(self.active_members)


def test_sole_active_org_admin_can_self_approve_as_last_resort():
    membership = type("Membership", (), {"role": "org_admin", "organization_id": 7})()
    assert_approval_actor(membership, 41, 41, 42, "payroll run", db=_CountDb(1))


def test_multi_member_org_admin_cannot_self_approve():
    membership = type("Membership", (), {"role": "org_admin", "organization_id": 7})()
    with pytest.raises(HTTPException) as error:
        assert_approval_actor(membership, 41, 41, 42, "payroll run", db=_CountDb(2))
    assert error.value.status_code == 409


def test_payroll_approver_cannot_self_approve_even_in_single_member_tenant():
    membership = type("Membership", (), {"role": "payroll_approver", "organization_id": 7})()
    with pytest.raises(HTTPException) as error:
        assert_approval_actor(membership, 41, 41, 42, "payroll run", db=_CountDb(1))
    assert error.value.status_code == 409
