import pytest
from decimal import Decimal

from app.main import app
from app.api.hr_workforce import KINDS, RecordIn, TransitionIn, CandidateInterviewIn, CandidateInterviewOutcomeIn, ContractSignatureIn, _default_onboarding_checklist, OfferCreateIn, OfferAcceptanceIn, OfferContractIn, EmployeeOnboardingProfileIn, EmployeeBankDetailsIn, OnboardingDocumentReviewIn, BankDetailsVerificationIn, _encrypt_hr_onboarding_profile, _decrypt_hr_onboarding_profile, HireFromAcceptedOfferIn, issue_candidate_offer, attach_offer_contract, accept_candidate_offer, hire_candidate, OffboardingRequestIn, OffboardingDecisionIn, OffboardingCompletionIn, EmployeeResignationIn
from app.core.hr_workforce_models import HRWorkforceRecord, HROffer, HROnboardingTask, HREmployeeOnboardingDocument\nfrom app.core.hr_payroll_models import HREmployee
from app.core.models import Organization, User, Membership, AuditEvent




def test_hr_employee_onboarding_document_model_is_tenant_employee_and_branch_scoped():
    assert HREmployeeOnboardingDocument.__tablename__ == "hr_employee_onboarding_documents"
    indexes={i.name for i in HREmployeeOnboardingDocument.__table__.indexes}
    assert "ix_hr_onboarding_document_org_employee_type" in indexes
    assert "ix_hr_onboarding_document_org_branch_status" in indexes


def test_employee_onboarding_profile_requires_contact_and_personal_details():
    profile=EmployeeOnboardingProfileIn(
        phone="+254700000000",date_of_birth="1995-01-01",
        residential_address="Nairobi, Kenya",emergency_contact_name="Emergency Contact",
        emergency_contact_phone="+254711111111",
    )
    assert profile.date_of_birth.isoformat()=="1995-01-01"
    with pytest.raises(Exception):
        EmployeeOnboardingProfileIn(
            phone="1",date_of_birth="2099-01-01",residential_address="x",
            emergency_contact_name="x",emergency_contact_phone="1",
        )


def test_employee_onboarding_profile_is_encrypted_at_rest(monkeypatch):
    import app.api.hr_workforce as workforce
    monkeypatch.setattr(workforce.settings,"secret_key","test-hr-onboarding-secret-key-"+"x"*40)
    profile={"date_of_birth":"1995-01-01","residential_address":"Private residential address"}
    encrypted=_encrypt_hr_onboarding_profile(profile)
    assert "Private residential address" not in encrypted
    assert _decrypt_hr_onboarding_profile(encrypted)==profile


def test_offer_create_contract_snapshot_is_all_or_none():
    from datetime import date, timedelta
    from pydantic import ValidationError
    valid=OfferCreateIn(position="Accountant",department="Finance",salary=Decimal("85000"),
        currency="KES",employment_type="permanent",valid_until=date.today()+timedelta(days=5),
        contract_file_id=9,terms_version="employment-v3",terms_text="Employment terms and conditions "*4)
    assert valid.contract_file_id==9
    with pytest.raises(ValidationError):
        OfferCreateIn(position="Accountant",department="Finance",salary=Decimal("85000"),
            currency="KES",employment_type="permanent",valid_until=date.today()+timedelta(days=5),
            contract_file_id=9)


def test_offer_acceptance_requires_true_consent_and_versioned_terms():
    from pydantic import ValidationError
    payload=OfferAcceptanceIn(
        terms_accepted=True,terms_version="employment-v2",
        acceptance_note="I have reviewed and accept the contract",
        acceptance_reference="EMP-ACCEPT-2026-001",
    )
    assert payload.terms_version=="employment-v2"
    with pytest.raises(ValidationError):
        OfferAcceptanceIn(
            terms_accepted=False,terms_version="employment-v2",
            acceptance_note="I have reviewed and accept the contract",
            acceptance_reference="EMP-ACCEPT-2026-001",
        )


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
      "/api/v1/hr/self-service/onboarding",
      "/api/v1/hr/self-service/onboarding/documents/{document_type}",
      "/api/v1/hr/workforce/offers/{offer_id}/contract",
      "/api/v1/hr/self-service/offers/{offer_id}/contract",
      "/api/v1/hr/self-service/requests",
      "/api/v1/hr/self-service/payslips",
      "/api/v1/hr/self-service/payslips/{payslip_id}.pdf",
      "/api/v1/hr/self-service/leave",
      "/api/v1/hr/statutory-filings/from-payroll/{run_id}",
      "/api/v1/hr/self-service/offboarding",
      "/api/v1/hr/offboarding",
      "/api/v1/hr/employees/{employee_id}/offboarding",
      "/api/v1/hr/offboarding/{record_id}/decision",
      "/api/v1/hr/offboarding/{record_id}/complete",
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


def test_structured_interview_models_enforce_unique_panel_and_evaluation_records():
    from app.core.hr_workforce_models import (
        HRInterview, HRInterviewPanelist, HRInterviewEvaluation, HRInterviewEvaluationScore,
    )
    assert HRInterview.__tablename__ == "hr_interviews"
    assert HRInterviewPanelist.__table__.constraints
    panel_uniques = {constraint.name for constraint in HRInterviewPanelist.__table__.constraints
                     if getattr(constraint, "name", None)}
    evaluation_uniques = {constraint.name for constraint in HRInterviewEvaluation.__table__.constraints
                          if getattr(constraint, "name", None)}
    score_uniques = {constraint.name for constraint in HRInterviewEvaluationScore.__table__.constraints
                     if getattr(constraint, "name", None)}
    assert "uq_hr_interview_panelist" in panel_uniques
    assert "uq_hr_interview_evaluator" in evaluation_uniques
    assert "uq_hr_eval_criterion" in score_uniques


def test_structured_interview_routes_are_registered():
    paths = app.openapi()["paths"]
    assert "/api/v1/hr/workforce/candidates/{candidate_id}/interviews" in paths
    assert "/api/v1/hr/interviews/{interview_id}/evaluations" in paths
    assert "get" in paths["/api/v1/hr/interviews/{interview_id}/evaluations"]
    assert "/api/v1/hr/interviews/{interview_id}/reschedule" in paths
    assert "/api/v1/hr/interviews/{interview_id}/cancel" in paths
    assert "/api/v1/hr/interviews/{interview_id}/attendance" in paths
    assert "post" in paths["/api/v1/hr/interviews/{interview_id}/reschedule"]
    assert "post" in paths["/api/v1/hr/interviews/{interview_id}/cancel"]



def test_interview_input_requires_timezone_and_unique_interviewers():
    from datetime import datetime, timedelta, timezone
    import pytest
    from app.api.hr_workforce import InterviewIn

    with pytest.raises(ValueError):
        InterviewIn(stage="first_round", starts_at=datetime(2026, 12, 1, 9),
                    ends_at=datetime(2026, 12, 1, 10), timezone_name="Africa/Nairobi",
                    interviewer_user_ids=[1])
    with pytest.raises(ValueError):
        InterviewIn(stage="panel", starts_at=datetime(2026, 12, 1, 9, tzinfo=timezone.utc),
                    ends_at=datetime(2026, 12, 1, 10, tzinfo=timezone.utc), timezone_name="UTC",
                    interviewer_user_ids=[1, 1])
    with pytest.raises(ValueError):
        InterviewIn(stage="technical", starts_at=datetime(2026, 12, 1, 10, tzinfo=timezone.utc),
                    ends_at=datetime(2026, 12, 1, 9, tzinfo=timezone.utc), timezone_name="UTC",
                    interviewer_user_ids=[1])
    with pytest.raises(ValueError):
        InterviewIn(stage="technical", starts_at=datetime(2026, 12, 1, 9, tzinfo=timezone.utc),
                    ends_at=datetime(2026, 12, 1, 10, tzinfo=timezone.utc), timezone_name="Mars/Olympus",
                    interviewer_user_ids=[1])
    with pytest.raises(ValueError):
        InterviewIn(stage="technical", starts_at=datetime(2026, 12, 1, 9, tzinfo=timezone.utc),
                    ends_at=datetime(2026, 12, 1, 10, tzinfo=timezone.utc), timezone_name="UTC",
                    interviewer_user_ids=[True])


def test_interview_evaluation_input_rejects_duplicate_criteria_and_out_of_range_scores():
    import pytest
    from app.api.hr_workforce import InterviewEvaluationIn

    base = {"recommendation":"yes","feedback":"Evidence-based assessment"}
    with pytest.raises(ValueError):
        InterviewEvaluationIn(**base, scores=[
            {"criterion_code":"technical","criterion_label":"Technical ability","weight":"1","score":"4"},
            {"criterion_code":"technical","criterion_label":"Technical ability","weight":"1","score":"3"},
        ])
    with pytest.raises(ValueError):
        InterviewEvaluationIn(**base, scores=[
            {"criterion_code":"technical","criterion_label":"Technical ability","weight":"1","score":"6"},
        ])



def test_onboarding_task_model_and_activation_routes_are_registered():
    from app.core.hr_workforce_models import HROnboardingTask
    assert HROnboardingTask.__tablename__=="hr_onboarding_tasks"
    indexes={index.name for index in HROnboardingTask.__table__.indexes}
    assert "ix_hr_onboarding_task_org_employee_status" in indexes
    paths=app.openapi()["paths"]
    assert "/api/v1/hr/employees/{employee_id}/onboarding/tasks" in paths
    assert "/api/v1/hr/employees/{employee_id}/onboarding/tasks/{task_id}/complete" in paths
    assert "/api/v1/hr/employees/{employee_id}/onboarding/activate" in paths


def test_self_service_employee_lookup_denies_pending_onboarding_employee():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.database import Base
    from app.core.hr_payroll_models import HREmployee
    from app.api.hr_workforce import _employee_for_user
    from app.core.models import Organization, User, Membership

    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org=Organization(name="Pending Employee",slug="pending-employee",currency="KES")
            user=User(email="pending.employee@example.test",password_hash="unused")
            db.add_all([org,user]);db.flush()
            membership=Membership(user_id=user.id,organization_id=org.id,role="employee",is_active=True,branch_scope="*")
            employee=HREmployee(organization_id=org.id,employee_number="PENDING-1",
                first_name="Pending",last_name="Worker",email=user.email,employment_status="pending_onboarding",
                hire_date=datetime(2026,11,1,tzinfo=timezone.utc),base_salary=Decimal("50000.00"),created_by=user.id)
            db.add_all([membership,employee]);db.commit()
            with pytest.raises(HTTPException) as denied:
                _employee_for_user(db,membership,user)
            assert denied.value.status_code==404
    finally:
        engine.dispose()



def test_onboarding_activation_requires_completed_tasks_and_independent_approver():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.database import Base
    from app.core.models import Organization, User, Membership
    from app.core.hr_payroll_models import HREmployee
    from app.core.hr_workforce_models import HROnboardingTask
    from app.api.hr_workforce import activate_employee_after_onboarding, OnboardingActivateIn

    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org=Organization(name="Onboarding Tenant",slug="onboarding-tenant",currency="KES")
            maker=User(email="onboarding-maker@example.test",password_hash="unused")
            checker=User(email="onboarding-checker@example.test",password_hash="unused")
            db.add_all([org,maker,checker]);db.flush()
            maker_membership=Membership(user_id=maker.id,organization_id=org.id,role="org_admin",is_active=True,branch_scope="*")
            checker_membership=Membership(user_id=checker.id,organization_id=org.id,role="org_admin",is_active=True,branch_scope="*")
            employee=HREmployee(organization_id=org.id,employee_number="ONB-001",
                first_name="New",last_name="Employee",email="new.employee@example.test",
                employment_status="pending_onboarding",hire_date=datetime(2026,11,1,tzinfo=timezone.utc),
                base_salary=Decimal("50000.00"),created_by=maker.id)
            db.add_all([maker_membership,checker_membership,employee]);db.flush()
            completed=HROnboardingTask(organization_id=org.id,employee_id=employee.id,
                task_code="identity",title="Verify identity",required=True,status="completed",
                completed_by=maker.id,completed_at=datetime.now(timezone.utc),created_by=maker.id)
            pending=HROnboardingTask(organization_id=org.id,employee_id=employee.id,
                task_code="contract",title="Approve contract",required=True,status="pending",created_by=maker.id)
            db.add_all([completed,pending]);db.commit()

            with pytest.raises(HTTPException) as incomplete:
                activate_employee_after_onboarding(employee.id,
                    OnboardingActivateIn(reason="Attempt before all tasks are done"),checker_membership,checker,db)
            assert incomplete.value.status_code==409
            with pytest.raises(HTTPException) as self_activation:
                activate_employee_after_onboarding(employee.id,
                    OnboardingActivateIn(reason="Maker attempts own activation"),maker_membership,maker,db)
            assert self_activation.value.status_code==403
            pending.status="completed";pending.completed_by=maker.id;pending.completed_at=datetime.now(timezone.utc)
            db.commit()
            result=activate_employee_after_onboarding(employee.id,
                OnboardingActivateIn(reason="All onboarding checks independently verified"),checker_membership,checker,db)
            assert result["employment_status"]=="active"
            assert result["access_enabled"] is True
            assert db.query(HREmployee).filter_by(id=employee.id).one().employment_status=="active"
    finally:
        engine.dispose()


def test_interviewer_conflict_declaration_recuses_panelist_from_evaluation():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.database import Base
    from app.core.models import Organization, User, Membership, AuditEvent
    from app.core.hr_workforce_models import HRInterview, HRInterviewPanelist, HRInterviewEvaluation
    from app.api.hr_workforce import (
        InterviewConflictIn, InterviewEvaluationIn, InterviewEvaluationScoreIn,
        declare_interview_conflict, submit_interview_evaluation,
    )
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org=Organization(name="Interview COI Tenant",slug="interview-coi",currency="KES")
            interviewer=User(email="panelist@example.test",password_hash="unused")
            db.add_all([org,interviewer]);db.flush()
            membership=Membership(user_id=interviewer.id,organization_id=org.id,
                role="org_admin",is_active=True,branch_scope="*")
            candidate=HRWorkforceRecord(organization_id=org.id,record_type="candidate",
                title="Candidate A",status="interview",payload={},created_by=interviewer.id,
                updated_by=interviewer.id)
            db.add_all([membership,candidate]);db.flush()
            interview=HRInterview(organization_id=org.id,candidate_record_id=candidate.id,
                stage="technical",starts_at=datetime(2026,12,1,9,tzinfo=timezone.utc),
                ends_at=datetime(2026,12,1,10,tzinfo=timezone.utc),timezone_name="Africa/Nairobi",
                status="scheduled",created_by=interviewer.id,updated_by=interviewer.id)
            db.add(interview);db.flush()
            panelist=HRInterviewPanelist(organization_id=org.id,interview_id=interview.id,
                user_id=interviewer.id)
            db.add(panelist);db.commit()
            result=declare_interview_conflict(interview.id,interviewer.id,
                InterviewConflictIn(reason="I have a close personal relationship with this applicant"),
                membership,interviewer,db)
            assert result["status"]=="recused"
            assert panelist.conflict_of_interest is True
            assert db.query(AuditEvent).filter_by(
                organization_id=org.id,action="hr.interview.conflict_declared").count()==1
            evaluation=InterviewEvaluationIn(
                recommendation="hold",feedback="Cannot provide an impartial evaluation",
                scores=[InterviewEvaluationScoreIn(criterion_code="technical",
                    criterion_label="Technical ability",weight=Decimal("1"),score=Decimal("3"))])
            with pytest.raises(HTTPException) as denied:
                submit_interview_evaluation(interview.id,evaluation,membership,interviewer,db)
            assert denied.value.status_code==409
            assert db.query(HRInterviewEvaluation).count()==0
    finally:
        engine.dispose()


def test_interview_conflict_route_is_registered():
    path="/api/v1/hr/interviews/{interview_id}/panelists/{interviewer_user_id}/conflict"
    assert "post" in app.openapi()["paths"][path]


def test_offer_acceptance_is_required_before_hiring_and_not_a_generic_transition():
    paths=app.openapi()["paths"]
    assert "/api/v1/hr/workforce/candidates/{candidate_id}/offers" in paths
    assert "/api/v1/hr/workforce/offers/{offer_id}/accept" in paths
    assert "/api/v1/hr/self-service/offers" in paths
    assert "/api/v1/hr/self-service/offers/{offer_id}/accept" in paths
    assert "/api/v1/hr/self-service/offers/{offer_id}/decline" in paths
    assert "/api/v1/hr/workforce/offers/{offer_id}/withdraw" in paths
    assert "/api/v1/hr/workforce/candidates/{record_id}/hire" in paths
    # Only the dedicated applicant acceptance route may move a candidate to
    # offer_accepted; generic HR status transitions cannot forge acceptance.
    assert "offer_accepted" not in KINDS["candidates"][1]
    assert "offered" not in KINDS["candidates"][1]


def test_offer_schema_requires_valid_compensation_and_expiry():
    from datetime import date, timedelta
    from pydantic import ValidationError
    offer=OfferCreateIn(position="Accountant",department="Finance",salary=Decimal("85000.00"),
        currency="KES",employment_type="permanent",valid_until=date.today()+timedelta(days=7))
    assert offer.salary==Decimal("85000.00")
    with pytest.raises(ValidationError):
        OfferCreateIn(position="Accountant",department="Finance",salary=Decimal("0"),
            currency="KES",employment_type="permanent",valid_until=date.today()+timedelta(days=7))
    with pytest.raises(ValidationError):
        OfferCreateIn(position="Accountant",department="Finance",salary=Decimal("85000"),
            currency="KES",employment_type="permanent",valid_until=date.today()-timedelta(days=1))


def test_offer_acceptance_payload_requires_traceable_reference():
    from pydantic import ValidationError
    accepted=OfferAcceptanceIn(terms_accepted=True,terms_version="employment-v1",
        acceptance_note="I accept the employment terms",acceptance_reference="SIGNED-OFFER-2026-001")
    assert accepted.acceptance_reference=="SIGNED-OFFER-2026-001"
    with pytest.raises(ValidationError):
        OfferAcceptanceIn(terms_accepted=True,terms_version="employment-v1",acceptance_note="ok",acceptance_reference="x")


def test_employment_offers_use_typed_tenant_branch_model():
    assert HROffer.__tablename__ == "hr_job_offers"
    indexes={index.name for index in HROffer.__table__.indexes}
    assert "ix_hr_job_offer_org_candidate_status" in indexes
    assert "ix_hr_job_offer_org_branch_status" in indexes
    assert HROffer.__table__.c.salary.type.precision == 18
    assert HROffer.__table__.c.salary.type.scale == 2


def test_recruitment_offer_acceptance_creates_employee_from_accepted_terms(monkeypatch):
    from datetime import date, timedelta, datetime, timezone
    import app.api.hr_workforce as workforce
    engine=create_engine("sqlite://")
    from app.core.database import Base
    Base.metadata.create_all(engine)
    monkeypatch.setattr(workforce,"require_hr_write",lambda *args,**kwargs:None)
    monkeypatch.setattr(workforce,"branch_or_404",lambda *args,**kwargs:None)
    monkeypatch.setattr(workforce,"can_access_branch",lambda *args,**kwargs:True)
    try:
        with Session(engine) as db:
            org=Organization(name="Offer Tenant",slug="offer-tenant",currency="KES")
            hr_user=User(email="hr-offer@example.test",password_hash="unused")
            applicant=User(email="applicant@example.test",password_hash="unused")
            db.add_all([org,hr_user,applicant]);db.flush()
            hr_membership=Membership(user_id=hr_user.id,organization_id=org.id,role="org_admin",
                is_active=True,branch_scope="*")
            applicant_membership=Membership(user_id=applicant.id,organization_id=org.id,role="employee",
                is_active=True,branch_scope="*")
            candidate=HRWorkforceRecord(organization_id=org.id,record_type="candidate",
                title="Finance applicant",status="interview",
                payload={"Candidate email":"applicant@example.test"},
                created_by=hr_user.id,updated_by=hr_user.id)
            from app.core.hr_payroll_models import HREmployee
            from app.core.models import Record
            manager = HREmployee(
                organization_id=org.id, employee_number="OFFER-MGR-001",
                first_name="HR", last_name="Manager", employment_status="active",
                hire_date=datetime.now(timezone.utc), base_salary=Decimal("120000.00"),
                created_by=hr_user.id,
            )
            department = Record(
                organization_id=org.id, module_key="hr", record_type="department",
                data={"name": "Finance", "code": "FIN", "is_active": True},
                created_by=hr_user.id,
            )
            db.add_all([hr_membership,applicant_membership,candidate,manager,department])
            db.commit();db.refresh(candidate);db.refresh(manager);db.refresh(department)
            offer=issue_candidate_offer(candidate.id,OfferCreateIn(position="Senior Accountant",
                department="Finance",salary=Decimal("95000.00"),currency="KES",
                employment_type="permanent",valid_until=date.today()+timedelta(days=10),
                reporting_manager_employee_id=manager.id, benefits={"medical":"cover"}),
                hr_membership,hr_user,db)
            assert offer["status"]=="pending_acceptance"
            assert db.query(HROffer).filter_by(candidate_record_id=candidate.id).count()==1
            from app.core.platform_commerce_models import ManagedFile
            contract=ManagedFile(organization_id=org.id,uploaded_by=hr_user.id,name="employment-contract.pdf",
                object_key="organizations/test/hr-contract.pdf",content_type="application/pdf",
                size_bytes=1024,sha256="a"*64,classification="confidential",scan_status="clean",is_folder=False)
            db.add(contract);db.commit();db.refresh(contract)
            attach_offer_contract(offer["id"],OfferContractIn(contract_file_id=contract.id,
                terms_version="employment-v1",terms_text="Employment terms and conditions for this role. "*4),
                hr_membership,hr_user,db)
            accepted=accept_candidate_offer(offer["id"],OfferAcceptanceIn(
                terms_accepted=True,terms_version="employment-v1",
                acceptance_note="I accept the offer terms",
                acceptance_reference="SIGNED-OFFER-REF-001"),applicant_membership,applicant,db)
            assert accepted["status"]=="accepted"
            employee=hire_candidate(candidate.id,HireFromAcceptedOfferIn(
                employee_number="OFFER-EMP-001",first_name="Applicant",last_name="One",
                email="employee@example.test",hire_date=date.today()),hr_membership,hr_user,db)
            assert employee["employment_status"]=="pending_onboarding"
            row=db.query(HREmployee).filter_by(id=employee["employee_id"],organization_id=org.id).one()
            assert row.job_title=="Senior Accountant"
            assert row.department=="Finance"
            assert row.department_record_id==department.id
            assert row.manager_employee_id==manager.id
            assert row.base_salary==Decimal("95000.00")
            assert row.currency=="KES"
            assert row.employment_status=="pending_onboarding"
            assert db.query(HROnboardingTask).filter_by(
                organization_id=org.id,employee_id=row.id,required=True).count()==9
            assert db.query(AuditEvent).filter_by(
                organization_id=org.id,action="hr.candidate.offer_accepted").count()==1
    finally:
        engine.dispose()

def test_offboarding_requires_supported_final_status_and_complete_controls():
    request = OffboardingRequestIn(
        final_status="resigned", final_working_date="2026-11-30",
        reason="Employee submitted a resignation letter",
        assets_to_return=["Laptop", "Access card"],
    )
    assert request.final_status == "resigned"
    assert len(request.assets_to_return) == 2
    with pytest.raises(Exception):
        OffboardingRequestIn(
            final_status="active", final_working_date="2026-11-30",
            reason="Invalid offboarding state",
        )
    with pytest.raises(Exception):
        OffboardingRequestIn(
            final_status="terminated", final_working_date="2026-11-30",
            reason="Duplicate assets", assets_to_return=["Laptop", "Laptop"],
        )
    decision = OffboardingDecisionIn(decision="approved", note="Reviewed by independent HR approver")
    assert decision.decision == "approved"
    completion = OffboardingCompletionIn(
        final_payroll_run_id=12, leave_balance_reviewed=True,
        leave_balance_note="Leave balance checked against approved policy",
        assets_returned=True, asset_return_note="Laptop and access card returned",
        final_documents_reference="private-file:exit-pack-12",
    )
    assert completion.final_payroll_run_id == 12

def test_employee_self_service_resignation_is_limited_to_final_working_date_and_reason():
    request = EmployeeResignationIn(
        final_working_date="2027-01-15",
        reason="I am submitting my formal resignation",
    )
    assert request.final_working_date.isoformat() == "2027-01-15"
    assert len(request.reason) >= 5

@pytest.mark.parametrize("employment_status", ["on_probation", "on_leave"])
def test_employee_self_service_resignation_supports_probation_and_leave_statuses(monkeypatch, employment_status):
    from datetime import datetime, timezone
    from decimal import Decimal
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from fastapi import HTTPException
    import app.api.hr_workforce as workforce
    from app.core.database import Base
    from app.core.hr_payroll_models import HREmployee

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(workforce, "require_permission", lambda *args, **kwargs: None)
    try:
        with Session(engine) as db:
            org = Organization(name="Resignation Tenant", slug=f"resignation-{employment_status}", currency="KES")
            user = User(email=f"employee-{employment_status}@example.test", password_hash="unused")
            db.add_all([org, user])
            db.flush()
            membership = Membership(
                user_id=user.id, organization_id=org.id, role="employee",
                is_active=True, branch_scope="*",
            )
            employee = HREmployee(
                organization_id=org.id, employee_number=f"RES-{employment_status}",
                first_name="Test", last_name="Employee", email=user.email,
                employment_status=employment_status,
                hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
                base_salary=Decimal("50000.00"), created_by=user.id,
            )
            db.add_all([membership, employee])
            db.commit()

            payload = EmployeeResignationIn(
                final_working_date="2026-11-30",
                reason="I am submitting my formal resignation",
            )
            result = workforce.self_service_submit_resignation(payload, membership, user, db)
            assert result["status"] == "pending_approval"
            row = db.query(HRWorkforceRecord).filter_by(
                organization_id=org.id, employee_id=employee.id,
                record_type="offboarding",
            ).one()
            assert row.payload["submitted_by_employee"] is True
            assert row.payload["final_status"] == "resigned"
            assert db.query(AuditEvent).filter_by(
                organization_id=org.id,
                action="hr.employee.resignation_submitted",
            ).count() == 1

            with pytest.raises(HTTPException) as duplicate:
                workforce.self_service_submit_resignation(payload, membership, user, db)
            assert duplicate.value.status_code == 409
    finally:
        engine.dispose()

def test_workforce_records_redact_compensation_for_general_hr_read_roles():
    from types import SimpleNamespace
    from app.api.hr_workforce import _can_view_compensation, _redact_compensation

    source = {
        "department": "Finance",
        "agreed_salary": "125000.00",
        "expected_salary": "130000.00",
        "pension_contribution": "5000.00",
        "benefits": {"medical": "5000.00"},
        "contract": {"start_date": "2026-11-01", "salary_currency": "KES"},
    }
    masked = _redact_compensation(source)
    assert masked["department"] == "Finance"
    assert masked["agreed_salary"] == "[REDACTED]"
    assert masked["expected_salary"] == "[REDACTED]"
    assert masked["pension_contribution"] == "[REDACTED]"
    assert masked["benefits"] == "[REDACTED]"
    assert masked["contract"]["salary_currency"] == "[REDACTED]"
    assert _can_view_compensation(SimpleNamespace(role="branch_admin")) is False
    assert _can_view_compensation(SimpleNamespace(role="manager")) is False
    assert _can_view_compensation(SimpleNamespace(role="hr_manager")) is True

def test_branch_admin_cannot_read_contract_compensation_through_signature_response(monkeypatch):
    from types import SimpleNamespace
    from datetime import datetime, timezone
    from fastapi import HTTPException
    import app.api.hr_workforce as workforce

    monkeypatch.setattr(workforce, "require_hr_write", lambda *args, **kwargs: None)
    membership = SimpleNamespace(role="branch_admin")
    user = SimpleNamespace(id=10)
    payload = workforce.ContractSignatureIn(
        signed_contract_url="https://files.example.test/signed-contract.pdf",
        signed_at=datetime(2026, 11, 19, tzinfo=timezone.utc),
        signed_by="Employee",
    )
    with pytest.raises(HTTPException) as error:
        workforce.record_contract_signature(1, payload, membership, user, object())
    assert error.value.status_code == 403



def test_employee_bank_details_require_separate_bank_and_verified_account_email_preferences(monkeypatch):
    from pydantic import ValidationError
    import app.api.hr_workforce as workforce
    monkeypatch.setattr(workforce.settings, "secret_key", "test-hr-onboarding-secret-key-" + "x" * 40)
    details = EmployeeBankDetailsIn(
        bank_name="Equity Bank", branch_name="Nairobi",
        account_number="0123456789", account_holder_name="Employee Name",
        bank_email="bank-contact@example.test", payslip_email="employee@example.test",
        payslip_email_enabled=True,
    )
    encrypted = _encrypt_hr_onboarding_profile(details.model_dump())
    assert "0123456789" not in encrypted
    assert _decrypt_hr_onboarding_profile(encrypted)["bank_email"] == "bank-contact@example.test"
    assert _decrypt_hr_onboarding_profile(encrypted)["payslip_email"] == "employee@example.test"
    with pytest.raises(ValidationError):
        EmployeeBankDetailsIn(
            bank_name="Equity Bank", branch_name="Nairobi", account_number="1234",
            account_holder_name="Employee Name", bank_email="not-an-email",
            payslip_email="employee@example.test", payslip_email_enabled=True,
        )


def test_hr_onboarding_review_and_readiness_routes_are_registered():
    paths = app.openapi()["paths"]
    expected = {
        "/api/v1/hr/self-service/onboarding/bank-details",
        "/api/v1/hr/employees/onboarding/documents",\n        "/api/v1/hr/employees/{employee_id}/onboarding/bank-details",
        "/api/v1/hr/employees/{employee_id}/onboarding/documents/{document_id}/private-download",
        "/api/v1/hr/employees/{employee_id}/onboarding/documents/{document_id}/review",
        "/api/v1/hr/employees/{employee_id}/onboarding/bank-details/verify",
        "/api/v1/hr/employees/{employee_id}/onboarding/readiness",
    }
    assert expected.issubset(paths)


def test_document_review_requires_a_distinct_reviewer_and_explicit_decision():
    from pydantic import ValidationError
    assert OnboardingDocumentReviewIn(decision="approved", note="Identity evidence matches employee profile").decision == "approved"
    assert BankDetailsVerificationIn(
        decision="verified", evidence_reference="BANK-CALL-REF-001",
        note="Account name and number independently confirmed"
    ).decision == "verified"
    with pytest.raises(ValidationError):
        OnboardingDocumentReviewIn(decision="approved", note="ok")


def test_onboarding_readiness_is_tenant_branch_scoped_and_activation_is_gated():
    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / "app" / "api" / "hr_workforce.py"
    code = source.read_text(encoding="utf-8")
    readiness = code.split('def get_employee_payroll_readiness(', 1)[1]
    assert 'organization_id=membership.organization_id' in readiness
    assert 'branch_scope_ids(membership)' in readiness
    activation = code.split('def activate_employee_after_onboarding(', 1)[1].split('class OffboardingRequestIn', 1)[0]
    assert 'missing_or_unapproved_documents' in activation
    assert 'onboarding_state.get("bank_verification_status") != "verified"' in activation


def test_hr_onboarding_routes_enforce_tenant_branch_and_reviewer_separation():
    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / "app" / "api" / "hr_workforce.py"
    code = source.read_text(encoding="utf-8")
    document_review = code.split("def review_employee_onboarding_document(", 1)[1].split("@router.get(\"/employees/{employee_id}/onboarding/bank-details\")", 1)[0]
    bank_review = code.split("def verify_employee_bank_details(", 1)[1].split("@router.get(\"/employees/{employee_id}/onboarding/readiness\")", 1)[0]
    assert "organization_id=membership.organization_id" in document_review
    assert "can_access_branch(membership, employee.branch_id)" in document_review
    assert "evidence.uploaded_by == user.id" in document_review
    assert "organization_id=membership.organization_id" in bank_review
    assert "can_access_branch(membership, employee.branch_id)" in bank_review
    assert "bank_details_submitted_by" in bank_review
    assert "state.get(\"bank_details_submitted_by\") == user.id" in bank_review


def test_active_employee_bank_preference_updates_use_authenticated_tenant_and_branch_scope():
    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / "app" / "api" / "hr_workforce.py"
    code = source.read_text(encoding="utf-8")
    resolver = code.split("def _self_service_onboarding_employee_for_user(", 1)[1].split("def _onboarding_record_for_employee(", 1)[0]
    get_route = code.split("def get_employee_onboarding_bank_details(", 1)[1].split("@router.put(\"/self-service/onboarding/bank-details\")", 1)[0]
    save_route = code.split("def save_employee_onboarding_bank_details(", 1)[1].split("@router.get(\"/employees/onboarding/documents\")", 1)[0]
    assert '"pending_onboarding", "active", "on_probation", "on_leave"' in resolver
    assert "HREmployee.organization_id == membership.organization_id" in resolver
    assert "branch_scope_ids(membership)" in resolver
    assert "_self_service_onboarding_employee_for_user(db, membership, user)" in get_route
    assert "_self_service_onboarding_employee_for_user(db, membership, user)" in save_route


def test_employee_self_service_onboarding_resolution_isolated_across_two_tenants_and_branches():
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.database import Base
    from app.api.hr_workforce import _self_service_onboarding_employee_for_user

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org_a = Organization(name="Tenant A", slug="tenant-a")
            org_b = Organization(name="Tenant B", slug="tenant-b")
            user = User(email="staff@example.test", password_hash="unused")
            db.add_all([org_a, org_b, user])
            db.flush()
            common = dict(
                first_name="Test", last_name="Staff", email="staff@example.test",
                employment_status="pending_onboarding",
                hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
                base_salary=Decimal("50000.00"), created_by=user.id,
            )
            a_branch_1 = HREmployee(
                organization_id=org_a.id, branch_id="tenant-a-branch-1",
                employee_number="A-001", **common,
            )
            a_branch_2 = HREmployee(
                organization_id=org_a.id, branch_id="tenant-a-branch-2",
                employee_number="A-002", **common,
            )
            b_branch_1 = HREmployee(
                organization_id=org_b.id, branch_id="tenant-b-branch-1",
                employee_number="B-001", **common,
            )
            db.add_all([a_branch_1, a_branch_2, b_branch_1])
            db.commit()

            tenant_a_branch_1 = SimpleNamespace(
                organization_id=org_a.id, branch_scope="tenant-a-branch-1",
                _active_branch_id="tenant-a-branch-1",
            )
            resolved = _self_service_onboarding_employee_for_user(db, tenant_a_branch_1, user)
            assert resolved.id == a_branch_1.id
            assert resolved.organization_id == org_a.id
            assert resolved.branch_id == "tenant-a-branch-1"

            tenant_a_branch_2 = SimpleNamespace(
                organization_id=org_a.id, branch_scope="tenant-a-branch-2",
                _active_branch_id="tenant-a-branch-2",
            )
            resolved_other_branch = _self_service_onboarding_employee_for_user(db, tenant_a_branch_2, user)
            assert resolved_other_branch.id == a_branch_2.id
            assert resolved_other_branch.organization_id == org_a.id

            tenant_b_branch_1 = SimpleNamespace(
                organization_id=org_b.id, branch_scope="tenant-b-branch-1",
                _active_branch_id="tenant-b-branch-1",
            )
            resolved_other_tenant = _self_service_onboarding_employee_for_user(db, tenant_b_branch_1, user)
            assert resolved_other_tenant.id == b_branch_1.id
            assert resolved_other_tenant.organization_id == org_b.id
    finally:
        engine.dispose()


def test_employee_bank_submission_and_independent_hr_verification_end_to_end(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    import app.api.hr_workforce as workforce
    from app.core.database import Base
    from app.core.hr_payroll_models import HREmployee

    monkeypatch.setattr(workforce.settings, "secret_key", "test-hr-onboarding-secret-key-" + "x" * 40)
    monkeypatch.setattr(workforce, "require_permission", lambda *args, **kwargs: None)
    monkeypatch.setattr(workforce, "require_hr_write", lambda *args, **kwargs: None)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org = Organization(name="Bank Verification", slug="bank-verification")
            employee_user = User(email="employee@example.test", password_hash="unused")
            reviewer = User(email="reviewer@example.test", password_hash="unused")
            db.add_all([org, employee_user, reviewer])
            db.flush()
            employee = HREmployee(
                organization_id=org.id, branch_id="branch-a", employee_number="EMP-001",
                first_name="Employee", last_name="One", email=employee_user.email,
                employment_status="pending_onboarding",
                hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
                base_salary=Decimal("50000.00"), created_by=employee_user.id,
            )
            db.add(employee)
            db.flush()
            onboarding = HRWorkforceRecord(
                organization_id=org.id, branch_id="branch-a", employee_id=employee.id,
                record_type="onboarding", title="Employee onboarding", status="in_progress",
                payload={"employee_profile_encrypted": "profile-submitted"},
                created_by=employee_user.id, updated_by=employee_user.id,
            )
            db.add(onboarding)
            db.commit()
            membership = SimpleNamespace(
                organization_id=org.id, branch_scope="branch-a", _active_branch_id="branch-a",
                role="hr_admin",
            )
            payload = EmployeeBankDetailsIn(
                bank_name="Equity Bank", branch_name="Nairobi",
                account_number="0123456789", account_holder_name="Employee One",
                bank_email="bank@example.test", payslip_email=employee_user.email,
                payslip_email_enabled=True,
            )
            saved = workforce.save_employee_onboarding_bank_details(payload, membership, employee_user, db)
            assert saved["status"] == "pending_review"
            db.refresh(onboarding)
            assert "0123456789" not in onboarding.payload["bank_details_encrypted"]

            verification = BankDetailsVerificationIn(
                decision="verified", evidence_reference="BANK-CHECK-REF-001",
                note="Account name and number independently checked",
            )
            result = workforce.verify_employee_bank_details(employee.id, verification, membership, reviewer, db)
            assert result["verification_status"] == "verified"
            db.refresh(onboarding)
            state = onboarding.payload
            assert state["bank_details_submitted_by"] == employee_user.id
            assert state["bank_verification_by"] == reviewer.id
            assert state["bank_verification_status"] == "verified"
            assert workforce._decrypt_hr_onboarding_profile(state["bank_details_encrypted"])["account_number"] == "0123456789"

            from app.core.platform_commerce_models import ManagedFile
            from fastapi import HTTPException
            managed = ManagedFile(
                organization_id=org.id, parent_id=None, uploaded_by=employee_user.id,
                name="national-id.pdf", object_key="organizations/1/hr/national-id.pdf",
                content_type="application/pdf", size_bytes=100, sha256="a" * 64,
                classification="restricted", scan_status="clean", is_folder=False,
            )
            db.add(managed)
            db.flush()
            evidence = HREmployeeOnboardingDocument(
                organization_id=org.id, branch_id="branch-a", employee_id=employee.id,
                file_id=managed.id, document_type="national_id", status="pending_review",
                uploaded_by=employee_user.id,
            )
            db.add(evidence)
            db.commit()
            reviewed = workforce.review_employee_onboarding_document(
                employee.id, evidence.id,
                OnboardingDocumentReviewIn(decision="approved", note="Identity evidence reviewed and matched"),
                membership, reviewer, db,
            )
            assert reviewed["status"] == "approved"
            db.refresh(evidence)
            assert evidence.reviewed_by == reviewer.id

            second_file = ManagedFile(
                organization_id=org.id, parent_id=None, uploaded_by=reviewer.id,
                name="kra-pin.pdf", object_key="organizations/1/hr/kra-pin.pdf",
                content_type="application/pdf", size_bytes=100, sha256="b" * 64,
                classification="restricted", scan_status="clean", is_folder=False,
            )
            db.add(second_file)
            db.flush()
            self_uploaded = HREmployeeOnboardingDocument(
                organization_id=org.id, branch_id="branch-a", employee_id=employee.id,
                file_id=second_file.id, document_type="kra_pin_certificate",
                status="pending_review", uploaded_by=reviewer.id,
            )
            db.add(self_uploaded)
            db.commit()
            with pytest.raises(HTTPException) as self_review:
                workforce.review_employee_onboarding_document(
                    employee.id, self_uploaded.id,
                    OnboardingDocumentReviewIn(decision="approved", note="Cannot self-review"),
                    membership, reviewer, db,
                )
            assert self_review.value.status_code == 409
    finally:
        engine.dispose()
