from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.routes import _validate_unique_bank_statement_references


class _ExistingReferenceQuery:
    def __init__(self, result):
        self.result = result

    def join(self, *args):
        return self

    def filter(self, *args):
        return self

    def first(self):
        return self.result


class _ReferenceDB:
    def __init__(self, result=None):
        self.result = result

    def query(self, *args):
        return _ExistingReferenceQuery(self.result)


def _line(reference, day=date(2026, 11, 12)):
    return SimpleNamespace(reference=reference, transaction_date=day)


def test_bank_statement_reference_rejects_duplicate_within_import():
    with pytest.raises(HTTPException) as exc:
        _validate_unique_bank_statement_references(
            _ReferenceDB(), 4, 9, [_line("BANK-001"), _line("bank-001")]
        )
    assert exc.value.status_code == 422


def test_bank_statement_reference_rejects_reference_already_imported():
    with pytest.raises(HTTPException) as exc:
        _validate_unique_bank_statement_references(
            _ReferenceDB(result=(21,)), 4, 9, [_line("BANK-001")]
        )
    assert exc.value.status_code == 409


def test_bank_statement_reference_allows_unreferenced_or_new_lines():
    _validate_unique_bank_statement_references(
        _ReferenceDB(), 4, 9, [_line(""), _line("BANK-002")]
    )
