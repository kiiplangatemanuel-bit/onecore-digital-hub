import asyncio

import pytest
from fastapi import HTTPException

from app.api import education_management
from app.api import routes
from app.core.education_models import EducationStudent
from app.core.models import SchoolLearner


class _Upload:
    content_type = "text/csv"

    def __init__(self, content):
        self.content = content

    async def read(self, _limit):
        return self.content


class _Query:
    def __init__(self, result):
        self.result = result

    def filter_by(self, **_kwargs):
        return self

    def with_for_update(self):
        return self

    def first(self):
        return self.result


class _DB:
    def __init__(self, query_results):
        self.query_results = query_results
        self.added = []

    def query(self, model):
        return _Query(self.query_results.get(model))

    def add(self, row):
        self.added.append(row)

    def flush(self):
        pass

    def commit(self):
        pass

    def refresh(self, _row):
        pass


def test_education_csv_accepts_trimmed_headers_and_creates_student(monkeypatch):
    class Membership:
        organization_id = 1
        role = "registrar"
        branch_scope = "branch-1"

    class Programme:
        id = 2
        department_id = 3
        branch_id = "branch-1"

    class Department:
        id = 3
        branch_id = "branch-1"

    monkeypatch.setattr(education_management, "_programme", lambda *_args, **_kwargs: Programme())
    monkeypatch.setattr(education_management, "_department", lambda *_args, **_kwargs: Department())
    monkeypatch.setattr(education_management, "_branch", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(education_management, "can_access_branch", lambda _membership, branch: branch == "branch-1")
    db = _DB({EducationStudent: None})

    result = asyncio.run(education_management.upload_students_csv(
        _Upload(
            b" student_number , first_name , last_name , email , programme_id , department_id , branch_id \n"
            b"S-001,Ada,Student,ada@example.com,2,3,branch-1\n"
        ),
        Membership(),
        type("User", (), {"id": 8})(),
        db,
    ))

    assert result == {"created": 1, "updated": 0, "rows_processed": 1}
    student = next(row for row in db.added if isinstance(row, EducationStudent))
    assert student.student_number == "S-001"
    assert student.branch_id == "branch-1"


def test_education_csv_cannot_update_student_outside_branch_scope(monkeypatch):
    class Membership:
        organization_id = 1
        role = "registrar"
        branch_scope = "branch-1"

    class Programme:
        id = 2
        department_id = 3
        branch_id = "branch-1"

    class Department:
        id = 3
        branch_id = "branch-1"

    existing = type("Student", (), {
        "branch_id": "branch-2",
        "first_name": "Original",
    })()
    monkeypatch.setattr(education_management, "_programme", lambda *_args, **_kwargs: Programme())
    monkeypatch.setattr(education_management, "_department", lambda *_args, **_kwargs: Department())
    monkeypatch.setattr(education_management, "_branch", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(education_management, "can_access_branch", lambda _membership, branch: branch == "branch-1")
    db = _DB({EducationStudent: existing})

    with pytest.raises(HTTPException) as error:
        asyncio.run(education_management.upload_students_csv(
            _Upload(
                b"student_number,first_name,last_name,email,programme_id,department_id,branch_id\n"
                b"S-001,Changed,Student,changed@example.com,2,3,branch-1\n"
            ),
            Membership(),
            type("User", (), {"id": 8})(),
            db,
        ))

    assert error.value.status_code == 404
    assert existing.first_name == "Original"


def test_school_csv_cannot_update_learner_outside_branch_scope(monkeypatch):
    class Membership:
        organization_id = 1
        role = "registrar"
        branch_scope = "branch-1"

    existing = type("Learner", (), {
        "branch_id": "branch-2",
        "first_name": "Original",
    })()
    monkeypatch.setattr(routes, "can_access_branch", lambda _membership, branch: branch == "branch-1")
    monkeypatch.setattr(routes, "audit", lambda *_args, **_kwargs: None)
    db = _DB({SchoolLearner: existing})

    with pytest.raises(HTTPException) as error:
        asyncio.run(routes.upload_school_learners_csv(
            _Upload(
                b"admission_number,first_name,last_name,branch_id\n"
                b"A-001,Changed,Learner,branch-1\n"
            ),
            Membership(),
            type("User", (), {"id": 8})(),
            db,
        ))

    assert error.value.status_code == 404
    assert existing.first_name == "Original"
