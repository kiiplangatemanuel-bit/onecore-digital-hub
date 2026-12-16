from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError
from fastapi import HTTPException

from app.api.education_management import (
    AdmissionCreate, AdmissionDecision, ApplicantDocumentCreate, ApplicantDocumentReview,
    DepartmentCreate, ProgrammeCreate, ProgrammeUpdate, StudentCurriculumAssignment, StudentLinkAccount, StudentUpdate, _branch,
)
from app.core.education_models import (
    EducationApplicant, EducationApplicantDocument, EducationDepartment, EducationProgramme, EducationStudent,
)
from app.core.authorization import ROLE_MODULES, ROLE_PERMISSIONS, module_for_request_path
from app.main import app


def test_higher_education_models_are_separate_from_k12_school_records():
    assert EducationDepartment.__tablename__ == "education_departments"
    assert EducationProgramme.__tablename__ == "education_programmes"
    assert EducationApplicant.__tablename__ == "education_applicants"
    assert EducationStudent.__tablename__ == "education_students"
    assert EducationApplicantDocument.__tablename__ == "education_applicant_documents"
    assert "school_learners" != EducationStudent.__tablename__
    assert "users.id" in {fk.target_fullname for fk in EducationStudent.__table__.c.user_id.foreign_keys}
    assert "password_hash" not in EducationStudent.__table__.c
    assert "curriculum_id" in EducationStudent.__table__.c


def test_department_and_programme_payload_validation():
    department = DepartmentCreate(code="COMP", name="School of Computing")
    assert department.code == "COMP"
    programme = ProgrammeCreate(
        code="BSC-IT", name="Bachelor of Science in IT", department_id=1,
        award_type="bachelor", duration_value=4, duration_unit="years",
        total_credits=Decimal("480.00"),
    )
    assert programme.award_type == "bachelor"
    assert programme.total_credits == Decimal("480.00")
    with pytest.raises(ValidationError):
        ProgrammeCreate(code="BAD", name="Invalid programme", department_id=1,
                        award_type="unrecognised")
    with pytest.raises(ValidationError):
        ProgrammeCreate(code="BAD", name="Invalid programme", department_id=1,
                        award_type="bachelor", duration_value=0)
    with pytest.raises(ValidationError):
        ProgrammeCreate(
            code="BAD", name="Invalid programme", department_id=1,
            award_type="bachelor", admission_requirements={"required_documents": ["bank_statement"]},
        )


def test_admission_payload_and_maker_checker_decision_validation():
    application = AdmissionCreate(
        programme_id=1, first_name="Ada", last_name="Student",
        email="ada@example.com", intake_code="2027-JAN", academic_year=2027,
    )
    assert application.study_mode == "full_time"
    with pytest.raises(ValidationError):
        AdmissionCreate(
            programme_id=1, first_name="Ada", last_name="Student",
            email="ada@example.com", date_of_birth=date.today(),
            intake_code="2027-JAN", academic_year=2027,
        )
    assert AdmissionDecision(decision="approve", reason="Requirements verified").decision == "approve"
    assert ApplicantDocumentCreate(managed_file_id=3, document_type="academic_certificate").document_type == "academic_certificate"
    assert ApplicantDocumentReview(status="verified", reason="Document checked").status == "verified"
    with pytest.raises(ValidationError):
        ApplicantDocumentReview(status="pending", reason="Not a review decision")
    with pytest.raises(ValidationError):
        ApplicantDocumentCreate(managed_file_id=3, document_type="bank_statement")
    with pytest.raises(ValidationError):
        AdmissionDecision(decision="approve", reason="x")


def test_student_profile_and_identity_link_payload_validation():
    assert StudentLinkAccount(user_id=9).user_id == 9
    assert StudentUpdate(phone="+254700000000").phone == "+254700000000"
    with pytest.raises(ValidationError):
        StudentUpdate(status="unknown")
    with pytest.raises(ValidationError):
        StudentUpdate(status="graduated")
    with pytest.raises(ValidationError):
        StudentUpdate()
    assert StudentCurriculumAssignment(curriculum_id=4).curriculum_id == 4
    with pytest.raises(ValidationError):
        StudentCurriculumAssignment(curriculum_id=0)


def test_university_education_api_routes_are_registered():
    paths = app.openapi()["paths"]
    expected = {
        "/api/v1/education/departments",
        "/api/v1/education/programmes",
        "/api/v1/education/programmes/{programme_id}",
        "/api/v1/education/admissions",
        "/api/v1/education/admissions/{application_id}/decision",
        "/api/v1/education/admissions/{application_id}/enrol",
        "/api/v1/education/admissions/{application_id}/documents",
        "/api/v1/education/admission-documents",
        "/api/v1/education/admission-documents/{document_id}/review",
        "/api/v1/education/students",
        "/api/v1/education/students/me",
        "/api/v1/education/students/{student_id}",
        "/api/v1/education/students/{student_id}/link-account",
        "/api/v1/education/students/{student_id}/curriculum",
    }
    assert expected.issubset(paths)


def test_university_roles_use_existing_education_entitlement_and_least_privilege():
    assert ROLE_PERMISSIONS["student"] == {"read"}
    assert "manage" in ROLE_PERMISSIONS["registrar"]
    assert "manage" in ROLE_PERMISSIONS["university_admin"]
    assert ROLE_MODULES["student"] == {"school", "documents", "workflows"}
    assert "school" in ROLE_MODULES["registrar"]
    assert module_for_request_path("/api/v1/education/students/me") == "school"


def test_education_migration_has_tenant_and_branch_rls_and_reversible_chain():
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations" / "versions" / "0165_education_student_information.py"
    ).read_text(encoding="utf-8")
    assert 'revision = "0165_education_student_information"' in migration
    assert 'down_revision = "0071_corporate_management_suite"' in migration
    assert "ENABLE ROW LEVEL SECURITY" in migration
    assert "FORCE ROW LEVEL SECURITY" in migration
    assert "app.organization_id" in migration
    assert "app.branch_scope" in migration
    assert "def downgrade()" in migration



def test_branch_scoped_membership_cannot_create_organisation_wide_records(monkeypatch):
    class MembershipStub:
        organization_id = 1

    monkeypatch.setattr(
        "app.api.education_management.branch_scope_ids",
        lambda membership: {"branch-1"},
    )
    with pytest.raises(HTTPException) as error:
        _branch(None, MembershipStub(), None)
    assert error.value.status_code == 403



def test_student_curriculum_migration_is_reversible_and_ambiguity_safe():
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations" / "versions" / "0173_student_curriculum.py"
    ).read_text(encoding="utf-8")
    assert 'revision = "0173_student_curriculum"' in migration
    assert 'down_revision = "0172_merge_graduation_transcript_integrity"' in migration
    assert "Only auto-assign when the correct curriculum is unambiguous" in migration
    assert "c.level = s.current_level" in migration
    assert "curriculum_id" in EducationStudent.__table__.c
    assert "def downgrade()" in migration
