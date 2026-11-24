from decimal import Decimal
from types import SimpleNamespace

from app.services.accounting_reconciliation import evaluate_source_journal, validate_bank_allocation


def line(account_id, debit="0.00", credit="0.00"):
    return SimpleNamespace(account_id=account_id, debit=Decimal(debit), credit=Decimal(credit), branch_id=None)


def journal(status="posted", journal_id=91):
    return SimpleNamespace(id=journal_id, status=status)


def test_source_journal_reconciles_amount_and_control_account():
    result = evaluate_source_journal(
        source_type="receivable_invoice", source_id=12,
        expected_amount=Decimal("115.00"), journal=journal(),
        journal_lines=[line(1100, "115.00"), line(4000, credit="100.00"), line(2100, credit="15.00")],
        control_account_id=1100, expected_control_movement=Decimal("115.00"),
    )
    assert result["status"] == "reconciled"
    assert result["journal_amount_variance"] == "0.00"
    assert result["control_variance"] == "0.00"


def test_source_journal_reports_unbalanced_and_control_variance():
    result = evaluate_source_journal(
        source_type="receivable_invoice", source_id=13,
        expected_amount=Decimal("115.00"), journal=journal(),
        journal_lines=[line(1100, "110.00"), line(4000, credit="100.00")],
        control_account_id=1100, expected_control_movement=Decimal("115.00"),
    )
    assert result["status"] == "variance"
    assert "journal_unbalanced" in result["exceptions"]
    assert "source_amount_does_not_match_journal" in result["exceptions"]
    assert "control_account_movement_mismatch" in result["exceptions"]


def test_source_journal_fails_closed_when_missing_or_unposted():
    missing = evaluate_source_journal(
        source_type="payment", source_id=7, expected_amount=Decimal("10.00"),
        journal=None, journal_lines=[],
    )
    draft = evaluate_source_journal(
        source_type="payment", source_id=7, expected_amount=Decimal("10.00"),
        journal=journal("draft"), journal_lines=[],
    )
    assert missing["status"] == "missing_journal"
    assert draft["status"] == "journal_not_posted"


def test_source_journal_checks_cash_and_control_accounts_separately():
    result = evaluate_source_journal(
        source_type="invoice_payment", source_id=22,
        expected_amount=Decimal("40.00"), journal=journal(),
        journal_lines=[line(1000, "40.00"), line(1100, credit="40.00")],
        control_account_id=1100, expected_control_movement=Decimal("-40.00"),
        cash_account_id=1000, expected_cash_movement=Decimal("40.00"),
    )
    assert result["status"] == "reconciled"
    assert result["cash_variance"] == "0.00"
    assert result["control_variance"] == "0.00"


def test_bank_allocation_supports_one_statement_line_split_across_journal_lines():
    first = validate_bank_allocation(
        amount=Decimal("60.00"), statement_amount=Decimal("100.00"),
        statement_allocated=Decimal("0.00"), journal_movement=Decimal("60.00"),
        journal_allocated=Decimal("0.00"),
    )
    second = validate_bank_allocation(
        amount=Decimal("40.00"), statement_amount=Decimal("100.00"),
        statement_allocated=Decimal("60.00"), journal_movement=Decimal("40.00"),
        journal_allocated=Decimal("0.00"),
    )
    assert first["statement_line_remaining"] == Decimal("40.00")
    assert second["statement_line_remaining"] == Decimal("0.00")
    assert second["journal_line_remaining"] == Decimal("0.00")


def test_bank_allocation_supports_one_journal_line_split_across_statement_lines():
    first = validate_bank_allocation(
        amount=Decimal("35.00"), statement_amount=Decimal("35.00"),
        statement_allocated=Decimal("0.00"), journal_movement=Decimal("100.00"),
        journal_allocated=Decimal("0.00"),
    )
    second = validate_bank_allocation(
        amount=Decimal("65.00"), statement_amount=Decimal("65.00"),
        statement_allocated=Decimal("0.00"), journal_movement=Decimal("100.00"),
        journal_allocated=first["journal_line_allocated"],
    )
    assert first["journal_line_remaining"] == Decimal("65.00")
    assert second["journal_line_remaining"] == Decimal("0.00")


def test_bank_allocation_rejects_wrong_sign_and_overallocation():
    import pytest
    with pytest.raises(ValueError, match="allocation_sign_mismatch"):
        validate_bank_allocation(
            amount=Decimal("-5.00"), statement_amount=Decimal("10.00"),
            statement_allocated=Decimal("0.00"), journal_movement=Decimal("10.00"),
            journal_allocated=Decimal("0.00"),
        )
    with pytest.raises(ValueError, match="statement_line_overallocated"):
        validate_bank_allocation(
            amount=Decimal("11.00"), statement_amount=Decimal("10.00"),
            statement_allocated=Decimal("0.00"), journal_movement=Decimal("20.00"),
            journal_allocated=Decimal("0.00"),
        )
    with pytest.raises(ValueError, match="journal_line_overallocated"):
        validate_bank_allocation(
            amount=Decimal("11.00"), statement_amount=Decimal("20.00"),
            statement_allocated=Decimal("0.00"), journal_movement=Decimal("10.00"),
            journal_allocated=Decimal("0.00"),
        )


def test_bank_allocation_supports_signed_bank_outflows():
    result = validate_bank_allocation(
        amount=Decimal("-25.00"), statement_amount=Decimal("-25.00"),
        statement_allocated=Decimal("0.00"), journal_movement=Decimal("-25.00"),
        journal_allocated=Decimal("0.00"),
    )
    assert result["statement_line_remaining"] == Decimal("0.00")
    assert result["journal_line_remaining"] == Decimal("0.00")


def test_bank_allocation_can_append_a_second_partial_allocation_to_same_pair():
    first = validate_bank_allocation(
        amount=Decimal("30.00"), statement_amount=Decimal("100.00"),
        statement_allocated=Decimal("0.00"), journal_movement=Decimal("100.00"),
        journal_allocated=Decimal("0.00"),
    )
    second = validate_bank_allocation(
        amount=Decimal("20.00"), statement_amount=Decimal("100.00"),
        statement_allocated=first["statement_line_allocated"],
        journal_movement=Decimal("100.00"), journal_allocated=first["journal_line_allocated"],
    )
    assert second["statement_line_allocated"] == Decimal("50.00")
    assert second["journal_line_allocated"] == Decimal("50.00")


def test_source_journal_rejects_wrong_branch_even_for_unassigned_source():
    result = evaluate_source_journal(
        source_type="receivable_invoice", source_id=14,
        expected_amount=Decimal("10.00"),
        journal=SimpleNamespace(id=92, status="posted", branch_id="branch-2"),
        journal_lines=[line(1100, "10.00"), line(4000, credit="10.00")],
        expected_branch_id=None,
    )
    assert result["status"] == "variance"
    assert "journal_branch_mismatch" in result["exceptions"]


def test_source_payment_journal_can_cover_multiple_payment_sources():
    result = evaluate_source_journal(
        source_type="invoice_payment", source_id=23,
        expected_amount=Decimal("40.00"), expected_journal_total=Decimal("100.00"),
        journal=journal(), journal_lines=[line(1000, "100.00"), line(1100, credit="100.00")],
        control_account_id=1100, expected_control_movement=Decimal("-100.00"),
        cash_account_id=1000, expected_cash_movement=Decimal("100.00"),
    )
    assert result["source_amount"] == "40.00"
    assert result["journal_amount_expected"] == "100.00"
    assert result["journal_amount_variance"] == "0.00"
    assert result["status"] == "reconciled"


def test_bank_allocation_rejects_corrupt_opposite_signed_existing_totals():
    with pytest.raises(ValueError, match="statement_line_overallocated"):
        validate_bank_allocation(
            amount=Decimal("5.00"), statement_amount=Decimal("100.00"),
            statement_allocated=Decimal("120.00"), journal_movement=Decimal("100.00"),
            journal_allocated=Decimal("0.00"),
        )
    with pytest.raises(ValueError, match="journal_line_overallocated"):
        validate_bank_allocation(
            amount=Decimal("5.00"), statement_amount=Decimal("100.00"),
            statement_allocated=Decimal("0.00"), journal_movement=Decimal("100.00"),
            journal_allocated=Decimal("120.00"),
        )
