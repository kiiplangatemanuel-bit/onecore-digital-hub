from datetime import datetime, timezone
from decimal import Decimal
import pytest
from pydantic import ValidationError
from app.api.education_examinations import ExamCreate, ExamRegistrationCreate, AssessmentCreate, MarksBatch, MarkInput, ModerationDecision
from app.core.education_exam_models import EducationExam, EducationExamRegistration, EducationAssessment, EducationAssessmentMark, EducationPublishedResult
from app.main import app

def test_examination_models_are_tenant_scoped_and_distinct():
    models=[EducationExam,EducationExamRegistration,EducationAssessment,EducationAssessmentMark,EducationPublishedResult]
    assert len({m.__tablename__ for m in models})==len(models)
    for model in models:
        assert "organization_id" in model.__table__.c
        assert "branch_id" in model.__table__.c
        assert any(fk.target_fullname=="users.id" for col in model.__table__.columns for fk in col.foreign_keys)

def test_exam_payload_validates_attendance_and_registration_window():
    with pytest.raises(ValidationError):
        ExamCreate(semester_id=1,unit_id=1,code="EX1",name="Final",minimum_attendance_percent=101)
    with pytest.raises(ValidationError):
        ExamCreate(semester_id=1,unit_id=1,code="EX1",name="Final",registration_opens_at=datetime(2027,1,2,tzinfo=timezone.utc),registration_closes_at=datetime(2027,1,1,tzinfo=timezone.utc))

def test_assessment_and_mark_payloads_validate_scores_and_unique_candidates():
    with pytest.raises(ValidationError):
        AssessmentCreate(code="CAT1",name="Coursework",maximum_score=0,weight_percent=20)
    with pytest.raises(ValidationError):
        AssessmentCreate(code="CAT1",name="Coursework",maximum_score=100,weight_percent=101)
    with pytest.raises(ValidationError):
        MarksBatch(marks=[MarkInput(student_id=1,score=Decimal("10")),MarkInput(student_id=1,score=Decimal("20"))])
    with pytest.raises(ValidationError):
        ModerationDecision(decision="approve",reason="x")

def test_examination_endpoints_are_registered():
    paths=app.openapi()["paths"]
    expected={
        "/api/v1/education/examinations",
        "/api/v1/education/examinations/{exam_id}/status",
        "/api/v1/education/examinations/{exam_id}/registrations",
        "/api/v1/education/examinations/{exam_id}/assessments",
        "/api/v1/education/examinations/assessments/{assessment_id}/marks",
        "/api/v1/education/examinations/assessments/{assessment_id}/close-marking",
        "/api/v1/education/examinations/assessments/{assessment_id}/moderation/{mark_id}",
        "/api/v1/education/examinations/assessments/{assessment_id}/reopen",
        "/api/v1/education/examinations/assessments/{assessment_id}/approve",
        "/api/v1/education/examinations/{exam_id}/publish",
        "/api/v1/education/examinations/results",
    }
    assert expected.issubset(paths)

def test_examination_migration_is_reversible_and_enforces_rls():
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/"migrations"/"versions"/"0170_education_examinations.py"
    source=path.read_text(encoding="utf-8")
    assert 'revision = "0170_education_examinations"' in source
    assert 'down_revision = "0169_education_curriculum_unit_author"' in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "app.organization_id" in source
    assert "app.branch_scope" in source
    assert "def downgrade()" in source
