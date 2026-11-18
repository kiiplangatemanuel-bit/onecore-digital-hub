from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base, get_db
from app.core.models import AuditEvent, Branch, Membership, Organization, Record, User
from app.core.hr_workforce_models import HRWorkforceRecord
from app.core.hr_payroll_models import HREmployee
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.main import app


@pytest.fixture
def recruitment_api(monkeypatch):
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__, Branch.__table__,
        HRWorkforceRecord.__table__, HREmployee.__table__, AuditEvent.__table__, Record.__table__,
    ])
    db = Session(engine)
    hr_admin = User(email="hr-admin@tenant-a.test", full_name="HR Admin", password_hash="x")
    interviewer = User(email="interviewer@tenant-a.test", full_name="Interviewer", password_hash="x")
    general_manager = User(email="manager@tenant-a.test", full_name="General Manager", password_hash="x")
    staff_user = User(email="staff@tenant-a.test", full_name="Staff Member", password_hash="x")
    foreign = User(email="foreign@tenant-b.test", full_name="Foreign", password_hash="x")
    db.add_all([hr_admin, interviewer, general_manager, staff_user, foreign]); db.flush()
    org_a = Organization(name="Tenant A", slug="hr-interview-a", owner_user_id=hr_admin.id)
    org_b = Organization(name="Tenant B", slug="hr-interview-b", owner_user_id=foreign.id)
    db.add_all([org_a, org_b]); db.flush()
    admin_membership = Membership(user_id=hr_admin.id, organization_id=org_a.id, role="hr_admin", branch_scope="*", is_active=True)
    interviewer_membership = Membership(user_id=interviewer.id, organization_id=org_a.id, role="hr_manager", branch_scope="*", is_active=True)
    general_manager_membership = Membership(user_id=general_manager.id, organization_id=org_a.id, role="manager", branch_scope="*", is_active=True)
    staff_membership = Membership(user_id=staff_user.id, organization_id=org_a.id, role="staff", branch_scope="*", is_active=True)
    foreign_membership = Membership(user_id=foreign.id, organization_id=org_b.id, role="hr_manager", branch_scope="*", is_active=True)
    db.add_all([admin_membership, interviewer_membership, general_manager_membership, staff_membership, foreign_membership]); db.flush()
    candidate = HRWorkforceRecord(
        organization_id=org_a.id, record_type="candidate", title="Senior Finance Officer",
        status="shortlisted", payload={"candidate_name": "A. Candidate"},
        employee_visible=False, created_by=hr_admin.id, updated_by=hr_admin.id,
    )
    second_candidate = HRWorkforceRecord(
        organization_id=org_a.id, record_type="candidate", title="Junior Accountant",
        status="applied", payload={"candidate_name": "B. Candidate"},
        employee_visible=False, created_by=hr_admin.id, updated_by=hr_admin.id,
    )
    onboarding = HRWorkforceRecord(
        organization_id=org_a.id, record_type="onboarding", title="A. Candidate onboarding",
        status="in_progress", payload={"checklist": []},
        employee_visible=False, created_by=hr_admin.id, updated_by=hr_admin.id,
    )
    contract = HRWorkforceRecord(
        organization_id=org_a.id, record_type="contract", title="Finance Officer Employment Contract",
        status="pending_signature", payload={"signed_contract_url": ""},
        employee_visible=False, created_by=hr_admin.id, updated_by=hr_admin.id,
    )
    db.add_all([candidate, second_candidate, onboarding, contract]); db.commit()
    db.refresh(candidate); db.refresh(onboarding); db.refresh(contract)
    state = {"user": hr_admin, "membership": admin_membership}

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = lambda: state["user"]
    app.dependency_overrides[active_membership] = lambda: state["membership"]
    client = TestClient(app)
    yield type("RecruitmentApi", (), {
        "client": client, "db": db, "state": state, "org_a": org_a, "org_b": org_b,
        "admin": hr_admin, "interviewer": interviewer, "general_manager": general_manager, "staff_user": staff_user, "foreign": foreign,
        "admin_membership": admin_membership, "interviewer_membership": interviewer_membership,
        "general_manager_membership": general_manager_membership, "staff_membership": staff_membership,
        "foreign_membership": foreign_membership, "candidate": candidate, "onboarding": onboarding, "contract": contract,
    })()
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def test_candidate_interview_schedule_persists_notifies_and_records_outcome(recruitment_api):
    api = recruitment_api
    interviewers = api.client.get("/api/v1/hr/workforce/interviewers")
    assert interviewers.status_code == 200, interviewers.text
    visible_ids = {item["user_id"] for item in interviewers.json()}
    assert api.admin.id in visible_ids
    assert api.interviewer.id in visible_ids
    assert api.general_manager.id not in visible_ids
    assert api.foreign.id not in visible_ids
    response = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews",
        json={
            "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
            "interviewer_user_ids": [api.interviewer.id],
            "interview_type": "technical",
            "meeting_url": "https://meet.example.test/interview/123",
            "notes": "Review accounting controls and reconciliation experience",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "interview"
    interview = body["payload"]["interviews"][0]
    assert interview["status"] == "scheduled"
    assert interview["interviewer_user_ids"] == [api.interviewer.id]
    assert interview["meeting_url"].startswith("https://")
    notice = api.db.query(Record).filter_by(record_type="workflow.notification").one()
    assert notice.data["module_key"] == "hr"
    assert notice.data["recipient_user_ids"] == [api.interviewer.id]
    scheduled_event = api.db.query(AuditEvent).filter_by(
        organization_id=api.org_a.id, action="candidate.interview_scheduled",
    ).one()
    assert scheduled_event.actor_user_id == api.admin.id

    api.state["user"] = api.interviewer
    api.state["membership"] = api.interviewer_membership
    outcome = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews/{interview['id']}/outcome",
        json={"outcome": "failed", "feedback": "Required role-specific competencies were not demonstrated."},
    )
    assert outcome.status_code == 200, outcome.text
    assert outcome.json()["status"] == "rejected"
    assert outcome.json()["payload"]["interviews"][0]["outcome"] == "failed"
    events = api.db.query(AuditEvent).filter_by(
        organization_id=api.org_a.id, action="candidate.interview_outcome_recorded",
    ).all()
    assert len(events) == 1 and events[0].actor_user_id == api.interviewer.id
    notifications = api.db.query(Record).filter_by(record_type="workflow.notification").order_by(Record.id).all()
    assert len(notifications) == 2
    assert notifications[1].data["recipient_user_ids"] == [api.admin.id]
    assert notifications[1].data["notification_type"] == "hr_candidate_interview_outcome"


def test_candidate_interview_rejects_foreign_tenant_interviewer_and_invalid_stage(recruitment_api):
    api = recruitment_api
    url = f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews"
    payload = {
        "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "interviewer_user_ids": [api.foreign.id],
        "interview_type": "panel",
    }
    foreign = api.client.post(url, json=payload)
    assert foreign.status_code == 422
    api.candidate.status = "applied"
    api.db.commit()
    payload["interviewer_user_ids"] = [api.interviewer.id]
    invalid_stage = api.client.post(url, json=payload)
    assert invalid_stage.status_code == 409
    api.db.refresh(api.candidate)
    assert api.candidate.payload.get("interviews", []) == []


def test_recruitment_candidate_list_supports_search_status_pagination_and_branch_validation(recruitment_api):
    api = recruitment_api
    shortlisted = api.client.get("/api/v1/hr/workforce/candidates", params={
        "status": "shortlisted", "search": "Senior", "limit": 1,
    })
    assert shortlisted.status_code == 200, shortlisted.text
    assert len(shortlisted.json()) == 1
    assert shortlisted.json()[0]["title"] == "Senior Finance Officer"

    candidate_name_search = api.client.get("/api/v1/hr/workforce/candidates", params={"search": "A. Candidate"})
    assert candidate_name_search.status_code == 200, candidate_name_search.text
    assert len(candidate_name_search.json()) == 1
    assert candidate_name_search.json()[0]["title"] == "Senior Finance Officer"

    second_page = api.client.get("/api/v1/hr/workforce/candidates", params={
        "search": "Accountant", "offset": 0, "limit": 1,
    })
    assert second_page.status_code == 200, second_page.text
    assert second_page.json()[0]["title"] == "Junior Accountant"

    invalid_status = api.client.get("/api/v1/hr/workforce/candidates", params={"status": "hired-ish"})
    assert invalid_status.status_code == 422
    foreign_branch = api.client.get("/api/v1/hr/workforce/candidates", params={"branch_id": "not-this-tenant"})
    assert foreign_branch.status_code == 404


def test_candidate_interview_outcome_rejects_stale_stage_after_offer(recruitment_api):
    api = recruitment_api
    scheduled = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews",
        json={
            "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "interviewer_user_ids": [api.interviewer.id],
            "interview_type": "panel",
        },
    )
    assert scheduled.status_code == 201, scheduled.text
    interview = scheduled.json()["payload"]["interviews"][0]
    api.candidate.status = "offered"
    api.db.commit()
    api.state["user"] = api.interviewer
    api.state["membership"] = api.interviewer_membership
    response = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews/{interview['id']}/outcome",
        json={"outcome": "passed", "feedback": "Positive interview result."},
    )
    assert response.status_code == 409
    api.db.refresh(api.candidate)
    assert api.candidate.status == "offered"
    assert api.candidate.payload["interviews"][0]["status"] == "scheduled"


def test_candidate_interviewer_directory_is_tenant_scoped_and_uses_user_ids(recruitment_api):
    api = recruitment_api
    response = api.client.get("/api/v1/hr/workforce/interviewers")
    assert response.status_code == 200, response.text
    returned_ids = {row["user_id"] for row in response.json()}
    assert returned_ids == {api.admin.id, api.interviewer.id}
    assert all(row["id"] == row["user_id"] for row in response.json())
    assert api.foreign.id not in returned_ids


def test_candidate_interviewer_directory_respects_branch_scope(recruitment_api):
    api = recruitment_api
    api.admin_membership.branch_scope = "branch-A"
    api.interviewer_membership.branch_scope = "branch-B"
    api.db.commit()
    response = api.client.get("/api/v1/hr/workforce/interviewers")
    assert response.status_code == 200, response.text
    assert {row["user_id"] for row in response.json()} == {api.admin.id}


def test_candidate_interview_rejects_general_manager_without_hr_interviewer_role(recruitment_api):
    api = recruitment_api
    response = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews",
        json={
            "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "interviewer_user_ids": [api.general_manager.id],
            "interview_type": "panel",
        },
    )
    assert response.status_code == 422
    api.db.refresh(api.candidate)
    assert api.candidate.status == "shortlisted"
    assert api.candidate.payload.get("interviews", []) == []


def test_candidate_interview_rejects_inactive_interviewer_account(recruitment_api):
    api = recruitment_api
    api.interviewer.is_active = False
    api.db.commit()
    response = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews",
        json={
            "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "interviewer_user_ids": [api.interviewer.id],
            "interview_type": "panel",
        },
    )
    assert response.status_code == 422
    api.db.refresh(api.candidate)
    assert api.candidate.payload.get("interviews", []) == []


def test_candidate_interview_scheduling_rejects_double_booked_interviewer(recruitment_api):
    api = recruitment_api
    second_candidate = api.db.query(HRWorkforceRecord).filter_by(
        organization_id=api.org_a.id, record_type="candidate", title="Junior Accountant",
    ).one()
    second_candidate.status = "shortlisted"
    api.db.commit()
    scheduled_at = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    first = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews",
        json={"scheduled_at": scheduled_at, "interviewer_user_ids": [api.interviewer.id]},
    )
    assert first.status_code == 201, first.text
    second = api.client.post(
        f"/api/v1/hr/workforce/candidates/{second_candidate.id}/interviews",
        json={"scheduled_at": scheduled_at, "interviewer_user_ids": [api.interviewer.id]},
    )
    assert second.status_code == 409
    api.db.refresh(second_candidate)
    assert second_candidate.payload.get("interviews", []) == []


def test_candidate_is_not_rejected_until_all_panel_interviews_have_outcomes(recruitment_api):
    api = recruitment_api
    url = f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews"
    first = api.client.post(url, json={
        "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "interviewer_user_ids": [api.interviewer.id], "interview_type": "technical",
    })
    assert first.status_code == 201, first.text
    second = api.client.post(url, json={
        "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
        "interviewer_user_ids": [api.admin.id], "interview_type": "panel",
    })
    assert second.status_code == 201, second.text
    interviews = second.json()["payload"]["interviews"]
    first_id, second_id = interviews[0]["id"], interviews[1]["id"]

    api.state["user"] = api.interviewer
    api.state["membership"] = api.interviewer_membership
    failed = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews/{first_id}/outcome",
        json={"outcome": "failed", "feedback": "Technical assessment was unsuccessful."},
    )
    assert failed.status_code == 200, failed.text
    assert failed.json()["status"] == "interview"

    api.state["user"] = api.admin
    api.state["membership"] = api.admin_membership
    passed = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews/{second_id}/outcome",
        json={"outcome": "passed", "feedback": "Panel assessment was successful."},
    )
    assert passed.status_code == 200, passed.text
    assert passed.json()["status"] == "rejected"


def test_candidate_interview_rejects_interviewer_outside_candidate_branch(recruitment_api):
    api = recruitment_api
    api.candidate.branch_id = "branch-A"
    api.interviewer_membership.branch_scope = "branch-B"
    api.db.commit()
    response = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews",
        json={
            "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "interviewer_user_ids": [api.interviewer.id],
            "interview_type": "panel",
        },
    )
    assert response.status_code == 422
    api.db.refresh(api.candidate)
    assert api.candidate.payload.get("interviews", []) == []


def test_hiring_candidate_creates_employee_onboarding_and_draft_contract_atomically(recruitment_api):
    api = recruitment_api
    api.candidate.status = "offered"
    api.db.commit()
    response = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/hire",
        json={
            "employee_number": "EMP-1001", "first_name": "Amina", "last_name": "Candidate",
            "email": "amina.candidate@tenant-a.test", "phone": "+254700000001",
            "department": "Finance", "job_title": "Finance Officer",
            "employment_type": "permanent", "hire_date": "2026-12-01",
            "base_salary": "85000.00", "currency": "KES",
            "recurring_allowances": {"housing": "5000.00"},
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["employment_status"] == "active"
    assert body["contract_status"] == "draft"
    employee = api.db.query(HREmployee).filter_by(
        id=body["employee_id"], organization_id=api.org_a.id,
    ).one()
    assert employee.email == "amina.candidate@tenant-a.test"
    onboarding = api.db.query(HRWorkforceRecord).filter_by(
        id=body["onboarding_id"], organization_id=api.org_a.id,
        record_type="onboarding", employee_id=employee.id,
    ).one()
    contract = api.db.query(HRWorkforceRecord).filter_by(
        id=body["contract_id"], organization_id=api.org_a.id,
        record_type="contract", employee_id=employee.id,
    ).one()
    assert onboarding.status == "not_started" and onboarding.employee_visible is True
    assert contract.status == "draft" and contract.employee_visible is False
    assert contract.payload["agreed_salary"] == "85000.00"
    assert contract.payload["source_candidate_id"] == api.candidate.id
    api.db.refresh(api.candidate)
    assert api.candidate.status == "hired" and api.candidate.employee_id == employee.id


def test_contract_cannot_activate_without_signature_evidence_and_records_signed_reference(recruitment_api):
    api = recruitment_api
    created = api.client.post(
        "/api/v1/hr/workforce/contracts",
        json={
            "branch_id": None, "employee_id": None, "title": "Employment contract — Finance Officer",
            "payload": {"employment_type": "permanent", "agreed_salary": "85000", "currency": "KES"},
            "employee_visible": False,
        },
    )
    assert created.status_code == 201, created.text
    contract_id = created.json()["id"]
    pending = api.client.post(
        f"/api/v1/hr/workforce/contracts/{contract_id}/transition",
        json={"status": "pending_signature", "reason": "Contract reviewed and issued for signature."},
    )
    assert pending.status_code == 200, pending.text

    premature = api.client.post(
        f"/api/v1/hr/workforce/contracts/{contract_id}/transition",
        json={"status": "active", "reason": "Attempt activation before evidence."},
    )
    assert premature.status_code == 409

    signature = api.client.post(
        f"/api/v1/hr/workforce/contracts/{contract_id}/signature",
        json={
            "signed_contract_url": "https://files.example.test/contracts/tenant-a-signed.pdf",
            "signed_at": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
            "signed_by": "Amina Candidate",
        },
    )
    assert signature.status_code == 200, signature.text
    assert signature.json()["payload"]["signed_by"] == "Amina Candidate"
    activated = api.client.post(
        f"/api/v1/hr/workforce/contracts/{contract_id}/transition",
        json={"status": "active", "reason": "Signature evidence checked and approved."},
    )
    assert activated.status_code == 200, activated.text
    assert activated.json()["status"] == "active"
    assert activated.json()["employee_visible"] is True
    event = api.db.query(AuditEvent).filter_by(
        organization_id=api.org_a.id, action="hr.contract.signature_recorded",
    ).one()
    assert event.actor_user_id == api.admin.id


def test_onboarding_checklist_assignment_rejects_unqualified_assignees_and_tracks_completion(recruitment_api):
    api = recruitment_api
    url = f"/api/v1/hr/workforce/onboarding/{api.onboarding.id}/checklist"
    created = api.client.post(url, json={
        "title": "Verify employee identity and right-to-work documents",
        "assigned_user_id": api.interviewer.id,
        "due_date": (datetime.now(timezone.utc) + timedelta(days=3)).date().isoformat(),
    })
    assert created.status_code == 201, created.text
    item = created.json()["payload"]["checklist"][0]
    assert item["assigned_user_id"] == api.interviewer.id
    assert item["completed"] is False

    notification = api.db.query(Record).filter_by(
        record_type="workflow.notification",
    ).one()
    assert notification.data["recipient_user_ids"] == [api.interviewer.id]
    assert notification.data["notification_type"] == "hr_onboarding_checklist_assigned"

    api.state["user"] = api.general_manager
    api.state["membership"] = api.general_manager_membership
    forbidden = api.client.patch(url + f"/{item['id']}", json={
        "completed": True, "notes": "Documents checked",
    })
    assert forbidden.status_code == 403

    api.state["user"] = api.interviewer
    api.state["membership"] = api.interviewer_membership
    completed = api.client.patch(url + f"/{item['id']}", json={
        "completed": True, "notes": "Identity and eligibility documents verified",
    })
    assert completed.status_code == 200, completed.text
    assert completed.json()["payload"]["checklist"][0]["completed"] is True
    assert completed.json()["payload"]["checklist"][0]["updated_by"] == api.interviewer.id

    audit = api.db.query(AuditEvent).filter_by(
        organization_id=api.org_a.id, action="hr.onboarding.checklist_item_updated",
    ).one()
    assert audit.actor_user_id == api.interviewer.id

    api.state["user"] = api.admin
    api.state["membership"] = api.admin_membership
    foreign_assignee = api.client.post(url, json={
        "title": "Foreign tenant task", "assigned_user_id": api.foreign.id,
    })
    assert foreign_assignee.status_code == 422
    unauthorized_assignee = api.client.post(url, json={
        "title": "Staff member cannot update HR checklist", "assigned_user_id": api.staff_user.id,
    })
    assert unauthorized_assignee.status_code == 422


def test_onboarding_checklist_cannot_change_closed_or_foreign_tenant_records(recruitment_api):
    api = recruitment_api
    api.onboarding.status = "completed"
    api.db.commit()
    url = f"/api/v1/hr/workforce/onboarding/{api.onboarding.id}/checklist"
    closed = api.client.post(url, json={"title": "Post-completion task"})
    assert closed.status_code == 409

    foreign_url = "/api/v1/hr/workforce/onboarding/999999/checklist"
    hidden = api.client.post(foreign_url, json={"title": "Cross tenant task"})
    assert hidden.status_code == 404


def test_draft_candidate_can_be_submitted_into_screening_lifecycle(recruitment_api):
    api = recruitment_api
    api.candidate.status = "draft"
    api.db.commit()
    response = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/transition",
        json={"status": "applied", "reason": "Candidate application details have been reviewed."},
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "applied"


def test_contract_signature_evidence_persists_and_unlocks_separate_activation(recruitment_api):
    api = recruitment_api
    contract = HRWorkforceRecord(
        organization_id=api.org_a.id, record_type="contract", title="Employment contract",
        status="pending_signature", payload={"signed_contract_url": ""},
        employee_visible=False, created_by=api.admin.id, updated_by=api.admin.id,
    )
    api.db.add(contract); api.db.commit(); api.db.refresh(contract)
    signed_at = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    response = api.client.post(
        f"/api/v1/hr/workforce/contracts/{contract.id}/signature",
        json={
            "signed_contract_url": "https://files.example.test/signed-contract.pdf",
            "signed_at": signed_at, "signed_by": "A. Candidate",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["payload"]["signed_by"] == "A. Candidate"
    assert response.json()["payload"]["signature_recorded_by"] == api.admin.id
    audit = api.db.query(AuditEvent).filter_by(
        organization_id=api.org_a.id, action="hr.contract.signature_recorded",
    ).one()
    assert audit.actor_user_id == api.admin.id

    duplicate = api.client.post(
        f"/api/v1/hr/workforce/contracts/{contract.id}/signature",
        json={
            "signed_contract_url": "https://files.example.test/replacement.pdf",
            "signed_at": signed_at, "signed_by": "A. Candidate",
        },
    )
    assert duplicate.status_code == 409

    activated = api.client.post(
        f"/api/v1/hr/workforce/contracts/{contract.id}/transition",
        json={"status": "active", "reason": "Signed contract evidence reviewed."},
    )
    assert activated.status_code == 200, activated.text
    assert activated.json()["status"] == "active"


def test_onboarding_checklist_assignment_and_completion_are_tenant_scoped(recruitment_api):
    api = recruitment_api
    from app.api.hr_workforce import _default_onboarding_checklist

    onboarding = HRWorkforceRecord(
        organization_id=api.org_a.id, record_type="onboarding", title="Onboarding A",
        status="in_progress", payload={"checklist": _default_onboarding_checklist(api.admin.id)},
        employee_visible=True, created_by=api.admin.id, updated_by=api.admin.id,
    )
    api.db.add(onboarding); api.db.commit(); api.db.refresh(onboarding)
    created = api.client.post(
        f"/api/v1/hr/workforce/onboarding/{onboarding.id}/checklist",
        json={"title": "Verify identity documents", "assigned_user_id": api.interviewer.id},
    )
    assert created.status_code == 201, created.text
    item = created.json()["payload"]["checklist"][-1]
    assert item["assigned_user_id"] == api.interviewer.id
    assert item["completed"] is False

    api.state["user"] = api.interviewer
    api.state["membership"] = api.interviewer_membership
    updated = api.client.patch(
        f"/api/v1/hr/workforce/onboarding/{onboarding.id}/checklist/{item['id']}",
        json={"completed": True, "notes": "Identity documents verified."},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["payload"]["checklist"][-1]["completed"] is True
    assert updated.json()["payload"]["checklist"][-1]["updated_by"] == api.interviewer.id

    api.state["user"] = api.foreign
    api.state["membership"] = api.foreign_membership
    foreign_update = api.client.patch(
        f"/api/v1/hr/workforce/onboarding/{onboarding.id}/checklist/{item['id']}",
        json={"completed": False, "notes": "Attempt from another tenant."},
    )
    assert foreign_update.status_code == 404


def test_hiring_candidate_creates_employee_structured_onboarding_and_draft_contract(recruitment_api):
    api = recruitment_api
    api.candidate.status = "offered"
    api.db.commit()
    response = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/hire",
        json={
            "employee_number": "EMP-HIRE-001", "first_name": "Amina", "last_name": "Candidate",
            "email": "amina.employee@tenant-a.test", "phone": "+254700000111",
            "department": "Finance", "job_title": "Finance Officer", "employment_type": "permanent",
            "hire_date": "2026-12-01", "base_salary": "85000.00", "currency": "KES",
        },
    )
    assert response.status_code == 201, response.text
    employee_id = response.json()["employee_id"]
    api.db.refresh(api.candidate)
    assert api.candidate.status == "hired"
    assert api.candidate.employee_id == employee_id

    onboarding = api.db.query(HRWorkforceRecord).filter_by(
        organization_id=api.org_a.id, record_type="onboarding", employee_id=employee_id,
    ).one()
    checklist = onboarding.payload["checklist"]
    assert len(checklist) == 6
    assert all(isinstance(item, dict) and item.get("id") and item.get("title") for item in checklist)
    assert all(item["completed"] is False for item in checklist)

    contract = api.db.query(HRWorkforceRecord).filter_by(
        organization_id=api.org_a.id, record_type="contract", employee_id=employee_id,
    ).one()
    assert contract.status == "draft"
    assert contract.employee_visible is False


def test_contract_signature_evidence_is_audited_immutable_and_tenant_scoped(recruitment_api):
    api = recruitment_api
    url = f"/api/v1/hr/workforce/contracts/{api.contract.id}/signature"
    payload = {
        "signed_contract_url": "https://documents.example.test/contracts/signed/contract-1",
        "signed_at": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
        "signed_by": "Employee Name",
    }
    recorded = api.client.post(url, json=payload)
    assert recorded.status_code == 200, recorded.text
    assert recorded.json()["payload"]["signed_by"] == "Employee Name"
    assert recorded.json()["payload"]["signature_recorded_by"] == api.admin.id

    audit = api.db.query(AuditEvent).filter_by(
        organization_id=api.org_a.id, action="hr.contract.signature_recorded",
    ).one()
    assert audit.actor_user_id == api.admin.id

    overwrite = api.client.post(url, json={
        **payload, "signed_contract_url": "https://documents.example.test/contracts/signed/changed",
    })
    assert overwrite.status_code == 409

    api.contract.status = "active"
    api.contract.payload = {"signed_contract_url": ""}
    api.db.commit()
    wrong_stage = api.client.post(url, json=payload)
    assert wrong_stage.status_code == 409

    hidden = api.client.post("/api/v1/hr/workforce/contracts/999999/signature", json=payload)
    assert hidden.status_code == 404


def test_malformed_other_candidate_payload_does_not_crash_interview_calendar(recruitment_api):
    api = recruitment_api
    second_candidate = api.db.query(HRWorkforceRecord).filter_by(
        organization_id=api.org_a.id, record_type="candidate", title="Junior Accountant",
    ).one()
    second_candidate.payload = ["legacy malformed payload"]
    api.db.commit()
    response = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews",
        json={
            "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=4)).isoformat(),
            "interviewer_user_ids": [api.interviewer.id],
            "interview_type": "technical",
        },
    )
    assert response.status_code == 201, response.text


def test_malformed_target_candidate_payload_returns_conflict_not_server_error(recruitment_api):
    api = recruitment_api
    api.candidate.payload = ["legacy malformed payload"]
    api.db.commit()
    response = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/interviews",
        json={
            "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=4)).isoformat(),
            "interviewer_user_ids": [api.interviewer.id],
            "interview_type": "technical",
        },
    )
    assert response.status_code == 409
    assert "Candidate profile data is invalid" in response.text


def test_branch_scoped_hiring_assigns_employee_to_the_only_authorized_branch(recruitment_api):
    api = recruitment_api
    branch = Branch(
        id="branch-a", organization_id=api.org_a.id, code="A", name="Branch A", is_active=True,
    )
    api.db.add(branch)
    api.admin_membership.branch_scope = "branch-a"
    api.candidate.status = "offered"
    api.db.commit()
    response = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/hire",
        json={
            "branch_id": None, "employee_number": "EMP-BRANCH-01",
            "first_name": "Branch", "last_name": "Employee",
            "email": "branch.employee@tenant-a.test", "hire_date": "2026-12-01",
            "base_salary": "50000.00", "currency": "KES",
        },
    )
    assert response.status_code == 201, response.text
    employee = api.db.query(HREmployee).filter_by(id=response.json()["employee_id"]).one()
    assert employee.branch_id == "branch-a"
    contract = api.db.query(HRWorkforceRecord).filter_by(
        id=response.json()["contract_id"], record_type="contract",
    ).one()
    assert contract.branch_id == "branch-a"


def test_hiring_candidate_cannot_move_employee_to_a_different_branch(recruitment_api):
    api = recruitment_api
    api.db.add_all([
        Branch(id="branch-a", organization_id=api.org_a.id, code="A", name="Branch A", is_active=True),
        Branch(id="branch-b", organization_id=api.org_a.id, code="B", name="Branch B", is_active=True),
    ])
    api.admin_membership.branch_scope = "branch-a,branch-b"
    api.candidate.branch_id = "branch-a"
    api.candidate.status = "offered"
    api.db.commit()
    response = api.client.post(
        f"/api/v1/hr/workforce/candidates/{api.candidate.id}/hire",
        json={
            "branch_id": "branch-b", "employee_number": "EMP-WRONG-BRANCH",
            "first_name": "Wrong", "last_name": "Branch",
            "email": "wrong.branch@tenant-a.test", "hire_date": "2026-12-01",
            "base_salary": "50000.00", "currency": "KES",
        },
    )
    assert response.status_code == 422
    assert api.db.query(HREmployee).filter_by(
        organization_id=api.org_a.id, employee_number="EMP-WRONG-BRANCH",
    ).count() == 0
    api.db.refresh(api.candidate)
    assert api.candidate.status == "offered"


def test_onboarding_assignee_directory_includes_active_tenant_members_beyond_interviewers(recruitment_api):
    api = recruitment_api
    response = api.client.get("/api/v1/hr/workforce/assignees")
    assert response.status_code == 200, response.text
    rows = {item["user_id"]: item for item in response.json()}
    assert set(rows) == {api.admin.id, api.interviewer.id, api.general_manager.id}
    assert rows[api.general_manager.id]["role"] == "manager"
    assert api.foreign.id not in rows

    api.admin_membership.branch_scope = "branch-A"
    api.interviewer_membership.branch_scope = "branch-B"
    api.general_manager_membership.branch_scope = "*"
    api.db.commit()
    scoped = api.client.get("/api/v1/hr/workforce/assignees")
    assert scoped.status_code == 200, scoped.text
    assert {item["user_id"] for item in scoped.json()} == {
        api.admin.id, api.general_manager.id,
    }
