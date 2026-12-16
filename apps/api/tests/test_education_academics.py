from pathlib import Path
import pytest
from pydantic import ValidationError
from app.api.education_academics import (
    AcademicYearCreate, SemesterCreate, UnitCreate, CurriculumCreate,
    CurriculumUnitCreate, RegistrationCreate, RegistrationStatus,
    AttendanceSessionCreate, AttendanceMark, AttendanceBatch,
    ProgressionCreate, ProgressionDecision,
)
from app.core.education_academic_models import (
    EducationAcademicYear, EducationSemester, EducationUnit, EducationCurriculum,
    EducationCurriculumUnit, EducationUnitPrerequisite, EducationLecturerAssignment,
    EducationCourseRegistration, EducationAttendanceSession, EducationAttendanceRecord,
    EducationProgressionRecord,
)
from app.main import app

def test_academic_management_models_are_tenant_owned_and_distinct():
    models=[EducationAcademicYear,EducationSemester,EducationUnit,EducationCurriculum,
        EducationCurriculumUnit,EducationUnitPrerequisite,EducationLecturerAssignment,
        EducationCourseRegistration,EducationAttendanceSession,EducationAttendanceRecord,
        EducationProgressionRecord]
    assert len({m.__tablename__ for m in models})==len(models)
    for model in models:
        assert "organization_id" in model.__table__.c
        assert "users.id" in {fk.target_fullname for c in model.__table__.columns for fk in c.foreign_keys} or model is EducationUnitPrerequisite

def test_academic_year_and_semester_dates_are_validated_at_api_boundary():
    from datetime import date
    with pytest.raises(ValidationError):
        AcademicYearCreate(code="2027",name="2027 Academic Year",start_date=date(2027,1,1),end_date=date(2026,12,31))
    with pytest.raises(ValidationError):
        SemesterCreate(academic_year_id=1,code="S1",name="Semester 1",start_date=date(2027,2,1),end_date=date(2027,1,1))
    with pytest.raises(ValidationError):
        AcademicYearCreate(code="2027",name="2027 Academic Year",start_date=date(2027,1,1),end_date=date(2027,12,31),status="invalid")

def test_academic_payload_validation_rejects_invalid_values():
    with pytest.raises(ValidationError):
        UnitCreate(department_id=1,code="CSC101",name="Programming",credit_value=0)
    with pytest.raises(ValidationError):
        CurriculumCreate(programme_id=1,code="BSCIT-Y0",name="Year Zero",level=0)
    with pytest.raises(ValidationError):
        CurriculumUnitCreate(unit_id=1,semester_number=0)
    with pytest.raises(ValidationError):
        RegistrationStatus(status="passed")
    with pytest.raises(ValidationError):
        AttendanceMark(student_id=1,status="missing")
    with pytest.raises(ValidationError):
        AttendanceBatch(records=[])
    with pytest.raises(ValidationError):
        AttendanceBatch(records=[AttendanceMark(student_id=1,status="present"),AttendanceMark(student_id=1,status="late")])
    with pytest.raises(ValidationError):
        ProgressionCreate(student_id=1,to_level=1,reason="advance")
    with pytest.raises(ValidationError):
        ProgressionDecision(decision="approve",reason="x")

def test_academic_management_routes_are_registered():
    paths=app.openapi()["paths"]
    expected={
        "/api/v1/education/academic-years","/api/v1/education/academic-years/{academic_year_id}/status",
        "/api/v1/education/semesters","/api/v1/education/semesters/{semester_id}/status",
        "/api/v1/education/units","/api/v1/education/curricula",
        "/api/v1/education/curricula/{curriculum_id}/units",
        "/api/v1/education/units/{unit_id}/prerequisites",
        "/api/v1/education/lecturer-assignments",
        "/api/v1/education/course-registrations",
        "/api/v1/education/course-registrations/{registration_id}",
        "/api/v1/education/attendance-sessions",
        "/api/v1/education/attendance-sessions/{session_id}/records",
        "/api/v1/education/attendance-sessions/{session_id}/records",
        "/api/v1/education/progression",
        "/api/v1/education/progression/{record_id}/decision",
    }
    assert expected.issubset(paths)

def test_academic_migration_is_reversible_and_enforces_rls():
    path=Path(__file__).resolve().parents[1]/"migrations"/"versions"/"0167_education_academic_management.py"
    source=path.read_text(encoding="utf-8")
    assert 'revision = "0167_education_academic_management"' in source
    assert 'down_revision = "0166_education_applicant_documents"' in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "app.organization_id" in source
    assert "app.branch_scope" in source
    assert "def downgrade()" in source


def test_progression_must_be_sequential_and_requires_next_level_curriculum(monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    import app.api.education_academics as academics

    monkeypatch.setattr(academics, "require_permission", lambda *args: None)
    monkeypatch.setattr(academics, "_role", lambda membership: "registrar")
    student = SimpleNamespace(id=8, status="active", current_level=1)
    monkeypatch.setattr(academics, "_row", lambda *args: student)

    with pytest.raises(HTTPException) as error:
        academics.propose_progression(
            academics.ProgressionCreate(student_id=8, to_level=3, reason="Skip a year"),
            m=SimpleNamespace(organization_id=1, role="registrar"),
            u=SimpleNamespace(id=9), db=object(),
        )
    assert error.value.status_code == 422
