from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException
import pytest

from app.api.hr_workforce import _resolve_workforce_branch


def test_employee_branch_is_inherited_when_client_omits_branch():
    assert _resolve_workforce_branch(
        SimpleNamespace(branch_id="branch-a"), None, {"branch-a"}
    ) == "branch-a"


def test_employee_branch_outside_membership_scope_is_rejected():
    with pytest.raises(HTTPException) as error:
        _resolve_workforce_branch(SimpleNamespace(branch_id="branch-b"), None, {"branch-a"})
    assert error.value.status_code == 404


def test_employee_and_requested_workflow_branches_must_match():
    with pytest.raises(HTTPException) as error:
        _resolve_workforce_branch(SimpleNamespace(branch_id="branch-a"), "branch-b", {"branch-a", "branch-b"})
    assert error.value.status_code == 422


def test_requested_branch_must_be_in_membership_scope():
    with pytest.raises(HTTPException) as error:
        _resolve_workforce_branch(None, "branch-b", {"branch-a"})
    assert error.value.status_code == 404


def test_unassigned_employee_can_be_used_without_inventing_branch():
    assert _resolve_workforce_branch(SimpleNamespace(branch_id=None), None, {"branch-a"}) is None


def test_statutory_filing_package_query_is_branch_scoped():
    source = (Path(__file__).parents[1] / "app" / "api" / "hr_workforce.py").read_text(encoding="utf-8")
    start = source.index("def build_statutory_filing_package(")
    section = source[start:source.index("@router.", start + 1)]
    assert "allowed=branch_scope_ids(membership)" in section
    assert "run_query=run_query.filter(PayrollRun.branch_id.in_(allowed))" in section
    assert 'raise HTTPException(404,"Payroll run not found")' in section


def test_employee_self_service_query_filters_branch_scope():
    source = (Path(__file__).parents[1] / "app" / "api" / "hr_workforce.py").read_text(encoding="utf-8")
    start = source.index("def _employee_for_user(")
    section = source[start:source.index("@router.", start + 1)]
    assert "HREmployee.branch_id.in_(allowed)" in section
    assert "HREmployee.branch_id.is_(None)" in section
