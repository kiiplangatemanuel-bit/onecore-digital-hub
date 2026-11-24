from decimal import Decimal

import pytest

from app.services.source_gl_reconciliation import (
    LedgerEvidence,
    SourceEvidence,
    build_reconciliation_report,
    reconcile_source_evidence,
)


def source(**overrides):
    values = dict(
        source_type="invoice", source_id=12, source_reference="INV-12",
        amount=Decimal("125.00"), currency="KES", branch_id="branch-a",
        evidence_reference="invoice:12",
    )
    values.update(overrides)
    return SourceEvidence(**values)


def ledger(**overrides):
    values = dict(
        journal_id=44, status="posted", debit=Decimal("125.00"),
        credit=Decimal("125.00"), currency="KES", branch_id="branch-a",
        account_ids=frozenset({1, 2}),
    )
    values.update(overrides)
    return LedgerEvidence(**values)


def test_source_reconciliation_requires_independent_source_total_and_posted_balanced_journal():
    result = reconcile_source_evidence(source(), ledger(), expected_accounts={1, 2})
    assert result.matched
    assert result.source_amount == result.ledger_debit == result.ledger_credit


@pytest.mark.parametrize(
    ("ledger_change", "expected"),
    [
        ({"status": "draft"}, "journal_not_posted"),
        ({"credit": Decimal("124.99")}, "journal_unbalanced"),
        ({"debit": Decimal("124.00"), "credit": Decimal("124.00")}, "source_ledger_amount_mismatch"),
        ({"currency": "USD"}, "currency_mismatch"),
        ({"branch_id": "branch-b"}, "branch_mismatch"),
        ({"account_ids": frozenset({1, 3})}, "account_mapping_mismatch"),
    ],
)
def test_reconciliation_fails_closed_for_ledger_evidence_mismatches(ledger_change, expected):
    result = reconcile_source_evidence(source(), ledger(**ledger_change), expected_accounts={1, 2})
    assert not result.matched
    assert expected in result.differences


def test_missing_journal_is_a_mismatch_not_a_zero_value_match():
    result = reconcile_source_evidence(source(), None)
    assert not result.matched
    assert result.differences == ("journal_missing",)


def test_report_is_deterministic_and_does_not_hide_unimplemented_adapters():
    matched = reconcile_source_evidence(source(), ledger())
    missing = reconcile_source_evidence(
        source(source_type="payment", source_id=7, source_reference="PAY-7"), None
    )
    report = build_reconciliation_report(
        [missing, matched], organization_id=9,
        period_start="2026-11-01", period_end="2026-11-30",
        adapter_status={"invoice": "implemented", "fx": "not_implemented"},
    )
    assert report["summary"]["sources_checked"] == 2
    assert report["summary"]["matched"] is False
    assert report["summary"]["unimplemented_adapters"] == 1
    assert [row["source_type"] for row in report["results"]] == ["invoice", "payment"]


def test_invalid_or_non_finite_source_amount_is_rejected():
    with pytest.raises(ValueError):
        source(amount="NaN")


def test_report_keeps_currency_totals_separate():
    kes = reconcile_source_evidence(source(), ledger(), expected_accounts={1, 2})
    usd_source = source(source_type="invoice", source_id=13, source_reference="INV-13", amount=Decimal("10.00"), currency="USD")
    usd_ledger = ledger(journal_id=45, debit=Decimal("10.00"), credit=Decimal("10.00"), currency="USD")
    usd = reconcile_source_evidence(usd_source, usd_ledger, expected_accounts={1, 2})
    report = build_reconciliation_report(
        [kes, usd], organization_id=9, period_start="2026-11-01", period_end="2026-11-30"
    )
    totals = report["summary"]["totals_by_currency"]
    assert totals["KES"]["source_total"] == "125.00"
    assert totals["USD"]["source_total"] == "10.00"
