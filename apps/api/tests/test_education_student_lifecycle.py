from pathlib import Path
import pytest
from pydantic import ValidationError
from app.main import app
from app.api.education_student_lifecycle import ServiceRequestIn, ServiceRequestAction, ClearanceDecision, GraduationSubmit, GraduationDecision, FinanceClearanceIn, complete_registry_clearance, approve_graduation_award, issue_graduation_transcript, record_student_finance_clearance, action_student_service_request
from app.core.authorization import request_module_action
from app.core.education_student_lifecycle_models import (
    EducationStudentServiceRequest, EducationDepartmentalClearance,
    EducationGraduationApplication, EducationTranscript, EducationFinanceClearance,
)

def test_student_lifecycle_models_are_tenant_and_branch_scoped():
    models=[EducationStudentServiceRequest,EducationDepartmentalClearance,EducationGraduationApplication,EducationTranscript]
    models.append(EducationFinanceClearance)
    assert len({x.__tablename__ for x in models})==5
    assert "registry_completed_by" in EducationDepartmentalClearance.__table__.c
    assert "snapshot_sha256" in EducationTranscript.__table__.c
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
        "/api/v1/education/clearances/{clearance_id}/registry-completion",
        "/api/v1/education/students/{student_id}/finance-clearance",
        "/api/v1/education/transcripts/verify/{serial_number}",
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
    acceptance = Path(__file__).resolve().parents[1]/"migrations"/"versions"/"0172_education_graduation_acceptance_gates.py"
    acceptance_source = acceptance.read_text(encoding="utf-8")
    assert "0172_education_graduation_acceptance_gates" in acceptance_source
    assert "ENABLE ROW LEVEL SECURITY" in acceptance_source
    assert "FORCE ROW LEVEL SECURITY" in acceptance_source
    assert "registry_completed_by" in acceptance_source
    assert "snapshot_sha256" in acceptance_source
    assert "education_finance_clearances" in acceptance_source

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


def test_transcript_digest_detects_snapshot_tampering():
    from app.api.education_student_lifecycle import _transcript_digest
    original = {"student_number": "SYN-001", "academic_records": [{"unit_code": "ICT101", "grade": "A"}]}
    digest = _transcript_digest(original)
    tampered = {"student_number": "SYN-001", "academic_records": [{"unit_code": "ICT101", "grade": "F"}]}
    assert _transcript_digest(original) == digest
    assert _transcript_digest(tampered) != digest

class _FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = {}
    def filter_by(self, **kwargs):
        self.filters.update(kwargs)
        return self
    def filter(self, *args):
        return self
    def first(self):
        return next((row for row in self.rows if all(getattr(row, k, None) == v for k, v in self.filters.items())), None)
    def all(self):
        return [row for row in self.rows if all(getattr(row, k, None) == v for k, v in self.filters.items())]
    def count(self):
        return len(self.all())

class _FakeDB:
    def __init__(self, mapping):
        self.mapping = mapping
    def query(self, model):
        return _FakeQuery(self.mapping.get(model, []))

def test_registry_cannot_complete_a_clearance_before_department_approval():
    from types import SimpleNamespace
    from fastapi import HTTPException
    row = SimpleNamespace(id=11, organization_id=7, branch_id=None, status="pending",
                          reviewed_by=None, registry_completed_at=None)
    db = _FakeDB({EducationDepartmentalClearance: [row]})
    membership = SimpleNamespace(organization_id=7, role="registrar", branch_scope="*", _active_branch_id=None)
    user = SimpleNamespace(id=20)
    with pytest.raises(HTTPException) as error:
        complete_registry_clearance(11, membership, user, db)
    assert error.value.status_code == 409

def test_registry_cannot_replace_department_head_approval_of_service_request():
    from types import SimpleNamespace
    from fastapi import HTTPException
    row = SimpleNamespace(id=12, organization_id=7, branch_id=None, department_id=4,
                          created_by=3, status="submitted")
    department = SimpleNamespace(id=4, organization_id=7, head_user_id=30)
    db = _FakeDB({EducationStudentServiceRequest: [row], EducationDepartment: [department]})
    membership = SimpleNamespace(organization_id=7, role="registrar", branch_scope="*", _active_branch_id=None)
    user = SimpleNamespace(id=20)
    payload = ServiceRequestAction(status="approved", resolution="Approved by department")
    with pytest.raises(HTTPException) as error:
        action_student_service_request(12, payload, membership, user, db)
    assert error.value.status_code == 403

def test_finance_clearance_rejects_users_without_finance_update_authority():
    from types import SimpleNamespace
    from fastapi import HTTPException
    membership = SimpleNamespace(organization_id=7, role="viewer", branch_scope="*", _active_branch_id=None)
    with pytest.raises(HTTPException) as error:
        record_student_finance_clearance(5, FinanceClearanceIn(reason="Synthetic verification"), membership, SimpleNamespace(id=2), _FakeDB({}))
    assert error.value.status_code == 403

def test_finance_clearance_is_blocked_by_an_outstanding_balance():
    from types import SimpleNamespace
    from decimal import Decimal
    from fastapi import HTTPException
    student = SimpleNamespace(id=5, organization_id=7, branch_id=None, user_id=None)
    department = SimpleNamespace(id=4, organization_id=7, is_active=True, branch_id=None)
    clearance = SimpleNamespace(organization_id=7, student_id=5, clearance_type="graduation", department_id=4, status="approved", registry_completed_by=8, registry_completed_at=object())
    invoice = SimpleNamespace(organization_id=7, education_student_id=5, invoice_type="receivable", status="posted", total=Decimal("500.00"), amount_paid=Decimal("0.00"))
    db = _FakeDB({
        __import__("app.core.education_models", fromlist=["EducationStudent"]).EducationStudent: [student],
        __import__("app.core.education_models", fromlist=["EducationDepartment"]).EducationDepartment: [department],
        EducationDepartmentalClearance: [clearance],
        __import__("app.core.models", fromlist=["AccountingInvoice"]).AccountingInvoice: [invoice],
    })
    membership = SimpleNamespace(organization_id=7, role="accountant", branch_scope="*", _active_branch_id=None)
    with pytest.raises(HTTPException) as error:
        record_student_finance_clearance(5, FinanceClearanceIn(reason="Synthetic finance review"), membership, SimpleNamespace(id=9), db)
    assert error.value.status_code == 409

def test_award_and_transcript_cannot_be_processed_before_registry_approval():
    from types import SimpleNamespace
    from fastapi import HTTPException
    application = SimpleNamespace(id=13, organization_id=7, branch_id=None, status="submitted",
                                  reviewed_by=None, requested_by=2, award_approved_by=None)
    db = _FakeDB({EducationGraduationApplication: [application]})
    membership = SimpleNamespace(organization_id=7, role="university_admin", branch_scope="*", _active_branch_id=None)
    user = SimpleNamespace(id=8)
    with pytest.raises(HTTPException) as award_error:
        approve_graduation_award(13, membership, user, db)
    assert award_error.value.status_code == 409
    with pytest.raises(HTTPException) as transcript_error:
        issue_graduation_transcript(13, membership, user, db)
    assert transcript_error.value.status_code == 409
