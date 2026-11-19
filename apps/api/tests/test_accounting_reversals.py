from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.routes import _accounting_reversal_lines, AccountingJournalReverseIn
from app.main import app


def test_journal_reversal_route_is_registered():
    paths = app.openapi()["paths"]
    assert "/api/v1/accounting/journals/{journal_id}/reverse" in paths
    params = paths["/api/v1/accounting/journals/{journal_id}/reverse"]["post"]["requestBody"]
    assert params["required"] is True


def test_journal_reversal_swaps_debits_and_credits_and_preserves_dimensions():
    source = [
        SimpleNamespace(account_id=11, description="Cash receipt", debit=Decimal("75.00"),
                        credit=Decimal("0.00"), branch_id="branch-a"),
        SimpleNamespace(account_id=12, description="Service revenue", debit=Decimal("0.00"),
                        credit=Decimal("75.00"), branch_id="branch-a"),
    ]
    reversal = _accounting_reversal_lines(source)
    assert [(x["account_id"], x["debit"], x["credit"], x["branch_id"]) for x in reversal] == [
        (11, Decimal("0.00"), Decimal("75.00"), "branch-a"),
        (12, Decimal("75.00"), Decimal("0.00"), "branch-a"),
    ]


def test_journal_reversal_requires_a_meaningful_reason_and_date():
    with pytest.raises(ValidationError):
        AccountingJournalReverseIn(reason="  ", entry_date=date(2026, 11, 19))
    payload = AccountingJournalReverseIn(reason="Correct posting error", entry_date=date(2026, 11, 19))
    assert payload.reason == "Correct posting error"
