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
        "/api/v1/education/students/me/transcripts/{transcript_id}/verify",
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

def test_lifecycle_row_lookup_rejects_cross_tenant_and_cross_branch_records():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.api.education_student_lifecycle import _row

    class Query:
        def __init__(self, row):
            self.row = row
            self.filters = {}
        def filter_by(self, **kwargs):
            self.filters.update(kwargs)
            return self
        def first(self):
            if any(getattr(self.row, key, None) != value for key, value in self.filters.items()):
                return None
            return self.row

    class DB:
        def __init__(self, row):
            self.row = row
        def query(self, model):
            return Query(self.row)

    membership = SimpleNamespace(organization_id=7, branch_scope="branch-a", _active_branch_id=None)
    foreign_tenant = SimpleNamespace(id=1, organization_id=8, branch_id="branch-a")
    with pytest.raises(HTTPException) as tenant_error:
        _row(DB(foreign_tenant), object, membership, 1, "Lifecycle record")
    assert tenant_error.value.status_code == 404

    foreign_branch = SimpleNamespace(id=2, organization_id=7, branch_id="branch-b")
    with pytest.raises(HTTPException) as branch_error:
        _row(DB(foreign_branch), object, membership, 2, "Lifecycle record")
    assert branch_error.value.status_code == 404


def test_transcript_integrity_signature_is_canonical_and_detects_tampering():
    from app.api.education_student_lifecycle import _snapshot_digest

    snapshot = {"student_number": "OCU-0001", "academic_records": [{"unit": "ICT101", "grade": "A"}]}
    original = _snapshot_digest(snapshot)
    assert len(original) == 64
    assert original == _snapshot_digest({"academic_records": [{"grade": "A", "unit": "ICT101"}], "student_number": "OCU-0001"})
    tampered = {"student_number": "OCU-0001", "academic_records": [{"unit": "ICT101", "grade": "F"}]}
    assert original != _snapshot_digest(tampered)


def test_student_can_use_read_permission_for_self_service_graduation_submission():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.core.authorization import require_permission
    from app.api.education_student_lifecycle import submit_graduation_application
    import inspect

    student_membership = SimpleNamespace(role="student", _effective_permissions=None)
    require_permission(student_membership, "read")
    with pytest.raises(HTTPException):
        require_permission(student_membership, "create")
    assert 'require_permission(m, "read")' in inspect.getsource(submit_graduation_application)


def test_transcript_integrity_migration_backfills_hash_and_adds_student_acknowledgement():
    path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0172_transcript_integrity.py"
    source = path.read_text(encoding="utf-8")
    assert 'revision = "0172_transcript_integrity"' in source
    assert 'down_revision = "0171_education_student_lifecycle"' in source
    assert "snapshot_hmac_sha256" in source
    assert "student_verified_at" in source
    assert "student_verified_by" in source
    assert "def downgrade()" in source
