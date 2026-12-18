"""PostgreSQL 17 Security, Isolation & Provisioning Acceptance Tests (Sections 3 & 4).

Executes directly against PostgreSQL 17 (never SQLite) with real TenantProductProfile,
TenantProvisioningJob, NOBYPASSRLS enforcement, and FastAPI endpoints.
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.database import engine, get_db
from app.core.education_academic_models import EducationAcademicYear, EducationSemester
from app.core.education_models import (
    EducationApplicant,
    EducationApplicantDocument,
    EducationDepartment,
    EducationProgramme,
    EducationStudent,
)
from app.core.models import (
    AuditEvent,
    Branch,
    Membership,
    Organization,
    SchoolClass,
    SchoolLearner,
    User,
)
from app.core.platform_commerce_models import ManagedFile
from app.core.platform_product_models import TenantProductProfile
from app.core.security import create_access_token, hash_password
from app.main import app


pytestmark = pytest.mark.skipif(
    engine.dialect.name != "postgresql",
    reason="PostgreSQL 17 required for security & RLS acceptance tests",
)


def _auth_headers(
    user: User,
    org_id: int | None = None,
    *,
    mfa_verified: bool = False,
) -> dict[str, str]:
    token = create_access_token(user.id, user.auth_version, mfa_verified=mfa_verified)
    headers = {"Authorization": f"Bearer {token}"}
    if org_id is not None:
        headers["X-Organization-ID"] = str(org_id)
    return headers


def test_postgresql_17_five_institution_provisioning_rls_and_security_isolation():
    suffix = uuid.uuid4().hex[:8]
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app, base_url="http://localhost:8000")

    try:
        with TestingSession() as db:
            superadmin = User(
                email=f"sec-sa-{suffix}@onecore.co.ke",
                full_name="Security Superadmin",
                password_hash=hash_password("SuperPass#2026"),
                platform_role="platform_admin",
                is_active=True,
            )
            junior_admin = User(
                email=f"sec-jadmin-{suffix}@example.org",
                full_name="Junior School Admin",
                password_hash=hash_password("JuniorPass#2026"),
                platform_role="customer",
                is_active=True,
            )
            junior_teacher = User(
                email=f"sec-jteacher-{suffix}@example.org",
                full_name="Junior Teacher",
                password_hash=hash_password("TeacherPass#2026"),
                platform_role="customer",
                is_active=True,
            )
            uni_admin = User(
                email=f"sec-uadmin-{suffix}@example.org",
                full_name="University Admin",
                password_hash=hash_password("UniPass#2026"),
                platform_role="customer",
                is_active=True,
            )
            senior_admin = User(
                email=f"sec-sadmin-{suffix}@example.org",
                full_name="Senior School Admin",
                password_hash=hash_password("SeniorPass#2026"),
                platform_role="customer",
                is_active=True,
            )
            college_admin = User(
                email=f"sec-cadmin-{suffix}@example.org",
                full_name="College Admin",
                password_hash=hash_password("CollegePass#2026"),
                platform_role="customer",
                is_active=True,
            )
            tvet_admin = User(
                email=f"sec-tadmin-{suffix}@example.org",
                full_name="TVET Admin",
                password_hash=hash_password("TVETPass#2026"),
                platform_role="customer",
                is_active=True,
            )
            outsider = User(
                email=f"sec-outsider-{suffix}@example.org",
                full_name="Outsider User",
                password_hash=hash_password("OutsiderPass#2026"),
                platform_role="customer",
                is_active=True,
            )
            db.add_all([superadmin, junior_admin, junior_teacher, uni_admin, senior_admin, college_admin, tvet_admin, outsider])
            db.commit()
            for u in (superadmin, junior_admin, junior_teacher, uni_admin, senior_admin, college_admin, tvet_admin, outsider):
                db.refresh(u)

        sa_headers = _auth_headers(superadmin, mfa_verified=True)

        # 1. Provision Institution A (Junior School, finance disabled, course registration disabled)
        j_payload = {
            "idempotency_key": f"sec-junior-{suffix}",
            "product_key": "onecore-education",
            "institution_type": "junior_school",
            "selected_modules": [
                "edu.institution_profile",
                "edu.academic_structure",
                "edu.roles_permissions",
                "edu.system_audit",
                "edu.admissions",
                "edu.applicant_verification",
                "edu.student_enrolment",
                "edu.student_records",
                "edu.classes_streams_subjects",
                "edu.attendance",
            ],
            "auto_resolve_dependencies": False,
            "package_code": "standard",
            "name": f"Sec Junior {suffix}",
            "slug": f"sec-junior-{suffix}",
            "academic_year_label": "2026",
            "calendar_cycle_type": "terms",
            "period_names": ["Term 1", "Term 2", "Term 3"],
            "grading_system": "cbc",
            "academic_structure_config": {"grades": ["Grade 7"], "streams": ["East"]},
            "admin_full_name": junior_admin.full_name,
            "admin_email": junior_admin.email,
        }
        j_res = client.post(
            "/api/v1/admin/platform/product-centre/clients/provision",
            headers=sa_headers,
            json=j_payload,
        )
        assert j_res.status_code == 201, j_res.text
        junior_org_id = j_res.json()["organization_id"]

        # Safe retry returns identical organization_id without duplicate
        j_retry = client.post(
            "/api/v1/admin/platform/product-centre/clients/provision",
            headers=sa_headers,
            json=j_payload,
        )
        assert j_retry.status_code == 201
        assert j_retry.json()["organization_id"] == junior_org_id

        # Duplicate slug with different idempotency key -> 409
        dup_res = client.post(
            "/api/v1/admin/platform/product-centre/clients/provision",
            headers=sa_headers,
            json={**j_payload, "idempotency_key": f"sec-junior-dup-{suffix}"},
        )
        assert dup_res.status_code == 409

        # 2. Provision Institution B (University, with finance + course registration enabled)
        u_res = client.post(
            "/api/v1/admin/platform/product-centre/clients/provision",
            headers=sa_headers,
            json={
                "idempotency_key": f"sec-uni-{suffix}",
                "product_key": "onecore-education",
                "institution_type": "university",
                "selected_modules": [
                    "edu.institution_profile",
                    "edu.academic_structure",
                    "edu.roles_permissions",
                    "edu.system_audit",
                    "edu.admissions",
                    "edu.applicant_verification",
                    "edu.student_enrolment",
                    "edu.student_records",
                    "edu.faculties_departments_programmes",
                    "edu.units_prerequisites_lecturers",
                    "edu.course_registration",
                    "edu.fee_structures",
                    "edu.student_billing",
                    "edu.fee_payments",
                    "edu.finance_ledger_reconciliation",
                ],
                "auto_resolve_dependencies": False,
                "package_code": "enterprise",
                "name": f"Sec University {suffix}",
                "slug": f"sec-uni-{suffix}",
                "academic_year_label": "2026/2027",
                "calendar_cycle_type": "semesters",
                "period_names": ["Semester 1", "Semester 2"],
                "grading_system": "gpa_4",
                "academic_structure_config": {
                    "departments": ["Computer Science"],
                    "programmes": ["BSc Computer Science"],
                },
                "admin_full_name": uni_admin.full_name,
                "admin_email": uni_admin.email,
            },
        )
        assert u_res.status_code == 201, u_res.text
        uni_org_id = u_res.json()["organization_id"]

        # 3–5. Provision the remaining institution types using the same
        # Education product and isolated tenant provisioning workflow.
        school_modules = [
            "edu.institution_profile", "edu.academic_structure", "edu.roles_permissions",
            "edu.system_audit", "edu.admissions", "edu.applicant_verification",
            "edu.student_enrolment", "edu.student_records", "edu.classes_streams_subjects",
            "edu.attendance", "edu.examinations", "edu.marks_moderation",
            "edu.results_publishing", "edu.fee_structures", "edu.student_billing",
            "edu.fee_payments", "edu.finance_ledger_reconciliation",
        ]
        tertiary_modules = [
            "edu.institution_profile", "edu.academic_structure", "edu.roles_permissions",
            "edu.system_audit", "edu.admissions", "edu.applicant_verification",
            "edu.student_enrolment", "edu.student_records",
            "edu.faculties_departments_programmes", "edu.units_prerequisites_lecturers",
            "edu.course_registration", "edu.examinations", "edu.marks_moderation",
            "edu.results_publishing", "edu.transcripts", "edu.fee_structures",
            "edu.student_billing", "edu.fee_payments", "edu.finance_ledger_reconciliation",
            "edu.student_portal", "edu.student_service_requests", "edu.registrar_records",
            "edu.graduation_management", "edu.staff_profiles", "edu.institution_notifications",
            "edu.education_analytics_reports",
        ]
        institution_specs = [
            ("senior_school", "Senior School", senior_admin, school_modules,
             "terms", ["Term 1", "Term 2", "Term 3"], "844",
             {"grades": ["Grade 10", "Grade 11"], "streams": ["North", "South"]}),
            ("college", "College", college_admin, tertiary_modules,
             "intakes", ["January Intake", "September Intake"], "percentage",
             {"departments": ["Information Technology"], "programmes": ["Diploma in ICT"]}),
            ("tvet", "TVET", tvet_admin, [module for module in tertiary_modules if module != "edu.course_registration"] + ["edu.tvet_competency_assessment"],
             "intakes", ["January Intake", "May Intake", "September Intake"], "competency",
             {"departments": ["Electrical Engineering"], "programmes": ["Diploma in Electrical Installation"]}),
        ]
        additional_org_ids = {}
        for institution_type, label, admin, modules, calendar_type, periods, grading, structure in institution_specs:
            response = client.post(
                "/api/v1/admin/platform/product-centre/clients/provision",
                headers=sa_headers,
                json={
                    "idempotency_key": f"sec-{institution_type}-{suffix}",
                    "product_key": "onecore-education",
                    "institution_type": institution_type,
                    "selected_modules": modules,
                    "auto_resolve_dependencies": True,
                    "package_code": "enterprise",
                    "name": f"Sec {label} {suffix}",
                    "slug": f"sec-{institution_type.replace('_', '-')}-{suffix}",
                    "academic_year_label": "2026/2027",
                    "calendar_cycle_type": calendar_type,
                    "period_names": periods,
                    "grading_system": grading,
                    "academic_structure_config": structure,
                    "admin_full_name": admin.full_name,
                    "admin_email": admin.email,
                },
            )
            assert response.status_code == 201, f"{institution_type}: {response.text}"
            additional_org_ids[institution_type] = response.json()["organization_id"]

        senior_org_id = additional_org_ids["senior_school"]
        college_org_id = additional_org_ids["college"]
        tvet_org_id = additional_org_ids["tvet"]
        five_institution_ids = [
            junior_org_id, senior_org_id, college_org_id, tvet_org_id, uni_org_id,
        ]
        assert len(set(five_institution_ids)) == 5

        # Each tenant must receive its own academic calendar and its own
        # school class or tertiary programme structure.
        with TestingSession() as db:
            profiles = db.query(TenantProductProfile).filter(TenantProductProfile.organization_id.in_(five_institution_ids)).all()
            assert {profile.organization_id for profile in profiles} == set(five_institution_ids)
            for org_id in five_institution_ids:
                assert db.query(EducationAcademicYear).filter_by(organization_id=org_id).count() == 1
                assert db.query(EducationSemester).filter_by(organization_id=org_id).count() >= 2
            assert db.query(SchoolClass).filter_by(organization_id=junior_org_id).count() >= 1
            assert db.query(SchoolClass).filter_by(organization_id=senior_org_id).count() >= 1
            for org_id in (college_org_id, tvet_org_id, uni_org_id):
                assert db.query(EducationDepartment).filter_by(organization_id=org_id).count() >= 1
                assert db.query(EducationProgramme).filter_by(organization_id=org_id).count() >= 1

        # Seed a teacher membership in Junior School + a learner/student/document/invoice in University
        with TestingSession() as db:
            j_branch = db.query(Branch).filter_by(organization_id=junior_org_id).first()
            u_branch = db.query(Branch).filter_by(organization_id=uni_org_id).first()
            db.add(
                Membership(
                    user_id=junior_teacher.id,
                    organization_id=junior_org_id,
                    role="teacher",
                    branch_scope="*",
                    is_active=True,
                )
            )
            learner_j = SchoolLearner(
                organization_id=junior_org_id,
                branch_id=j_branch.id if j_branch else None,
                admission_number=f"JUN-{suffix}",
                first_name="Amina",
                last_name="Noor",
                status="active",
                created_by=junior_admin.id,
            )
            db.add(learner_j)

            u_prog = db.query(EducationProgramme).filter_by(organization_id=uni_org_id).first()
            u_applicant = EducationApplicant(
                organization_id=uni_org_id,
                branch_id=u_branch.id if u_branch else None,
                programme_id=u_prog.id,
                application_number=f"APP-{suffix}",
                first_name="Kipchoge",
                last_name="Kibet",
                email=f"kibet-{suffix}@example.org",
                intake_code="2026-SEP",
                academic_year=2026,
                status="enrolled",
                created_by=uni_admin.id,
            )
            db.add(u_applicant)
            db.flush()

            u_file = ManagedFile(
                organization_id=uni_org_id,
                branch_id=u_branch.id if u_branch else None,
                module_key="school",
                storage_key=f"edu/{uni_org_id}/transcript-{suffix}.pdf",
                original_filename="transcript.pdf",
                content_type="application/pdf",
                size_bytes=1024,
                sha256_hex="a" * 64,
                created_by=uni_admin.id,
            )
            db.add(u_file)
            db.flush()

            u_doc = EducationApplicantDocument(
                organization_id=uni_org_id,
                branch_id=u_branch.id if u_branch else None,
                applicant_id=u_applicant.id,
                managed_file_id=u_file.id,
                document_type="academic_certificate",
                status="pending",
                created_by=uni_admin.id,
            )
            u_student = EducationStudent(
                organization_id=uni_org_id,
                branch_id=u_branch.id if u_branch else None,
                applicant_id=u_applicant.id,
                programme_id=u_prog.id,
                student_number=f"UNI-{suffix}",
                full_name="Kipchoge Kibet",
                email=f"kibet-{suffix}@example.org",
                intake_code="2026-SEP",
                admission_year=2026,
                current_level=1,
                status="active",
                created_by=uni_admin.id,
            )
            db.add_all([u_doc, u_student])
            db.commit()
            db.refresh(learner_j)
            db.refresh(u_student)
            db.refresh(u_applicant)

        j_admin_headers = _auth_headers(junior_admin, junior_org_id)
        j_teacher_headers = _auth_headers(junior_teacher, junior_org_id)
        u_admin_headers = _auth_headers(uni_admin, uni_org_id)
        tenant_admins = [
            (junior_admin, junior_org_id),
            (senior_admin, senior_org_id),
            (college_admin, college_org_id),
            (tvet_admin, tvet_org_id),
            (uni_admin, uni_org_id),
        ]
        # Every institution can read its own academic calendar; the same token
        # must be rejected when its active-tenant header is changed to another.
        for index, (admin, org_id) in enumerate(tenant_admins):
            own_calendar = client.get(
                "/api/v1/education/academic-years",
                headers=_auth_headers(admin, org_id),
            )
            assert own_calendar.status_code == 200, f"own calendar failed for {org_id}: {own_calendar.text}"
            foreign_org_id = five_institution_ids[(index + 1) % len(five_institution_ids)]
            foreign_calendar = client.get(
                "/api/v1/education/academic-years",
                headers=_auth_headers(admin, foreign_org_id),
            )
            assert foreign_calendar.status_code == 403, (
                f"cross-institution calendar access was not denied: {org_id} -> {foreign_org_id}"
            )

        # Security Check 1: Cross-tenant student access -> 403 / 404 (no leak)
        cross_students = client.get(
            "/api/v1/education/students",
            headers=_auth_headers(junior_admin, uni_org_id),
        )
        assert cross_students.status_code == 403
        cross_student_detail = client.get(
            f"/api/v1/education/students/{u_student.id}",
            headers=j_admin_headers,
        )
        assert cross_student_detail.status_code == 404

        # Security Check 2: Cross-tenant financial access -> 403
        cross_invoices = client.get(
            "/api/v1/education/finance/invoices",
            headers=_auth_headers(junior_admin, uni_org_id),
        )
        assert cross_invoices.status_code == 403
        cross_stmt = client.get(
            f"/api/v1/education/finance/students/{u_student.id}/statement",
            headers=_auth_headers(junior_admin, uni_org_id),
        )
        assert cross_stmt.status_code == 403

        # Security Check 3: Cross-tenant document access -> 403 / 404
        cross_docs = client.get(
            "/api/v1/education/admission-documents",
            headers=_auth_headers(junior_admin, uni_org_id),
        )
        assert cross_docs.status_code == 403
        cross_app_docs = client.get(
            f"/api/v1/education/admissions/{u_applicant.id}/documents",
            headers=j_admin_headers,
        )
        assert cross_app_docs.status_code == 404

        # Security Check 4: Cross-tenant administrator access -> 403
        cross_org = client.get(
            "/api/v1/workspace/organization",
            headers=_auth_headers(junior_admin, uni_org_id),
        )
        assert cross_org.status_code == 403
        cross_members = client.get(
            "/api/v1/members",
            headers=_auth_headers(junior_admin, uni_org_id),
        )
        assert cross_members.status_code == 403

        # Security Check 5: Direct API access to disabled modules -> 403
        assert (
            client.get(
                "/api/v1/education/finance/fee-structures",
                headers=j_admin_headers,
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/v1/education/course-registrations",
                headers=j_admin_headers,
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/v1/school/classes",
                headers=u_admin_headers,
            ).status_code
            == 403
        )

        # Security Check 6: Direct API access to Healthcare & SACCO routes -> 403
        assert (
            client.get("/api/v1/healthcare/wards", headers=j_admin_headers).status_code
            == 403
        )
        assert (
            client.get("/api/v1/sacco/members", headers=u_admin_headers).status_code
            == 403
        )

        # Security Check 7 & 8: Unauthorized module activation & privilege escalation -> 403 + AuditEvent
        for actor_hdrs in (
            _auth_headers(outsider),
            j_admin_headers,
            j_teacher_headers,
        ):
            r_mod = client.put(
                f"/api/v1/admin/platform/product-centre/clients/{junior_org_id}/modules",
                headers=actor_hdrs,
                json={
                    "enabled_modules": ["edu.institution_profile", "edu.fee_structures"],
                    "reason": "Unauthorized activation attempt",
                },
            )
            assert r_mod.status_code == 403
            r_prov = client.post(
                "/api/v1/admin/platform/product-centre/clients/provision",
                headers=actor_hdrs,
                json={**j_payload, "idempotency_key": f"esc-{uuid.uuid4().hex[:6]}", "slug": f"esc-{uuid.uuid4().hex[:6]}"},
            )
            assert r_prov.status_code == 403

        with TestingSession() as db:
            unauth_events = (
                db.query(AuditEvent)
                .filter(
                    AuditEvent.actor_user_id.in_([outsider.id, junior_admin.id, junior_teacher.id]),
                    AuditEvent.action == "platform.product_centre.unauthorized_attempt",
                )
                .count()
            )
            assert unauth_events >= 6

        # Security Check 9: Tenant identifier manipulation -> 403
        assert (
            client.get(
                "/api/v1/school/learners",
                headers=_auth_headers(outsider, junior_org_id),
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/v1/school/learners",
                headers=_auth_headers(junior_admin, 999999999),
            ).status_code
            == 403
        )

        # Security Check 10: Mandatory module deactivation blocked (422) & non-destructive leaf deactivation
        mandatory_block = client.put(
            f"/api/v1/admin/platform/product-centre/clients/{junior_org_id}/modules",
            headers=sa_headers,
            json={
                "enabled_modules": [
                    "edu.institution_profile",
                    "edu.roles_permissions",
                    "edu.system_audit",
                    "edu.student_records",
                ],
                "reason": "Attempt removing mandatory academic structure",
            },
        )
        assert mandatory_block.status_code == 422

        deact_ok = client.put(
            f"/api/v1/admin/platform/product-centre/clients/{junior_org_id}/modules",
            headers=sa_headers,
            json={
                "enabled_modules": [
                    "edu.institution_profile",
                    "edu.academic_structure",
                    "edu.roles_permissions",
                    "edu.system_audit",
                    "edu.admissions",
                    "edu.applicant_verification",
                    "edu.student_enrolment",
                    "edu.student_records",
                    "edu.classes_streams_subjects",
                ],
                "reason": "Disable attendance while preserving historical rows",
            },
        )
        assert deact_ok.status_code == 200
        assert deact_ok.json()["historical_data_preserved"] is True

        # Disabled attendance endpoint now returns 403, while learners remain intact in PostgreSQL
        assert client.get("/api/v1/school/attendance", headers=j_admin_headers).status_code == 403
        with TestingSession() as db:
            assert db.query(SchoolLearner).filter_by(organization_id=junior_org_id).count() == 1

        # Verify PostgreSQL 17 forced RLS under the NOBYPASSRLS runtime role
        # independently for all five institution tenants.
        with engine.connect() as conn:
            role = conn.execute(text("""
                SELECT rolsuper, rolcreatedb, rolcreaterole, rolinherit, rolbypassrls, rolcanlogin
                FROM pg_roles WHERE rolname = 'onecore_api'
            """)).one()
            assert tuple(role) == (False, False, False, False, False, False), tuple(role)
            for admin, org_id in tenant_admins:
                conn.execute(text("RESET ROLE"))
                conn.execute(text("SET LOCAL ROLE onecore_api"))
                conn.execute(text("SELECT set_config('app.organization_id', :org_id, true)"), {"org_id": str(org_id)})
                conn.execute(text("SELECT set_config('app.user_id', :user_id, true)"), {"user_id": str(admin.id)})
                conn.execute(text("SELECT set_config('app.branch_scope', '*', true)"))
                conn.execute(text("SELECT set_config('app.platform_role', 'customer', true)"))
                for table in ("tenant_product_profiles", "education_academic_years"):
                    visible_orgs = [
                        row[0] for row in conn.execute(
                            text(f"SELECT organization_id FROM public.{table} WHERE organization_id = ANY(:org_ids)"),
                            {"org_ids": five_institution_ids},
                        ).fetchall()
                    ]
                    assert visible_orgs and set(visible_orgs) == {org_id}, (
                        f"RLS leaked another institution in {table} while bound to {org_id}: {visible_orgs}"
                    )
                conn.rollback()
    finally:
        app.dependency_overrides.clear()
