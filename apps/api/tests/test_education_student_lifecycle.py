from pathlib import Path
import pytest
from pydantic import ValidationError
from app.main import app
from app.api.education_student_lifecycle import ServiceRequestIn, ServiceRequestAction, ClearanceDecision, GraduationSubmit, GraduationDecision
from app.core.authorization import request_module_action
from app.core.education_student_lifecycle_models import (
    EducationStudentServiceRequest, EducationDepartmentalClearance,
    EducationGraduationApplication, EducationTranscript,
)

def test_student_lifecycle_models_are_tenant_and_branch_scoped():
    models=[EducationStudentServiceRequest,EducationDepartmentalClearance,EducationGraduationApplication,EducationTranscript]
    assert len({x.__tablename__ for x in models})==4
    for model in models:
        assert "organization_id" in model.__table__.c
        assert "branch_id" in model.__table__.c
        assert any(fk.target_fullname=="users.id" for col in model.__table__.columns for fk in col.foreign_keys)

def test_service_and_clearance_payload_validation():
    with pytest.raises(ValidationError):
        ServiceRequestIn(department_id=1,category="x",subject="Hi",description="too short")
    with pytest.raises(ValidationError):
        ServiceRequestAction(status="delete")
    with pytest.raises(ValidationError):
        ClearanceDecision(decision="approve",reason="x")
    with pytest.raises(ValidationError):
        GraduationDecision(decision="maybe",reason="not valid")

def test_student_lifecycle_api_routes_are_registered():
    paths=app.openapi()["paths"]
    expected={
        "/api/v1/education/students/me/service-requests",
        "/api/v1/education/service-requests",
        "/api/v1/education/service-requests/{request_id}",
        "/api/v1/education/clearances",
        "/api/v1/education/clearances/{clearance_id}/decision",
        "/api/v1/education/students/{student_id}/graduation-eligibility",
        "/api/v1/education/students/me/graduation-applications",
        "/api/v1/education/graduation-applications",
        "/api/v1/education/graduation-applications/{application_id}/decision",
        "/api/v1/education/graduation-applications/{application_id}/award-approval",
        "/api/v1/education/graduation-applications/{application_id}/transcripts",
        "/api/v1/education/students/me/transcripts",
    }
    assert expected.issubset(paths)

def test_student_lifecycle_migration_is_reversible_and_rls_protected():
    path=Path(__file__).resolve().parents[1]/"migrations"/"versions"/"0171_education_student_lifecycle.py"
    source=path.read_text(encoding="utf-8")
    assert 'revision = "0171_education_student_lifecycle"' in source
    assert 'down_revision = "0170_education_examinations"' in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "app.organization_id" in source and "app.branch_scope" in source
    assert "GRANT SELECT, INSERT, UPDATE, DELETE" in source
    assert "head_user_id" in source
    assert "def downgrade()" in source

def test_department_head_is_an_explicit_existing_identity_assignment():
    from app.core.education_models import EducationDepartment
    from app.core.authorization import ROLE_PERMISSIONS, ROLE_MODULES
    assert "head_user_id" in EducationDepartment.__table__.c
    for role in ("department_head", "hod", "dean", "faculty_dean"):
        assert {"read", "update", "manage"}.issubset(ROLE_PERMISSIONS[role])
        assert "school" in ROLE_MODULES[role]

def test_student_self_service_posts_do_not_grant_tenant_wide_create():
    assert request_module_action("/api/v1/education/students/me/service-requests", "POST") == ("school", "read")
    assert request_module_action("/api/v1/education/students/me/graduation-applications", "POST") == ("school", "read")
