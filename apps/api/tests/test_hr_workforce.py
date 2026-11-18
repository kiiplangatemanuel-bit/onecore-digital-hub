import pytest

from app.main import app
from app.core.hr_workforce_models import HRWorkforceRecord
from app.api.hr_workforce import KINDS, RecordIn, TransitionIn, CandidateInterviewIn, CandidateInterviewOutcomeIn, ContractSignatureIn, _default_onboarding_checklist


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
      "/api/v1/hr/workforce/interviewers",
      "/api/v1/hr/workforce/assignees",
      "/api/v1/hr/workforce/contracts/{record_id}/signature",
      "/api/v1/hr/workforce/candidates/{record_id}/interviews",
      "/api/v1/hr/workforce/candidates/{record_id}/interviews/{interview_id}/outcome",
      "/api/v1/hr/workforce/onboarding/{record_id}/checklist",
      "/api/v1/hr/workforce/onboarding/{record_id}/checklist/{item_id}",
      "/api/v1/hr/self-service/me",
      "/api/v1/hr/self-service/requests",
      "/api/v1/hr/self-service/payslips",
      "/api/v1/hr/self-service/payslips/{payslip_id}.pdf",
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


def test_legacy_employee_linked_hr_records_do_not_leak_across_branches():
    from datetime import datetime, timezone
    from decimal import Decimal
    from types import SimpleNamespace
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.hr_payroll_models import HREmployee
    from app.api.hr_workforce import _scope

    engine = create_engine("sqlite:///:memory:")
    HREmployee.__table__.create(engine)
    HRWorkforceRecord.__table__.create(engine)
    with Session(engine) as db:
        employee = HREmployee(
            organization_id=1, branch_id="branch-b", employee_number="EMP-B",
            first_name="Branch", last_name="B", hire_date=datetime.now(timezone.utc),
            base_salary=Decimal("1000"), created_by=1,
        )
        db.add(employee)
        db.flush()
        db.add_all([
            HRWorkforceRecord(organization_id=1, branch_id=None, employee_id=employee.id,
                              record_type="candidate", title="Legacy branch record", status="applied",
                              created_by=1, updated_by=1),
            HRWorkforceRecord(organization_id=1, branch_id=None, employee_id=None,
                              record_type="candidate", title="Organization-wide record", status="applied",
                              created_by=1, updated_by=1),
        ])
        db.commit()
        membership = SimpleNamespace(organization_id=1, branch_scope="branch-a", _active_branch_id=None)
        visible = _scope(db, membership, "candidate").all()
        assert [row.title for row in visible] == ["Organization-wide record"]
    engine.dispose()


def test_employee_self_service_identity_respects_membership_branch_scope():
    from datetime import datetime, timezone
    from decimal import Decimal
    from types import SimpleNamespace
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.hr_payroll_models import HREmployee
    from app.api.hr_workforce import _employee_for_user

    engine = create_engine("sqlite:///:memory:")
    HREmployee.__table__.create(engine)
    with Session(engine) as db:
        employee_a = HREmployee(
            organization_id=1, branch_id="branch-a", employee_number="A-001",
            first_name="Branch", last_name="A", email="a@example.test",
            hire_date=datetime.now(timezone.utc),
            base_salary=Decimal("1000"), created_by=1,
        )
        employee_b = HREmployee(
            organization_id=1, branch_id="branch-b", employee_number="B-001",
            first_name="Branch", last_name="B", email="b@example.test",
            hire_date=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
            base_salary=__import__("decimal").Decimal("1000"), created_by=1,
        )
        db.add_all([employee_a, employee_b])
        db.commit()
        membership = SimpleNamespace(organization_id=1, branch_scope="branch-a", _active_branch_id=None)
        assert _employee_for_user(db, membership, SimpleNamespace(email="a@example.test")).id == employee_a.id
        try:
            _employee_for_user(db, membership, SimpleNamespace(email="b@example.test"))
            assert False, "self-service must not resolve an employee outside the member's branch"
        except HTTPException as exc:
            assert exc.status_code == 404
    engine.dispose()


def test_candidate_interview_input_requires_timezone_future_date_unique_interviewers_and_https():
    from datetime import datetime, timedelta, timezone
    from pydantic import ValidationError

    valid = {
        "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "interviewer_user_ids": [10, 11], "interview_type": "panel",
        "meeting_url": "https://meet.example.test/room/one", "notes": "Technical panel",
    }
    assert CandidateInterviewIn(**valid).interviewer_user_ids == [10, 11]
    with pytest.raises(ValidationError):
        CandidateInterviewIn(**{**valid, "interviewer_user_ids": [10, 10]})
    with pytest.raises(ValidationError):
        CandidateInterviewIn(**{**valid, "meeting_url": "http://meet.example.test/room/one"})
    with pytest.raises(ValidationError):
        CandidateInterviewIn(**{**valid, "meeting_url": "https://"})
    with pytest.raises(ValidationError):
        CandidateInterviewIn(**{**valid, "meeting_url": "https://user:secret@meet.example.test/room"})
    with pytest.raises(ValidationError):
        CandidateInterviewIn(**{**valid, "meeting_url": "https://meet.example.test:invalid/room"})
    with pytest.raises(ValidationError):
        CandidateInterviewIn(**{**valid, "scheduled_at": "2035-01-01T10:00:00"})
    with pytest.raises(ValidationError):
        CandidateInterviewOutcomeIn(outcome="unknown", feedback="Candidate feedback")


def test_contract_signature_input_requires_https_and_timezone_aware_past_time():
    from datetime import datetime, timezone, timedelta
    from pydantic import ValidationError

    valid = {
        "signed_contract_url": "https://files.example.test/contracts/signed.pdf",
        "signed_at": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
        "signed_by": "Amina Candidate",
    }
    assert ContractSignatureIn(**valid).signed_by == "Amina Candidate"
    with pytest.raises(ValidationError):
        ContractSignatureIn(**{**valid, "signed_contract_url": "http://files.example.test/signed.pdf"})
    with pytest.raises(ValidationError):
        ContractSignatureIn(**{**valid, "signed_contract_url": "https://"})
    with pytest.raises(ValidationError):
        ContractSignatureIn(**{**valid, "signed_contract_url": "https://user:secret@files.example.test/signed.pdf"})
    with pytest.raises(ValidationError):
        ContractSignatureIn(**{**valid, "signed_at": "2026-11-17T10:00:00"})


def test_hire_default_onboarding_checklist_uses_mutable_item_schema():
    items = _default_onboarding_checklist(created_by=42)
    assert len(items) == 6
    assert len({item["id"] for item in items}) == 6
    assert all(item["created_by"] == 42 for item in items)
    assert all(item["completed"] is False for item in items)
    assert all(isinstance(item["title"], str) and item["title"] for item in items)
    assert all(item["assigned_user_id"] is None and item["due_date"] is None for item in items)


def test_signed_contract_evidence_requires_valid_https_and_timezone_aware_past_signature():
    from datetime import datetime, timedelta, timezone
    from pydantic import ValidationError

    valid = {
        "signed_contract_url": "https://documents.example.test/contracts/signed/123",
        "signed_at": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
        "signed_by": "Employee Name",
    }
    assert ContractSignatureIn(**valid).signed_by == "Employee Name"
    for invalid_url in (
        "http://documents.example.test/contracts/123",
        "https://",
        "https://user:secret@documents.example.test/contracts/123",
        "https://documents.example.test:invalid/contracts/123",
    ):
        with pytest.raises(ValidationError):
            ContractSignatureIn(**{**valid, "signed_contract_url": invalid_url})
    with pytest.raises(ValidationError):
        ContractSignatureIn(**{**valid, "signed_at": "2026-11-18T10:00:00"})


def test_employee_leave_overlap_uses_inclusive_dates_and_allows_adjacent_periods():
    from datetime import datetime, timezone
    from app.api.hr_workforce import _leave_periods_overlap

    existing_start = datetime(2026, 12, 10, tzinfo=timezone.utc)
    existing_end = datetime(2026, 12, 12, tzinfo=timezone.utc)
    assert _leave_periods_overlap(
        existing_start, existing_end,
        datetime(2026, 12, 12, tzinfo=timezone.utc),
        datetime(2026, 12, 14, tzinfo=timezone.utc),
    )
    assert not _leave_periods_overlap(
        existing_start, existing_end,
        datetime(2026, 12, 13, tzinfo=timezone.utc),
        datetime(2026, 12, 15, tzinfo=timezone.utc),
    )


def test_self_service_leave_route_is_registered_with_employee_scoped_endpoint():
    operation = app.openapi()["paths"]["/api/v1/hr/self-service/leave"]["post"]
    assert operation["operationId"] == "self_service_submit_leave_api_v1_hr_self_service_leave_post"
