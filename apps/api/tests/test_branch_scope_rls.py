from types import SimpleNamespace

import pytest

from app.core.security import set_verified_branch_scope


def test_verified_branch_scope_is_saved_for_transaction_replay():
    db = SimpleNamespace(info={}, bind=None)
    set_verified_branch_scope(db, "branch-1,branch-2")
    assert db.info["onecore_branch_scope"] == "branch-1,branch-2"


def test_verified_branch_scope_allows_explicit_all_branch_membership():
    db = SimpleNamespace(info={}, bind=None)
    set_verified_branch_scope(db, "*")
    assert db.info["onecore_branch_scope"] == "*"


@pytest.mark.parametrize("value", ["branch-1,,branch-2", "branch-1,branch-1", "bad;DROP TABLE branches", "x" * 101])
def test_verified_branch_scope_rejects_malformed_identifiers(value):
    db = SimpleNamespace(info={}, bind=None)
    with pytest.raises(ValueError):
        set_verified_branch_scope(db, value)
