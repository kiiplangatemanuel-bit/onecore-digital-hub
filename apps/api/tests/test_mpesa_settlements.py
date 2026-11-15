from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.api.mpesa_settlements import (SettlementEntry, _match_entry, _reconcile_unmatched_line, _recalculate_batch)


class _Query:
    def __init__(self, row):
        self.row = row
    def filter_by(self, **kwargs):
        return self
    def one_or_none(self):
        return self.row
    def filter(self, *args):
        return self


class _DB:
    def __init__(self, payment=None, refund=None, supplier=None):
        self.payment, self.refund, self.supplier = payment, refund, supplier
    def query(self, model):
        name = getattr(model, "__name__", "")
        if name == "MpesaPaymentIntent":
            return _Query(self.payment)
        if name == "MpesaRefundIntent":
            return _Query(self.refund)
        return _Query(self.supplier)


def _entry(amount="250.00", kind="collection"):
    return SettlementEntry(
        receipt_number="QAB1234567", transaction_type=kind,
        transaction_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
        amount=Decimal(amount),
    )


def test_collection_statement_line_matches_only_confirmed_receipt_and_exact_amount():
    row = SimpleNamespace(id=1, amount=Decimal("250.00"))
    kind, found, expected, status, detail = _match_entry(_DB(payment=row), 7, _entry())
    assert (kind, found.id, expected, status, detail) == ("collection", 1, Decimal("250.00"), "matched", "")


def test_payout_statement_line_identifies_confirmed_refund_source():
    row = SimpleNamespace(id=2, amount=Decimal("90.00"))
    kind, found, expected, status, _ = _match_entry(_DB(refund=row), 7, _entry("90.00", "payout"))
    # matched_type identifies the confirmed source record; the statement line
    # itself remains transaction_type="payout".
    assert kind == "refund" and found.id == 2 and status == "matched"


def test_statement_amount_mismatch_is_exception_not_silent_match():
    row = SimpleNamespace(id=3, amount=Decimal("250.00"))
    kind, found, expected, status, detail = _match_entry(_DB(payment=row), 7, _entry("249.00"))
    assert status == "amount_mismatch"
    assert expected == Decimal("250.00")
    assert "differs" in detail


def test_unknown_receipt_is_unmatched():
    kind, found, expected, status, detail = _match_entry(_DB(), 7, _entry())
    assert found is None and expected is None and status == "unmatched"
    assert "No successful" in detail


def test_statement_entry_requires_timezone_and_token_receipt():
    with pytest.raises(ValueError):
        SettlementEntry(receipt_number="QAB1234567", transaction_type="collection",
                        transaction_at=datetime(2026, 11, 9), amount=Decimal("1"))
    with pytest.raises(ValueError):
        SettlementEntry(receipt_number="bad receipt", transaction_type="collection",
                        transaction_at=datetime(2026, 11, 9, tzinfo=timezone.utc), amount=Decimal("1"))


def test_confirmed_supplier_b2c_payout_is_included_in_settlement_matching():
    row = SimpleNamespace(id=9, amount=Decimal("125.00"))
    kind, found, expected, status, detail = _match_entry(
        _DB(supplier=row), 7, _entry("125.00", "payout")
    )
    assert kind == "supplier_payout"
    assert found.id == 9
    assert expected == Decimal("125.00")
    assert status == "matched"
    assert detail == ""



def test_unmatched_statement_line_can_match_after_late_provider_callback():
    confirmed = SimpleNamespace(id=41, amount=Decimal("250.00"))
    line = SimpleNamespace(
        receipt_number="QAB1234567", transaction_type="collection",
        transaction_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
        amount=Decimal("250.00"), account_reference="",
        status="unmatched", matched_type="", matched_id=None,
        expected_amount=None, exception_detail="No successful receipt yet",
    )
    changed = _reconcile_unmatched_line(_DB(payment=confirmed), 7, line)
    assert changed is True
    assert line.status == "matched"
    assert line.matched_type == "collection"
    assert line.matched_id == 41
    assert line.expected_amount == Decimal("250.00")
    assert line.exception_detail == ""


def test_late_reconciliation_does_not_overwrite_non_unmatched_exceptions():
    line = SimpleNamespace(
        receipt_number="QAB1234567", transaction_type="collection",
        transaction_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
        amount=Decimal("250.00"), account_reference="",
        status="already_imported", matched_type="", matched_id=None,
        expected_amount=None, exception_detail="Already imported",
    )
    assert _reconcile_unmatched_line(
        _DB(payment=SimpleNamespace(id=42, amount=Decimal("250.00"))), 7, line
    ) is False
    assert line.status == "already_imported"
    assert line.exception_detail == "Already imported"


def test_recalculated_batch_totals_include_late_matches_and_preserve_exceptions():
    batch = SimpleNamespace()
    lines = [
        SimpleNamespace(status="matched", amount=Decimal("250.00")),
        SimpleNamespace(status="unmatched", amount=Decimal("75.00")),
        SimpleNamespace(status="amount_mismatch", amount=Decimal("20.00")),
    ]
    _recalculate_batch(batch, lines)
    assert batch.total_lines == 3
    assert batch.matched_lines == 1
    assert batch.exception_lines == 2
    assert batch.total_amount == Decimal("345.00")
    assert batch.matched_amount == Decimal("250.00")
    assert batch.status == "review_required"


def test_recalculated_batch_is_reconciled_only_when_every_line_matches():
    batch = SimpleNamespace()
    lines = [SimpleNamespace(status="matched", amount=Decimal("10.00"))]
    _recalculate_batch(batch, lines)
    assert batch.status == "reconciled"
    assert batch.exception_lines == 0
    assert batch.matched_amount == Decimal("10.00")
