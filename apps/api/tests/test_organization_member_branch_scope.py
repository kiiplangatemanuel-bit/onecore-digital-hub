from fastapi import HTTPException
import pytest

from app.api.platform_routes import _validated_member_branch_scope
from app.core.models import Branch


class _BranchQuery:
    def __init__(self, rows):
        self.rows = rows
    def filter(self, *_conditions):
        return self
    def all(self):
        return self.rows


class _BranchDB:
    def __init__(self, rows):
        self.rows = rows
    def query(self, model):
        assert model is Branch
        return _BranchQuery(self.rows)


def test_member_branch_scope_keeps_explicit_unrestricted_scope():
    assert _validated_member_branch_scope(_BranchDB([]), 7, " * ") == "*"


def test_member_branch_scope_normalizes_and_deduplicates_branch_ids():
    db = _BranchDB([Branch(id="branch-a"), Branch(id="branch-b")])
    assert _validated_member_branch_scope(db, 7, " branch-a, branch-b,branch-a ") == "branch-a,branch-b"


def test_member_branch_scope_rejects_empty_scope():
    with pytest.raises(HTTPException) as exc:
        _validated_member_branch_scope(_BranchDB([]), 7, " , ")
    assert exc.value.status_code == 422


def test_member_branch_scope_rejects_branch_outside_organization():
    db = _BranchDB([Branch(id="branch-a")])
    with pytest.raises(HTTPException) as exc:
        _validated_member_branch_scope(db, 7, "branch-a,branch-other-tenant")
    assert exc.value.status_code == 422


def test_member_access_update_locks_organization_before_membership_row():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "platform_routes.py").read_text(encoding="utf-8")
    start = source.index("def update_organization_member(")
    section = source[start:source.index("@router.", start + 1)]
    organization_lock = section.index("db.query(Organization)")
    membership_lock = section.index("db.query(Membership)")
    assert organization_lock < membership_lock
    assert ".with_for_update()" in section[organization_lock:membership_lock]
