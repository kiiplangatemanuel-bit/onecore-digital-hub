"""Comprehensive tests for OneCore Product Registry, Dependency Engine, Superadmin Provisioning & Client Isolation."""
from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.config import settings
from app.core.education_academic_models import EducationAcademicYear, EducationSemester
from app.core.education_models import EducationDepartment, EducationProgramme
from app.core.models import (
    AuditEvent,
    Branch,
    CustomDomain,
    HealthcareRoleAssignment,
    Membership,
    Organization,
    OrganizationInvitation,
    Record,
    SchoolClass,
    SchoolLearner,
    User,
)
from app.core.platform_catalog_models import PlatformModule, PlatformProduct, TenantEntitlement
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.platform_product_models import (
    ServicePackage,
    TenantProductProfile,
    TenantProvisioningJob,
)
from app.core.product_registry import (
    EDUCATION_MODULES,
    EDUCATION_MODULE_BY_KEY,
    MANDATORY_EDUCATION_MODULES,
    PRODUCT_CATALOG,
    validate_education_module_selection,
    validate_module_deactivation,
)
from app.core.security import create_access_token, hash_password
from app.main import app


def _make_test_env():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(engine)

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return engine, TestingSession, TestClient(app, base_url="http://localhost:8000")


def _seed_superadmin_and_customer(db: Session) -> tuple[User, User]:
    superadmin = User(
        email="root@onecore.co.ke",
        full_name="OneCore Superadmin",
        password_hash=hash_password("SuperSecurePass#2026"),
        platform_role="platform_admin",
        is_active=True,
    )
    customer = User(
        email="regular.user@example.org",
        full_name="Regular Customer",
        password_hash=hash_password("CustomerPass#2026"),
        platform_role="customer",
        is_active=True,
    )
    db.add_all([superadmin, customer])
    db.commit()
    db.refresh(superadmin)
    db.refresh(customer)
    return superadmin, customer


def _auth_headers(user: User, org_id: int | None = None, *, mfa_verified: bool = False) -> dict[str, str]:
    token = create_access_token(user.id, user.auth_version, mfa_verified=mfa_verified)
    headers = {"Authorization": f"Bearer {token}"}
    if org_id is not None:
        headers["X-Organization-ID"] = str(org_id)
    return headers


def test_product_catalog_priority_and_honest_module_statuses():
    assert PRODUCT_CATALOG[0]["product_key"] == "onecore-education"
    assert PRODUCT_CATALOG[0]["development_priority"] == 1
    assert PRODUCT_CATALOG[0]["available_for_provisioning"] is True

    healthcare = PRODUCT_CATALOG[1]
    assert healthcare["product_key"] == "onecore-healthcare"
    assert healthcare["development_priority"] == 2
    assert healthcare["available_for_provisioning"] is True

    planned = {p["product_key"]: p for p in PRODUCT_CATALOG[2:]}
    assert set(planned) == {"onecore-sacco", "onecore-industry-suite"}
    for key, prod in planned.items():
        assert prod["available_for_provisioning"] is False, f"{key} must stay unavailable"
        assert prod["development_status"] == "planned"
        assert prod["release_status"] == "unavailable"

    # Unimplemented / partial modules must honestly report unavailable
    for unimpl in (
        "edu.academic_timetabling",
        "edu.learning_materials",
        "edu.assignments",
        "edu.industrial_attachment",
        "edu.research_supervision",
        "edu.library_management",
        "edu.hostel_transport",
        "edu.student_transfers",
    ):
        mod = EDUCATION_MODULE_BY_KEY[unimpl]
        assert mod["availability_status"] == "unavailable"
        assert mod["selectable"] is False

    # Mandatory modules check
    assert {
        "edu.institution_profile",
        "edu.academic_structure",
        "edu.roles_permissions",
        "edu.system_audit",
    }.issubset(MANDATORY_EDUCATION_MODULES)


def test_dependency_engine_blocks_missing_dependencies_and_mandatory_removal():
    bad = validate_education_module_selection(["edu.examinations"])
    assert bad.valid is False
    assert bad.missing_mandatory_modules
    assert any(err["module"] == "edu.examinations" for err in bad.dependency_errors)

    unavailable_req = validate_education_module_selection(
        list(MANDATORY_EDUCATION_MODULES) + ["edu.student_records", "edu.library_management"]
    )
    assert unavailable_req.valid is False
    assert unavailable_req.unavailable_modules[0]["module"] == "edu.library_management"

    deact = validate_module_deactivation(
        list(MANDATORY_EDUCATION_MODULES) + ["edu.student_records", "edu.admissions"],
        "edu.student_records",
    )
    assert deact["can_deactivate"] is False
    assert "Admissions" in deact["reason"]


def test_end_to_end_provisioning_isolation_deactivation_and_security(monkeypatch):
    from app.api import product_centre
    delivered_emails = []
    monkeypatch.setattr(product_centre, "queue_organization_invitation_email", lambda db, **data: delivered_emails.append(data["email"]))
    engine, TestingSession, client = _make_test_env()
    try:
        with TestingSession() as db:
            superadmin, customer = _seed_superadmin_and_customer(db)

        sa_headers = _auth_headers(superadmin, mfa_verified=True)
        sa_unverified_headers = _auth_headers(superadmin, mfa_verified=False)
        cust_headers = _auth_headers(customer)

        # Platform admin without verified MFA is denied (403)
        assert client.get("/api/v1/admin/platform/product-centre/catalog", headers=sa_unverified_headers).status_code == 403

        # Test 8: Unauthorized non-Superadmin access denied with 403 & audit log recorded
        denied_resp = client.get("/api/v1/admin/platform/product-centre/catalog", headers=cust_headers)
        assert denied_resp.status_code == 403
        with TestingSession() as db:
            attempt = (
                db.query(AuditEvent)
                .filter_by(actor_user_id=customer.id, action="platform.product_centre.unauthorized_attempt")
                .first()
            )
            assert attempt is not None

        # Future product provisioning rejected cleanly (422)
        for blocked_product in ("onecore-sacco",):
            res = client.post(
                "/api/v1/admin/platform/product-centre/clients/provision",
                headers=sa_headers,
                json={
                    "product_key": blocked_product,
                    "institution_type": "junior_school",
                    "name": "Future Test",
                    "slug": f"future-{blocked_product}",
                    "admin_full_name": "Future Admin",
                    "admin_email": "future@example.org",
                },
            )
            assert res.status_code == 422

        # Test 1: Provision Junior School
        junior_admin_user_email = "principal.greenfield@example.org"
        with TestingSession() as db:
            junior_user = User(
                email=junior_admin_user_email,
                full_name="Principal Greenfield",
                password_hash=hash_password("Greenfield#2026"),
                platform_role="customer",
                is_active=True,
            )
            db.add(junior_user)
            db.commit()
            db.refresh(junior_user)

        junior_payload = {
            "idempotency_key": "prov-junior-001",
            "product_key": "onecore-education",
            "institution_type": "junior_school",
            "selected_modules": [
                "edu.institution_profile",
                "edu.academic_structure",
                "edu.roles_permissions",
                "edu.system_audit",
                "edu.student_records",
                "edu.classes_streams_subjects",
                "edu.attendance",
                "edu.guardian_records",
                "edu.parent_portal",
            ],
            "auto_resolve_dependencies": False,
            "package_code": "standard",
            "name": "Greenfield Junior School",
            "slug": "greenfield-junior",
            "custom_domain": "portal.greenfield.school.test",
            "country": "KE",
            "currency": "KES",
            "timezone": "Africa/Nairobi",
            "academic_year_label": "2026",
            "calendar_cycle_type": "terms",
            "period_names": ["Term 1", "Term 2", "Term 3"],
            "grading_system": "cbc",
            "academic_structure_config": {"grades": ["Grade 7", "Grade 8"], "streams": ["East", "West"]},
            "admin_full_name": "Principal Greenfield",
            "admin_email": junior_admin_user_email,
        }
        junior_resp = client.post(
            "/api/v1/admin/platform/product-centre/clients/provision",
            headers=sa_headers,
            json=junior_payload,
        )
        assert junior_resp.status_code == 201, junior_resp.text
        junior_data = junior_resp.json()
        junior_org_id = junior_data["organization_id"]
        assert junior_data["seeded_structure"]["classes_created"] == 4
        assert junior_data["seeded_structure"]["periods_created"] == 3
        assert junior_data["domain"]["hostname"] == "portal.greenfield.school.test"
        assert junior_data["domain"]["status"] == "pending_verification"
        assert junior_data["domain"]["dns_record"]["type"] == "TXT"
        with TestingSession() as db:
            domain = db.query(CustomDomain).filter_by(hostname="portal.greenfield.school.test").one()
            assert domain.organization_id == junior_org_id
            assert domain.status == "pending_verification"
            # Managed provisioning must unlock organisation branding and the
            # requested custom domain so the tenant admin can complete DNS verification.
            assert db.query(TenantEntitlement).filter_by(
                organization_id=junior_org_id,
                entitlement_key="white-label-branding",
                enabled=True,
            ).one()
            assert db.query(TenantEntitlement).filter_by(
                organization_id=junior_org_id,
                entitlement_key="custom-domain",
                enabled=True,
            ).one()

        # Idempotent retry does not create duplicate client
        retry_resp = client.post(
            "/api/v1/admin/platform/product-centre/clients/provision",
            headers=sa_headers,
            json=junior_payload,
        )
        assert retry_resp.status_code == 201
        assert retry_resp.json()["organization_id"] == junior_org_id

        # Test 2: Provision College
        college_resp = client.post(
            "/api/v1/admin/platform/product-centre/clients/provision",
            headers=sa_headers,
            json={
                "idempotency_key": "prov-college-001",
                "product_key": "onecore-education",
                "institution_type": "college",
                "selected_modules": [
                    "edu.institution_profile",
                    "edu.academic_structure",
                    "edu.roles_permissions",
                    "edu.system_audit",
                    "edu.student_records",
                    "edu.faculties_departments_programmes",
                    "edu.units_prerequisites_lecturers",
                    "edu.examinations",
                ],
                "package_code": "professional",
                "name": "Rift Valley Technical College",
                "slug": "rift-valley-college",
                "academic_year_label": "2026",
                "calendar_cycle_type": "intakes",
                "period_names": ["Jan Intake", "May Intake", "Sep Intake"],
                "grading_system": "percentage",
                "academic_structure_config": {
                    "departments": ["Computing", "Business"],
                    "programmes": ["Diploma in Software Engineering"],
                },
                "admin_full_name": "Dean Rift",
                "admin_email": "dean.rift@example.org",
            },
        )
        assert college_resp.status_code == 201, college_resp.text
        college_data = college_resp.json()
        assert college_data["seeded_structure"]["departments_created"] == 2
        assert college_data["seeded_structure"]["programmes_created"] == 1
        assert "invitation_token" not in college_data
        assert college_data["administrator"]["status"] == "invitation_email_queued"
        assert "dean.rift@example.org" in delivered_emails

        # Test 3: Provision University
        uni_resp = client.post(
            "/api/v1/admin/platform/product-centre/clients/provision",
            headers=sa_headers,
            json={
                "idempotency_key": "prov-uni-001",
                "product_key": "onecore-education",
                "institution_type": "university",
                "selected_modules": [
                    "edu.institution_profile",
                    "edu.academic_structure",
                    "edu.roles_permissions",
                    "edu.system_audit",
                    "edu.student_records",
                    "edu.faculties_departments_programmes",
                    "edu.units_prerequisites_lecturers",
                    "edu.course_registration",
                    "edu.examinations",
                    "edu.marks_moderation",
                    "edu.results_publishing",
                    "edu.gpa_credit_engine",
                    "edu.transcripts",
                    "edu.student_promotions",
                    "edu.student_clearance",
                    "edu.graduation_management",
                ],
                "package_code": "enterprise",
                "name": "Nairobi Premier University",
                "slug": "nairobi-premier-uni",
                "academic_year_label": "2026/2027",
                "calendar_cycle_type": "semesters",
                "period_names": ["Semester 1", "Semester 2"],
                "grading_system": "gpa_4",
                "academic_structure_config": {
                    "faculties": ["Science & Technology"],
                    "departments": ["Computer Science"],
                    "programmes": ["BSc Computer Science"],
                },
                "admin_full_name": "Vice Chancellor",
                "admin_email": customer.email,
            },
        )
        assert uni_resp.status_code == 201, uni_resp.text
        uni_org_id = uni_resp.json()["organization_id"]

        # Test 4 & Test 5: Multi-Tenant Module Isolation + Direct API Denial (403)
        junior_access = client.get(
            "/api/v1/workspace/access",
            headers=_auth_headers(junior_user, junior_org_id),
        )
        assert junior_access.status_code == 200, junior_access.text
        j_profile = junior_access.json()["product_profile"]
        assert j_profile["institution_type"] == "junior_school"
        assert j_profile["terminology"]["cohort"] == "Grade / Class"
        assert "edu.classes_streams_subjects" in j_profile["enabled_education_modules"]
        assert "edu.course_registration" not in j_profile["enabled_education_modules"]

        uni_access = client.get(
            "/api/v1/workspace/access",
            headers=_auth_headers(customer, uni_org_id),
        )
        assert uni_access.status_code == 200
        u_profile = uni_access.json()["product_profile"]
        assert u_profile["institution_type"] == "university"
        assert u_profile["terminology"]["period"] == "Semester"
        assert "edu.course_registration" in u_profile["enabled_education_modules"]

        # Junior school admin calling disabled Fee Structures endpoint directly -> 403
        blocked_fee = client.get(
            "/api/v1/education/finance/fee-structures",
            headers=_auth_headers(junior_user, junior_org_id),
        )
        assert blocked_fee.status_code == 403
        # Junior school admin calling non-education Healthcare & SACCO endpoints -> 403
        blocked_health = client.get(
            "/api/v1/healthcare/wards",
            headers=_auth_headers(junior_user, junior_org_id),
        )
        assert blocked_health.status_code == 403
        blocked_sacco = client.get(
            "/api/v1/sacco/members",
            headers=_auth_headers(junior_user, junior_org_id),
        )
        assert blocked_sacco.status_code == 403

        # Test 6: Adding module post-provisioning enforces dependency first, then succeeds cleanly
        dep_fail = client.put(
            f"/api/v1/admin/platform/product-centre/clients/{junior_org_id}/modules",
            headers=sa_headers,
            json={
                "enabled_modules": j_profile["enabled_education_modules"] + ["edu.student_billing"],
                "auto_resolve_dependencies": False,
                "reason": "Testing dependency enforcement",
            },
        )
        assert dep_fail.status_code == 422

        dep_ok = client.put(
            f"/api/v1/admin/platform/product-centre/clients/{junior_org_id}/modules",
            headers=sa_headers,
            json={
                "enabled_modules": j_profile["enabled_education_modules"] + ["edu.fee_structures", "edu.student_billing"],
                "auto_resolve_dependencies": False,
                "reason": "Activating fee structures and billing",
            },
        )
        assert dep_ok.status_code == 200, dep_ok.text
        assert "edu.student_billing" in dep_ok.json()["enabled_education_modules"]

        # Test 7: Deactivating optional module hides UI nav & preserves historical DB records
        with TestingSession() as db:
            db.add(
                SchoolLearner(
                    organization_id=junior_org_id,
                    admission_number="GF-001",
                    first_name="Amani",
                    last_name="Kiprop",
                    status="active",
                    created_by=junior_user.id,
                )
            )
            db.commit()

        # Cannot deactivate parent module while dependent (edu.parent_portal depends on edu.guardian_records) is active
        dep_block = client.put(
            f"/api/v1/admin/platform/product-centre/clients/{junior_org_id}/modules",
            headers=sa_headers,
            json={
                "enabled_modules": [
                    m for m in dep_ok.json()["enabled_education_modules"] if m != "edu.guardian_records"
                ],
                "auto_resolve_dependencies": False,
                "reason": "Attempt disabling dependency while dependent active",
            },
        )
        assert dep_block.status_code == 422

        # Deactivating leaf module (edu.attendance) succeeds and preserves learner & class records
        deact_ok = client.put(
            f"/api/v1/admin/platform/product-centre/clients/{junior_org_id}/modules",
            headers=sa_headers,
            json={
                "enabled_modules": [
                    m for m in dep_ok.json()["enabled_education_modules"] if m != "edu.attendance"
                ],
                "auto_resolve_dependencies": False,
                "reason": "Temporary attendance deactivation",
            },
        )
        assert deact_ok.status_code == 200
        assert deact_ok.json()["historical_data_preserved"] is True

        refreshed_access = client.get(
            "/api/v1/workspace/access",
            headers=_auth_headers(junior_user, junior_org_id),
        )
        assert "edu.attendance" not in refreshed_access.json()["product_profile"]["enabled_education_modules"]
        with TestingSession() as db:
            assert db.query(SchoolLearner).filter_by(organization_id=junior_org_id).count() == 1
            assert db.query(SchoolClass).filter_by(organization_id=junior_org_id).count() == 4
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_healthcare_provisioning_is_product_scoped_and_requires_phi_key(monkeypatch):
    engine, TestingSession, client = _make_test_env()
    try:
        with TestingSession() as db:
            superadmin, customer = _seed_superadmin_and_customer(db)
        sa_headers = _auth_headers(superadmin, mfa_verified=True)
        monkeypatch.setattr(settings, "healthcare_phi_encryption_key", "")

        payload = {
            "idempotency_key": "prov-healthcare-001",
            "product_key": "onecore-healthcare",
            "institution_type": "hospital",
            "selected_modules": ["hospital"],
            "auto_resolve_dependencies": True,
            "package_code": "healthcare-standard",
            "name": "Central Medical Centre",
            "slug": "central-medical-centre",
            "country": "KE",
            "currency": "KES",
            "timezone": "Africa/Nairobi",
            "academic_structure_config": {},
            "admin_full_name": customer.full_name,
            "admin_email": customer.email,
        }

        catalog = client.get(
            "/api/v1/admin/platform/product-centre/catalog",
            headers=sa_headers,
        )
        assert catalog.status_code == 200
        healthcare_product = next(
            item for item in catalog.json()["products"]
            if item["product_key"] == "onecore-healthcare"
        )
        assert healthcare_product["available_for_provisioning"] is True
        assert healthcare_product["configuration_ready"] is False

        blocked = client.post(
            "/api/v1/admin/platform/product-centre/clients/provision",
            headers=sa_headers,
            json=payload,
        )
        assert blocked.status_code == 503

        monkeypatch.setattr(
            settings,
            "healthcare_phi_encryption_key",
            Fernet.generate_key().decode("ascii"),
        )
        validation = client.post(
            "/api/v1/admin/platform/product-centre/validate-modules",
            headers=sa_headers,
            json={
                "product_key": "onecore-healthcare",
                "institution_type": "pharmacy",
                "package_code": "healthcare-standard",
                "selected_modules": ["pharmacy"],
                "auto_resolve_dependencies": True,
            },
        )
        assert validation.status_code == 200, validation.text
        assert validation.json()["valid"] is True
        assert {"pharmacy", "billing", "inventory"}.issubset(
            set(validation.json()["resolved_modules"])
        )

        provisioned = client.post(
            "/api/v1/admin/platform/product-centre/clients/provision",
            headers=sa_headers,
            json=payload,
        )
        assert provisioned.status_code == 201, provisioned.text
        result = provisioned.json()
        organization_id = result["organization_id"]
        assert result["product_key"] == "onecore-healthcare"
        assert result["seeded_structure"] == {
            "academic_year_id": None,
            "periods_created": 0,
            "classes_created": 0,
            "departments_created": 0,
            "programmes_created": 0,
        }
        assert {"hospital", "billing", "inventory"}.issubset(
            set(result["enabled_education_modules"])
        )
        assert not any(module.startswith("edu.") for module in result["enabled_education_modules"])

        with TestingSession() as db:
            organization = db.query(Organization).filter_by(id=organization_id).one()
            profile = db.query(TenantProductProfile).filter_by(
                organization_id=organization_id
            ).one()
            assert organization.industry == "healthcare"
            assert profile.institution_type == "hospital"
            assert db.query(EducationAcademicYear).filter_by(
                organization_id=organization_id
            ).count() == 0
            assert db.query(SchoolClass).filter_by(organization_id=organization_id).count() == 0
            assignment = db.query(HealthcareRoleAssignment).filter_by(
                organization_id=organization_id,
                user_id=customer.id,
                role="healthcare_admin",
                is_active=True,
            ).one()
            assert assignment.scope_key == "*"
            entitlements = {
                row.entitlement_key: row.enabled
                for row in db.query(TenantEntitlement).filter_by(
                    organization_id=organization_id
                ).all()
            }
            assert entitlements["onecore-healthcare"] is True
            assert entitlements["hospital"] is True
            assert entitlements.get("onecore-education", False) is False

        workspace = client.get(
            "/api/v1/workspace/access",
            headers=_auth_headers(customer, organization_id),
        )
        assert workspace.status_code == 200, workspace.text
        profile_payload = workspace.json()["product_profile"]
        assert profile_payload["product_key"] == "onecore-healthcare"
        assert profile_payload["institution_type_label"] == "Hospital"
        assert any(
            module["runtime_module"] == "hospital"
            for module in profile_payload["visible_modules"]
        )
        patient = client.post(
            "/api/v1/healthcare/patients",
            headers=_auth_headers(customer, organization_id),
            json={
                "medical_record_number": "TEST-MRN-001",
                "profile": {"first_name": "Test", "consent": "synthetic"},
            },
        )
        assert patient.status_code == 200, patient.text
        patient_list = client.get(
            "/api/v1/healthcare/patients",
            headers=_auth_headers(customer, organization_id),
        )
        assert patient_list.status_code == 200, patient_list.text
        assert patient_list.json()[0]["medical_record_number"] == "TEST-MRN-001"

        with TestingSession() as db:
            enabled_modules = db.query(TenantProductProfile).filter_by(
                organization_id=organization_id
            ).one().enabled_education_modules
        blocked_dependency = client.put(
            f"/api/v1/admin/platform/product-centre/clients/{organization_id}/modules",
            headers=sa_headers,
            json={
                "enabled_modules": [
                    module for module in enabled_modules if module != "inventory"
                ],
                "auto_resolve_dependencies": False,
                "reason": "Verify required inventory dependency",
            },
        )
        assert blocked_dependency.status_code == 422

        wrong_product_package = client.put(
            f"/api/v1/admin/platform/product-centre/clients/{organization_id}/package",
            headers=sa_headers,
            json={
                "package_code": "standard",
                "reason": "Reject Education package on Healthcare tenant",
            },
        )
        assert wrong_product_package.status_code == 422

        invited_payload = {
            **payload,
            "idempotency_key": "prov-healthcare-invited-admin-001",
            "name": "North Clinic",
            "slug": "north-clinic",
            "admin_full_name": "North Clinic Admin",
            "admin_email": "north-admin@example.org",
        }
        invited_tenant = client.post(
            "/api/v1/admin/platform/product-centre/clients/provision",
            headers=sa_headers,
            json=invited_payload,
        )
        assert invited_tenant.status_code == 201, invited_tenant.text

        invited_organization_id = invited_tenant.json()["organization_id"]
        assert invited_tenant.json()["administrator"]["status"] == "invitation_email_queued"
        assert "north-admin@example.org" in delivered_emails
        with TestingSession() as db:
            invitation = db.query(OrganizationInvitation).filter_by(
                organization_id=invited_organization_id,
                email="north-admin@example.org",
                role="org_admin",
            ).one()
            assert invitation.accepted_at is None
            assert invitation.revoked_at is None
            assert len(invitation.token_hash) == 64
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
