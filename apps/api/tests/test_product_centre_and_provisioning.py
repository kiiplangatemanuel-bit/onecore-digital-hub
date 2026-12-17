"""Comprehensive tests for OneCore Product Registry, Dependency Engine, Superadmin Provisioning & Client Isolation."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.education_academic_models import EducationAcademicYear, EducationSemester
from app.core.education_models import EducationDepartment, EducationProgramme
from app.core.models import (
    AuditEvent,
    Branch,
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

    planned = {p["product_key"]: p for p in PRODUCT_CATALOG[1:]}
    assert set(planned) == {"onecore-healthcare", "onecore-sacco", "onecore-industry-suite"}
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


def test_end_to_end_provisioning_isolation_deactivation_and_security():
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

        # Planned / future product provisioning rejected cleanly (422)
        for blocked_product in ("onecore-healthcare", "onecore-sacco"):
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
        assert "invitation_token" in college_data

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
