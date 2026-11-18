from app.main import app
from app.core.hr_workforce_models import HRWorkforceRecord
from app.api.hr_workforce import KINDS, RecordIn, TransitionIn


def test_workforce_model_is_tenant_scoped_and_indexed():
    assert HRWorkforceRecord.__tablename__ == "hr_workforce_records"
    indexes={i.name for i in HRWorkforceRecord.__table__.indexes}
    assert "ix_hr_workforce_org_type_status" in indexes
    assert "ix_hr_workforce_employee_type" in indexes


def test_all_requested_hr_lifecycle_routes_are_registered():
    paths=app.openapi()["paths"]
    expected={
      "/api/v1/hr/workforce/{collection}",
      "/api/v1/hr/workforce/{collection}/{record_id}/transition",
      "/api/v1/hr/workforce/candidates/{record_id}/hire",
      "/api/v1/hr/self-service/me",
      "/api/v1/hr/self-service/requests",
      "/api/v1/hr/self-service/payslips",
      "/api/v1/hr/self-service/leave",
      "/api/v1/hr/statutory-filings/from-payroll/{run_id}",
    }
    assert expected.issubset(paths)


def test_workflow_collections_cover_all_requested_domains():
    assert set(KINDS)=={
      "candidates","contracts","onboarding","shifts","reviews","training",
      "disciplinary","statutory-filings","payment-instructions"
    }
    assert KINDS["candidates"][1] >= {"applied","screening","shortlisted","interview","offered","hired","rejected"}
    assert KINDS["contracts"][1] >= {"draft","pending_signature","active","renewal_due","expired","terminated"}
    assert KINDS["statutory-filings"][1] >= {"draft","review","approved","ready_to_submit","submitted","accepted","rejected","paid","reconciled"}


def test_workforce_input_rejects_empty_titles_and_transition_reasons():
    try:
        RecordIn(title=" ")
        assert False, "blank title should be rejected"
    except ValueError:
        pass
    try:
        TransitionIn(status="active",reason="x")
        assert False, "short reason should be rejected"
    except ValueError:
        pass


def test_employee_linked_workforce_records_inherit_employee_branch():
    from types import SimpleNamespace
    from app.api.hr_workforce import _resolve_workforce_branch

    employee = SimpleNamespace(branch_id="branch-a")
    assert _resolve_workforce_branch(employee, None, ["branch-a", "branch-b"]) == "branch-a"
    assert _resolve_workforce_branch(employee, "branch-a", ["branch-a"]) == "branch-a"


def test_employee_linked_workforce_records_cannot_cross_branch_scope():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.api.hr_workforce import _resolve_workforce_branch

    employee = SimpleNamespace(branch_id="branch-b")
    try:
        _resolve_workforce_branch(employee, None, ["branch-a"])
        assert False, "cross-branch employee access should be rejected"
    except HTTPException as exc:
        assert exc.status_code == 404


def test_employee_linked_workforce_records_cannot_be_reassigned_to_another_branch():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.api.hr_workforce import _resolve_workforce_branch

    employee = SimpleNamespace(branch_id="branch-a")
    try:
        _resolve_workforce_branch(employee, "branch-b", ["branch-a", "branch-b"])
        assert False, "employee record must stay with the employee's branch"
    except HTTPException as exc:
        assert exc.status_code == 422


def test_branch_scoped_workforce_records_require_an_authorized_branch():
    from fastapi import HTTPException
    from app.api.hr_workforce import _resolve_workforce_branch

    try:
        _resolve_workforce_branch(None, "branch-b", ["branch-a"])
        assert False, "out-of-scope branch should be rejected"
    except HTTPException as exc:
        assert exc.status_code == 404
