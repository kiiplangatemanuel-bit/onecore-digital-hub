from pathlib import Path
import pytest
from pydantic import ValidationError
from app.main import app
from app.api.education_student_lifecycle import ServiceRequestIn, ServiceRequestAction, ClearanceDecision, GraduationSubmit, GraduationDecision, FinanceClearanceIn, complete_registry_clearance, approve_graduation_award, issue_graduation_transcript, record_student_finance_clearance, action_student_service_request
from app.api.education_student_lifecycle import ServiceRequestIn, ServiceRequestAction, ClearanceDecision, GraduationSubmit, GraduationDecision
from app.core.authorization import request_module_action
from app.core.education_student_lifecycle_models import (
    EducationGraduationApplication,
    EducationTranscript,
    EducationFinanceClearance,
    EducationStudentServiceRequest,
    EducationDepartmentalClearance,
)
from app.core.education_models import EducationDepartment


def test_student_lifecycle_models_include_finance_clearance_and_transcript_integrity():
    models = [
        EducationStudentServiceRequest,
        EducationDepartmentalClearance,
        EducationGraduationApplication,
        EducationTranscript,
        EducationFinanceClearance,
    ]
    assert len({model.__tablename__ for model in models}) == 5
    assert "registry_completed_by" in EducationDepartmentalClearance.__table__.c
    assert "snapshot_sha256" in EducationTranscript.__table__.c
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
        "/api/v1/education/clearances/{clearance_id}/registry-completion",
        "/api/v1/education/students/{student_id}/finance-clearance",
        "/api/v1/education/transcripts/verify/{serial_number}",
        "/api/v1/education/graduation-applications/{application_id}/award-approval",
        "/api/v1/education/graduation-applications/{application_id}/transcripts",
        "/api/v1/education/students/me/transcripts/{transcript_id}/verify",
        "/api/v1/education/students/me/transcripts",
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
    acceptance = Path(__file__).resolve().parents[1]/"migrations"/"versions"/"0172_education_graduation_acceptance_gates.py"
    acceptance_source = acceptance.read_text(encoding="utf-8")
    assert "0172_education_graduation_acceptance_gates" in acceptance_source
    assert "ENABLE ROW LEVEL SECURITY" in acceptance_source
    assert "FORCE ROW LEVEL SECURITY" in acceptance_source
    assert "registry_completed_by" in acceptance_source
    assert "snapshot_sha256" in acceptance_source
    assert "education_finance_clearances" in acceptance_source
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


def test_transcript_digest_detects_snapshot_tampering():
    from app.api.education_student_lifecycle import _snapshot_digest
    original = {"student_number": "SYN-001", "academic_records": [{"unit_code": "ICT101", "grade": "A"}]}
    digest = _snapshot_digest(original)
    tampered = {"student_number": "SYN-001", "academic_records": [{"unit_code": "ICT101", "grade": "F"}]}
    assert _snapshot_digest(original) == digest
    assert _snapshot_digest(tampered) != digest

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
    assert 'require_permission(m,"read")' in inspect.getsource(submit_graduation_application).replace(" ", "")


def test_transcript_integrity_migration_backfills_hash_and_adds_student_acknowledgement():
    path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0172_transcript_integrity.py"
    source = path.read_text(encoding="utf-8")
    assert 'revision = "0172_transcript_integrity"' in source
    assert 'down_revision = "0171_education_student_lifecycle"' in source

    merge_path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0172_merge_graduation_transcript_integrity.py"
    merge_source = merge_path.read_text(encoding="utf-8")
    assert 'revision = "0172_merge_graduation_transcript_integrity"' in merge_source
    assert '"0172_education_graduation_acceptance_gates"' in merge_source
    assert '"0172_transcript_integrity"' in merge_source

    curriculum_path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0173_student_curriculum.py"
    curriculum_source = curriculum_path.read_text(encoding="utf-8")
    assert 'down_revision = "0172_merge_graduation_transcript_integrity"' in curriculum_source
    assert "snapshot_hmac_sha256" in source
    assert "student_verified_at" in source
    assert "student_verified_by" in source
    assert "def downgrade()" in source


def test_graduation_award_cannot_be_approved_before_registry_approval(monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    import app.api.education_student_lifecycle as lifecycle

    monkeypatch.setattr(lifecycle, "require_permission", lambda *args: None)
    monkeypatch.setattr(lifecycle, "_row", lambda *args: SimpleNamespace(status="submitted"))
    with pytest.raises(HTTPException) as error:
        lifecycle.approve_graduation_award(
            10, m=SimpleNamespace(role="university_admin"),
            u=SimpleNamespace(id=20), db=object(),
        )
    assert error.value.status_code == 409


def test_transcript_cannot_be_issued_before_independent_award_approval(monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    import app.api.education_student_lifecycle as lifecycle

    monkeypatch.setattr(lifecycle, "require_permission", lambda *args: None)
    application = SimpleNamespace(status="approved", award_approved_by=None)
    monkeypatch.setattr(lifecycle, "_row", lambda *args: application)
    with pytest.raises(HTTPException) as error:
        lifecycle.issue_graduation_transcript(
            10, m=SimpleNamespace(role="registrar"),
            u=SimpleNamespace(id=20), db=object(),
        )
    assert error.value.status_code == 409


def test_award_approver_cannot_issue_the_same_transcript(monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    import app.api.education_student_lifecycle as lifecycle

    monkeypatch.setattr(lifecycle, "require_permission", lambda *args: None)
    application = SimpleNamespace(status="awarded", award_approved_by=20, student_id=30)
    monkeypatch.setattr(lifecycle, "_row", lambda *args: application)
    with pytest.raises(HTTPException) as error:
        lifecycle.issue_graduation_transcript(
            10, m=SimpleNamespace(role="registrar"),
            u=SimpleNamespace(id=20), db=object(),
        )
    assert error.value.status_code == 403


def test_graduation_application_creator_cannot_approve_own_application(monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    import app.api.education_student_lifecycle as lifecycle

    monkeypatch.setattr(lifecycle, "require_permission", lambda *args: None)
    application = SimpleNamespace(requested_by=20, status="submitted")
    monkeypatch.setattr(lifecycle, "_row", lambda *args: application)
    with pytest.raises(HTTPException) as error:
        lifecycle.decide_graduation_application(
            10, lifecycle.GraduationDecision(decision="approve", reason="Reviewed"),
            m=SimpleNamespace(role="registrar"), u=SimpleNamespace(id=20), db=object(),
        )
    assert error.value.status_code == 403


def test_only_student_role_can_submit_own_graduation_application(monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    import app.api.education_student_lifecycle as lifecycle

    monkeypatch.setattr(lifecycle, "require_permission", lambda *args: None)
    with pytest.raises(HTTPException) as error:
        lifecycle.submit_graduation_application(
            lifecycle.GraduationSubmit(academic_year_id=4),
            m=SimpleNamespace(role="department_head"),
            u=SimpleNamespace(id=20), db=object(),
        )
    assert error.value.status_code == 403


def test_only_student_role_can_acknowledge_transcript_verification(monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    import app.api.education_student_lifecycle as lifecycle

    monkeypatch.setattr(lifecycle, "require_permission", lambda *args: None)
    with pytest.raises(HTTPException) as error:
        lifecycle.verify_my_transcript(
            10, m=SimpleNamespace(role="registrar"),
            u=SimpleNamespace(id=20), db=object(),
        )
    assert error.value.status_code == 403


def test_graduation_eligibility_blocks_outstanding_finance_balance(monkeypatch):
    from decimal import Decimal
    from types import SimpleNamespace
    import app.api.education_student_lifecycle as lifecycle
    from app.core.education_models import EducationProgramme, EducationDepartment
    from app.core.education_academic_models import EducationCurriculum, EducationCurriculumUnit
    from app.core.education_exam_models import EducationPublishedResult, EducationExam
    from app.core.models import AccountingInvoice

    programme = SimpleNamespace(total_credits=Decimal("3.00"))
    curriculum = SimpleNamespace(id=10, branch_id=None, level=1)
    curriculum_unit = SimpleNamespace(curriculum_id=10, unit_id=5, is_compulsory=True)
    unit = SimpleNamespace(id=5, credit_value=3)
    exam = SimpleNamespace(unit_id=5)
    result = SimpleNamespace(grade="A", total_score=85, remarks="Pass")
    invoice = SimpleNamespace(total=Decimal("100.00"), amount_paid=Decimal("90.00"))
    clearance = SimpleNamespace(
        branch_id=None,
        status="approved",
        registry_completed_by=1,
        registry_completed_at="2026-12-17T00:00:00Z",
    )

    class Query:
        def __init__(self, rows):
            self.rows = rows
        def filter_by(self, **kwargs):
            return self
        def filter(self, *args):
            return self
        def join(self, *args):
            return self
        def all(self):
            return self.rows
        def first(self):
            return self.rows[0] if self.rows else None
        def count(self):
            return len(self.rows)

    class DB:
        def query(self, *models):
            if models == (EducationProgramme,): return Query([programme])
            if models == (EducationCurriculum,): return Query([curriculum])
            if models == (EducationCurriculumUnit,): return Query([curriculum_unit])
            if models == (EducationPublishedResult, EducationExam, lifecycle.EducationUnit): return Query([(result, exam, unit)])
            if models == (AccountingInvoice,): return Query([invoice])
            if models == (lifecycle.EducationFinanceClearance,): return Query([])
            if models == (lifecycle.EducationDepartmentalClearance,): return Query([clearance])
            if models == (EducationDepartment,): return Query([SimpleNamespace(id=1)])
            raise AssertionError(f"Unexpected query: {models}")

    monkeypatch.setattr(lifecycle, "_branch", lambda *args: True)
    student = SimpleNamespace(
        id=7, organization_id=1, programme_id=2, curriculum_id=10,
        current_level=1, branch_id=None, status="active",
    )
    membership = SimpleNamespace(organization_id=1)
    eligibility = lifecycle._graduation_eligibility(DB(), membership, student)
    assert eligibility["checks"]["academic_credits_met"] is True
    assert eligibility["checks"]["finance_cleared"] is False
    assert eligibility["eligible"] is False
    assert eligibility["outstanding_balance"] == "10.00"

    # A student at level two cannot graduate against only a level-one curriculum.
    student.current_level = 2
    missing_level = lifecycle._graduation_eligibility(DB(), membership, student)
    assert missing_level["checks"]["curriculum_assigned"] is False
    assert missing_level["curriculum_levels_assigned"] == 1
    assert missing_level["curriculum_levels_required"] == 2


def test_student_transcript_verification_rejects_tampered_snapshot(monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    import app.api.education_student_lifecycle as lifecycle

    snapshot = {"student_number": "OCU-0001", "academic_records": [{"unit": "ICT101", "grade": "A"}]}
    transcript = SimpleNamespace(
        id=12, organization_id=7, student_id=3, branch_id="branch-a",
        status="issued", serial_number="TR-TEST-001",
        academic_snapshot={"student_number": "OCU-0001", "academic_records": [{"unit": "ICT101", "grade": "F"}]},
        snapshot_hmac_sha256=lifecycle._snapshot_digest(snapshot),
        student_verified_at=None, student_verified_by=None,
    )

    class Query:
        def filter_by(self, **kwargs):
            return self
        def first(self):
            return transcript

    class DB:
        def query(self, model):
            return Query()

    monkeypatch.setattr(lifecycle, "require_permission", lambda *args: None)
    monkeypatch.setattr(lifecycle, "_role", lambda membership: "student")
    monkeypatch.setattr(lifecycle, "_student", lambda *args: SimpleNamespace(id=3))
    monkeypatch.setattr(lifecycle, "_branch", lambda *args: True)
    monkeypatch.setattr(lifecycle, "_audit", lambda *args: None)
    monkeypatch.setattr(lifecycle, "_commit", lambda *args: None)

    with pytest.raises(HTTPException) as error:
        lifecycle.verify_my_transcript(
            12, m=SimpleNamespace(organization_id=7), u=SimpleNamespace(id=30), db=DB(),
        )
    assert error.value.status_code == 409
    assert error.value.detail == "Transcript integrity verification failed; contact the registry"



def test_finance_clearance_is_independent_and_auditable():
    from app.api.education_student_lifecycle import ClearanceCreate, FINANCE_ROLES
    assert EducationFinanceClearance.__tablename__ == "education_finance_clearances"
    assert {"verified_by", "verified_at", "balance_snapshot", "reason"}.issubset(
        EducationFinanceClearance.__table__.c.keys()
    )
    assert "education_finance" in FINANCE_ROLES
    assert "education_finance_approver" in FINANCE_ROLES
    with pytest.raises(ValidationError):
        ClearanceCreate(student_id=1, clearance_type="finance")


def test_finance_approval_requires_zero_balance_and_explicit_officer_attestation():
    import inspect
    import app.api.education_student_lifecycle as lifecycle
    source = inspect.getsource(lifecycle.record_student_finance_clearance)
    assert "FINANCE_ROLES" in source
    assert "outstanding>Decimal(\"0.00\")" in source
    assert "verified_by=u.id" in source
    assert "education.finance_clearance.recorded" in source
    eligibility = inspect.getsource(lifecycle._graduation_eligibility)
    assert "finance_attestation" in eligibility
    assert "finance_attestation.verified_by is not None" in eligibility
    assert "finance_attestation.verified_at is not None" in eligibility
    assert '"finance_cleared": outstanding<=Decimal("0.00") and finance_attestation is not None' in eligibility


def test_finance_clearance_downgrade_is_guarded_and_0174_is_data_preserving():
    root = Path(__file__).resolve().parents[1] / "migrations" / "versions"
    compatibility = (root / "0174_education_finance_clearance.py").read_text(encoding="utf-8")
    guard = (root / "0175_finance_clearance_downgrade_guard.py").read_text(encoding="utf-8")
    assert "DELETE FROM education_departmental_clearances" not in compatibility
    assert "pass" in compatibility
    for protected in ("education_finance_clearances", "education_student_service_requests", "education_departmental_clearances", "education_graduation_applications", "education_transcripts", "education_students.curriculum_id", "education_departments.head_user_id"):
        assert protected in guard
    assert "Unsafe downgrade blocked" in guard


def test_transcript_model_retains_hmac_and_student_verification_audit():
    columns = EducationTranscript.__table__.c
    assert "snapshot_hmac_sha256" in columns
    assert "student_verified_at" in columns
    assert "student_verified_by" in columns



def test_transcript_tenant_student_index_has_forward_migration():
    from app.core.education_student_lifecycle_models import EducationTranscript

    model_index = next(
        (index for index in EducationTranscript.__table__.indexes
         if index.name == "ix_education_transcript_org_student"),
        None,
    )
    assert model_index is not None
    assert tuple(column.name for column in model_index.columns) == (
        "organization_id",
        "student_id",
    )

    path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0176_transcript_composite_index.py"
    source = path.read_text(encoding="utf-8")
    assert 'revision = "0176_transcript_composite_index"' in source
    assert 'down_revision = "0175_finance_clearance_downgrade_guard"' in source
    assert '"ix_education_transcript_org_student"' in source
    assert '["organization_id", "student_id"]' in source
    assert "def downgrade()" in source
