from types import SimpleNamespace

from fastapi import HTTPException
import pytest

from app.api.hr_workforce import _assert_employee_branch_scope, _validated_hr_branch
from app.core.models import Branch


class _Query:
    def __init__(self, row):
        self.row = row
    def filter_by(self, **_filters):
        return self
    def first(self):
        return self.row


class _DB:
    def __init__(self, row):
        self.row = row
    def query(self, model):
        assert model is Branch
        return _Query(self.row)


def test_hr_branch_must_belong_to_organization_and_be_active():
    branch = Branch(id="branch-a", organization_id=12, is_active=True)
    assert _validated_hr_branch(_DB(branch), 12, "branch-a", {"branch-a"}) == "branch-a"


def test_hr_branch_rejects_foreign_or_inactive_branch():
    with pytest.raises(HTTPException) as exc:
        _validated_hr_branch(_DB(None), 12, "branch-other-org", None)
    assert exc.value.status_code == 404


def test_hr_branch_rejects_branch_outside_membership_scope():
    branch = Branch(id="branch-b", organization_id=12, is_active=True)
    with pytest.raises(HTTPException) as exc:
        _validated_hr_branch(_DB(branch), 12, "branch-b", {"branch-a"})
    assert exc.value.status_code == 404


def test_employee_branch_is_checked_even_when_client_omits_workflow_branch():
    employee = SimpleNamespace(branch_id="branch-b")
    with pytest.raises(HTTPException) as exc:
        _assert_employee_branch_scope(employee, {"branch-a"})
    assert exc.value.status_code == 404


def test_employee_without_branch_is_allowed_in_branch_scoped_membership():
    _assert_employee_branch_scope(SimpleNamespace(branch_id=None), {"branch-a"})
    _assert_employee_branch_scope(SimpleNamespace(branch_id="branch-a"), {"branch-a"})


def test_hr_workforce_creation_inherits_employee_branch_and_validates_it():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "hr_workforce.py").read_text(encoding="utf-8")
    start = source.index("def create_workforce_record(")
    section = source[start:source.index("@router.", start + 1)]
    assert "branch_id = employee.branch_id" in section
    assert "_validated_hr_branch(db, membership.organization_id, branch_id, allowed)" in section
    assert "_assert_employee_branch_scope(employee, allowed)" in section


def test_statutory_filing_package_lookup_is_branch_scoped():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "hr_workforce.py").read_text(encoding="utf-8")
    start = source.index("def build_statutory_filing_package(")
    section = source[start:source.index("@router.", start + 1)]
    assert "allowed=branch_scope_ids(membership)" in section
    assert "run_query=run_query.filter(PayrollRun.branch_id.in_(allowed))" in section
    assert 'raise HTTPException(404,"Payroll run not found")' in section
