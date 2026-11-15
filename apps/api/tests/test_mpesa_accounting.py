from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.mpesa_accounting import _journal_lines


def test_collection_lines_are_balanced_to_configured_accounts():
    mapping = SimpleNamespace(
        collection_clearing_account_id=1, collection_counter_account_id=2,
        payout_clearing_account_id=3, payout_counter_account_id=4,
        refund_clearing_account_id=5, refund_debit_account_id=6,
    )
    batch = SimpleNamespace(id=10)
    row = SimpleNamespace(status="matched", amount=Decimal("125.50"),
                          matched_type="collection", transaction_type="collection",
                          receipt_number="QWE123456")
    lines = _journal_lines(batch, [row], mapping)
    assert sum(x["debit"] for x in lines) == Decimal("125.50")
    assert sum(x["credit"] for x in lines) == Decimal("125.50")
    assert lines[0]["account_id"] == 1
    assert lines[1]["account_id"] == 2


@pytest.mark.parametrize("matched_type,transaction_type,debit_id,credit_id", [
    ("supplier_payout", "payout", 4, 3),
    ("refund", "payout", 6, 5),
])
def test_payout_lines_use_type_specific_mapping(matched_type, transaction_type, debit_id, credit_id):
    mapping = SimpleNamespace(
        collection_clearing_account_id=1, collection_counter_account_id=2,
        payout_clearing_account_id=3, payout_counter_account_id=4,
        refund_clearing_account_id=5, refund_debit_account_id=6,
    )
    row = SimpleNamespace(status="matched", amount=Decimal("20.00"),
                          matched_type=matched_type, transaction_type=transaction_type,
                          receipt_number="QWE123456")
    lines = _journal_lines(SimpleNamespace(id=1), [row], mapping)
    assert lines[0]["account_id"] == debit_id
    assert lines[1]["account_id"] == credit_id
    assert lines[0]["debit"] == lines[1]["credit"] == Decimal("20.00")


def test_unmatched_line_cannot_be_posted():
    mapping = SimpleNamespace(
        collection_clearing_account_id=1, collection_counter_account_id=2,
        payout_clearing_account_id=3, payout_counter_account_id=4,
        refund_clearing_account_id=5, refund_debit_account_id=6,
    )
    row = SimpleNamespace(status="amount_mismatch", amount=Decimal("20.00"),
                          matched_type="collection", transaction_type="collection",
                          receipt_number="QWE123456")
    with pytest.raises(HTTPException):
        _journal_lines(SimpleNamespace(id=1), [row], mapping)
