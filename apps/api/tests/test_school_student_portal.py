import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.platform_routes import AcceptInvitationIn, accept_invitation
from app.api.routes import school_learners
from app.api.school_advanced import (
    GuardianFeePaymentIn,
    GuardianLinkIn,
    SchoolStudentInvitationIn,
    create_guardian_fee_payment,
    guardian_portal,
    invite_school_student,
    link_guardian,
    school_student_portal,
    _learner,
)
from app.core.authorization import request_module_action, school_student_path_allowed
from app.core.database import Base
from app.core.product_registry import build_client_product_profile_payload, education_submodule_for_request
from app.core.models import (
    AuditEvent,
    Branch,
    EmailVerification,
    Membership,
    Organization,
    OrganizationInvitation,
    Record,
    SchoolAttendance,
    SchoolClass,
    SchoolLearner,
    User,
)


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(
        engine,
        tables=[
            User.__table__,
            Organization.__table__,
            Branch.__table__,
            SchoolClass.__table__,
            SchoolLearner.__table__,
            Membership.__table__,
            OrganizationInvitation.__table__,
            AuditEvent.__table__,
            EmailVerification.__table__,
            Record.__table__,
            SchoolAttendance.__table__,
        ],
    )
    return engine


def test_student_invitation_verifies_email_before_linking_and_portal_is_self_scoped(monkeypatch):
    engine = _db()
    deliveries = []
    monkeypatch.setattr(
        "app.services.identity_email.queue_organization_invitation_email",
        lambda db, **kwargs: deliveries.append(kwargs),
    )
    with Session(engine) as db:
        organization = Organization(name="Example School", slug="example-school", is_active=True)
        admin = User(email="admin@example.com", full_name="School Admin", password_hash="unused")
        db.add_all([organization, admin])
        db.flush()
        school_class = SchoolClass(
            organization_id=organization.id,
            name="Grade 8",
            stream="Blue",
            academic_year=2026,
            created_by=admin.id,
        )
        db.add(school_class)
        db.flush()
        learner = SchoolLearner(
            organization_id=organization.id,
            class_id=school_class.id,
            admission_number="ADM-21",
            first_name="Maya",
            last_name="Njeri",
            status="enrolled",
            created_by=admin.id,
        )
        admin_membership = Membership(
            user_id=admin.id,
            organization_id=organization.id,
            role="school_admin",
            branch_scope="*",
            is_active=True,
        )
        db.add_all([learner, admin_membership])
        db.commit()

        result = invite_school_student(
            learner.id,
            SchoolStudentInvitationIn(email="maya.student@example.com"),
            admin_membership,
            admin,
            db,
        )
        assert result["delivery"] == "queued"
        assert learner.user_id is None
        invitation = db.query(OrganizationInvitation).one()
        assert invitation.role == "school_student"
        assert invitation.learner_id == learner.id
        assert deliveries[0]["email"] == "maya.student@example.com"

        from app.api import auth_workflows
        verifications = []
        monkeypatch.setattr(
            auth_workflows,
            "queue_verification_email",
            lambda db, **kwargs: verifications.append(kwargs),
        )
        registration = auth_workflows.register_invited_user(
            auth_workflows.InvitedRegistrationIn(
                token=deliveries[0]["token"],
                full_name="Maya Njeri",
                password="long-secure-student-password",
            ),
            db,
        )
        student = db.query(User).filter_by(email="maya.student@example.com").one()
        assert registration["status"] == "verification_required"
        assert student.is_active is False
        assert learner.user_id is None
        assert verifications[0]["email"] == "maya.student@example.com"

        student.is_active = True
        db.commit()
        accepted = accept_invitation(
            AcceptInvitationIn(token=deliveries[0]["token"]),
            student,
            db,
        )
        db.refresh(learner)
        assert accepted["role"] == "school_student"
        assert learner.user_id == student.id

        student_membership = db.query(Membership).filter_by(
            organization_id=organization.id,
            user_id=student.id,
        ).one()
        portal = school_student_portal(student_membership, student, db)
        assert portal["learner"]["admission_number"] == "ADM-21"
        assert portal["learner"]["class_name"] == "Grade 8"

        other_learner = SchoolLearner(
            organization_id=organization.id,
            admission_number="ADM-22",
            first_name="Other",
            last_name="Learner",
            status="enrolled",
            created_by=admin.id,
        )
        db.add(other_learner)
        db.commit()
        with pytest.raises(HTTPException) as denied:
            _learner(db, student_membership, other_learner.id)
        assert denied.value.status_code == 404
    engine.dispose()


def test_school_student_requests_are_limited_to_portal_and_published_report_downloads():
    assert school_student_path_allowed("/api/v1/school/student/portal", "GET")
    assert school_student_path_allowed("/api/v1/school/report-cards/12/pdf", "GET")
    assert school_student_path_allowed("/api/v1/workspace/access", "GET")
    assert not school_student_path_allowed("/api/v1/school/learners", "GET")
    assert not school_student_path_allowed("/api/v1/school/learners/12", "PATCH")
    assert not school_student_path_allowed("/api/v1/education/students", "GET")
    assert education_submodule_for_request("/api/v1/school/student/portal") == "edu.student_portal"
    assert education_submodule_for_request("/api/v1/school/report-cards/12/pdf") == "edu.student_portal"


def test_school_student_workspace_navigation_only_exposes_self_service():
    profile = build_client_product_profile_payload(
        product_key="onecore-education",
        institution_type="school",
        custom_institution_type_name="",
        enabled_edu_modules=["edu.student_portal", "edu.parent_portal", "edu.student_records"],
        user_role="school_student",
        effective_runtime_modules={"school"},
    )
    assert [module["key"] for module in profile["visible_modules"]] == ["edu.student_portal"]


def test_guardian_portal_exposes_only_published_results_and_fee_balance():
    engine = _db()
    with Session(engine) as db:
        organization = Organization(name="Guardian School", slug="guardian-school")
        guardian = User(email="guardian@example.com", full_name="Guardian", password_hash="unused")
        staff = User(email="staff@example.com", full_name="Staff", password_hash="unused")
        db.add_all([organization, guardian, staff])
        db.flush()
        learner = SchoolLearner(
            organization_id=organization.id,
            admission_number="ADM-101",
            first_name="Ari",
            last_name="Student",
            status="active",
            created_by=staff.id,
        )
        membership = Membership(
            user_id=guardian.id, organization_id=organization.id, role="guardian",
            branch_scope="*", is_active=True,
        )
        db.add_all([learner, membership])
        db.flush()
        db.add_all([
            Record(
                organization_id=organization.id, module_key="school_advanced",
                record_type="guardian_link",
                data={"guardian_user_id": guardian.id, "learner_id": learner.id,
                      "active": True, "permissions": ["academic", "fees", "attendance", "communications"]},
                created_by=staff.id,
            ),
            Record(
                organization_id=organization.id, module_key="school_advanced",
                record_type="fee_charge",
                data={"learner_id": learner.id, "balance": "1200.00"},
                created_by=staff.id,
            ),
            Record(
                organization_id=organization.id, module_key="school_advanced",
                record_type="fee_payment",
                data={"learner_id": learner.id, "amount": "200.00",
                      "status": "pending_verification"},
                created_by=staff.id,
            ),
            Record(
                organization_id=organization.id, module_key="school_advanced",
                record_type="report_card",
                data={"learner_id": learner.id, "status": "published", "term": "Term 1"},
                created_by=staff.id,
            ),
            Record(
                organization_id=organization.id, module_key="school_advanced",
                record_type="report_card",
                data={"learner_id": learner.id, "status": "draft", "term": "Term 2"},
                created_by=staff.id,
            ),
            Record(
                organization_id=organization.id, module_key="school_advanced",
                record_type="guardian_notification",
                data={"learner_id": learner.id, "guardian_user_ids": [guardian.id],
                      "category": "attendance", "message": "Present"},
                created_by=staff.id,
            ),
        ])
        db.commit()

        payload = guardian_portal(membership, guardian, db)
        learner_payload = payload["learners"][0]
        assert learner_payload["fee_balance"] == "1000.00"
        assert [card["term"] for card in learner_payload["report_cards"]] == ["Term 1"]
        assert set(learner_payload) == {"learner", "fee_balance", "report_cards"}
        with pytest.raises(HTTPException) as denied:
            _learner(db, membership, learner.id)
        assert denied.value.status_code == 404
        admin_membership = Membership(
            user_id=staff.id, organization_id=organization.id, role="school_admin",
            branch_scope="*", is_active=True,
        )
        db.add(admin_membership)
        db.commit()
        with pytest.raises(HTTPException) as invalid_permissions:
            link_guardian(
                GuardianLinkIn(
                    guardian_user_id=guardian.id, learner_id=learner.id,
                    relationship="parent", permissions=["attendance"],
                ),
                admin_membership,
                staff,
                db,
            )
        assert invalid_permissions.value.status_code == 422
    engine.dispose()


def test_guardian_m_pesa_payments_are_limited_to_linked_learner_balance(monkeypatch):
    engine = _db()
    monkeypatch.setattr("app.api.mpesa._enabled", lambda *args: object())
    monkeypatch.setattr(
        "app.api.mpesa.initiate_school_fee_stk_push",
        lambda payment_id, payload, membership, user, db: {
            "intent_id": payment_id, "status": "pending",
        },
    )
    with Session(engine) as db:
        organization = Organization(name="Guardian School", slug="guardian-school")
        guardian = User(email="guardian@example.com", full_name="Guardian", password_hash="unused")
        staff = User(email="staff@example.com", full_name="Staff", password_hash="unused")
        db.add_all([organization, guardian, staff])
        db.flush()
        branch = Branch(
            id="guardian-school-branch", organization_id=organization.id,
            code="MAIN", name="Main Campus",
        )
        learner = SchoolLearner(
            organization_id=organization.id,
            branch_id=branch.id,
            admission_number="ADM-102",
            first_name="Ari",
            last_name="Student",
            status="active",
            created_by=staff.id,
        )
        db.add(branch)
        membership = Membership(
            user_id=guardian.id, organization_id=organization.id, role="guardian",
            branch_scope="*", is_active=True,
        )
        db.add_all([learner, membership])
        db.flush()
        db.add_all([
            Record(
                organization_id=organization.id, module_key="school_advanced",
                record_type="guardian_link",
                data={"guardian_user_id": guardian.id, "learner_id": learner.id,
                      "active": True, "permissions": ["fees"]},
                created_by=staff.id,
            ),
            Record(
                organization_id=organization.id, module_key="school_advanced",
                record_type="fee_charge",
                data={"learner_id": learner.id, "balance": "1000.00"},
                created_by=staff.id,
            ),
        ])
        db.commit()

        response = create_guardian_fee_payment(
            learner.id,
            GuardianFeePaymentIn(
                amount="100.00", phone_number="0712345678",
                idempotency_key="guardian-payment-001",
            ),
            membership,
            guardian,
            db,
        )
        assert response["payment_id"] > 0
        assert response["status"] == "pending"
        retry = create_guardian_fee_payment(
            learner.id,
            GuardianFeePaymentIn(
                amount="100.00", phone_number="0712345678",
                idempotency_key="guardian-payment-001",
            ),
            membership,
            guardian,
            db,
        )
        assert retry["payment_id"] == response["payment_id"]
        with pytest.raises(HTTPException) as over_balance:
            create_guardian_fee_payment(
                learner.id,
                GuardianFeePaymentIn(
                    amount="950.00", phone_number="0712345678",
                    idempotency_key="guardian-payment-002",
                ),
                membership,
                guardian,
                db,
            )
        assert over_balance.value.status_code == 422
        assert request_module_action(
            f"/api/v1/school/guardian/learners/{learner.id}/payments", "POST"
        ) == ("school", "read")
        assert request_module_action("/api/v1/school/fees/charges", "POST") == ("school", "create")
    engine.dispose()


def test_learner_registry_denies_guardians_and_reports_invitation_state():
    engine = _db()
    with Session(engine) as db:
        organization = Organization(name="Registry School", slug="registry-school")
        admin = User(email="admin@example.com", full_name="Admin", password_hash="unused")
        guardian = User(email="guardian@example.com", full_name="Guardian", password_hash="unused")
        db.add_all([organization, admin, guardian])
        db.flush()
        learner = SchoolLearner(
            organization_id=organization.id,
            admission_number="ADM-31",
            first_name="Ari",
            last_name="Student",
            status="active",
            created_by=admin.id,
        )
        admin_membership = Membership(
            user_id=admin.id,
            organization_id=organization.id,
            role="school_admin",
            branch_scope="*",
            is_active=True,
        )
        guardian_membership = Membership(
            user_id=guardian.id,
            organization_id=organization.id,
            role="guardian",
            branch_scope="*",
            is_active=True,
        )
        db.add_all([learner, admin_membership, guardian_membership])
        db.flush()
        db.add(
            OrganizationInvitation(
                organization_id=organization.id,
                learner_id=learner.id,
                email="ari.student@example.com",
                role="school_student",
                branch_scope="*",
                token_hash=hashlib.sha256(b"pending-token").hexdigest(),
                expires_at=datetime.now(timezone.utc) + timedelta(days=7),
                created_by=admin.id,
            )
        )
        db.commit()

        rows = school_learners(admin_membership, admin, db)
        assert rows[0]["student_invitation_pending"] is True
        assert rows[0]["has_student_account"] is False
        with pytest.raises(HTTPException) as denied:
            school_learners(guardian_membership, guardian, db)
        assert denied.value.status_code == 403
    engine.dispose()
