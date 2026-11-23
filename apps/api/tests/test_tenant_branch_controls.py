from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.school_advanced import _create
from app.core.models import Record


class FakeDB:
    def __init__(self):
        self.rows = []

    def add(self, row):
        self.rows.append(row)

    def flush(self):
        return None


def membership(branch_scope="branch-a"):
    return SimpleNamespace(
        organization_id=41,
        branch_scope=branch_scope,
        _active_branch_id=None,
    )


def test_advanced_school_create_rejects_branchless_record_for_branch_scoped_member():
    db = FakeDB()

    with pytest.raises(HTTPException) as error:
        _create(
            db,
            membership(),
            SimpleNamespace(id=7),
            "fee_charge",
            {"amount": "100.00"},
        )

    assert error.value.status_code == 422
    assert db.rows == []


def test_advanced_school_create_accepts_only_authorised_branch():
    db = FakeDB()

    row = _create(
        db,
        membership("branch-a"),
        SimpleNamespace(id=7),
        "fee_charge",
        {"branch_id": "branch-a", "amount": "100.00"},
    )

    assert isinstance(row, Record)
    assert row.organization_id == 41
    assert row.branch_id == "branch-a"
    assert row.created_by == 7
    assert db.rows == [row]


def test_advanced_school_create_rejects_another_branch():
    db = FakeDB()

    with pytest.raises(HTTPException) as error:
        _create(
            db,
            membership("branch-a"),
            SimpleNamespace(id=7),
            "fee_charge",
            {"branch_id": "branch-b", "amount": "100.00"},
        )

    assert error.value.status_code == 403
    assert db.rows == []
