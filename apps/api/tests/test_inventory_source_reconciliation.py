from decimal import Decimal
from types import SimpleNamespace

from app.services.accounting_reconciliation import evaluate_inventory_cost_journal


def allocation(*, journal_id=10, branch_id="branch-1", quantity="2.000",
               unit_cost="12.5000", cost_amount="25.00", allocation_type="sale"):
    return SimpleNamespace(
        journal_id=journal_id,
        branch_id=branch_id,
        quantity=Decimal(quantity),
        unit_cost=Decimal(unit_cost),
        cost_amount=Decimal(cost_amount),
        allocation_type=allocation_type,
    )


def journal(*, journal_id=10, branch_id="branch-1", status="posted"):
    return SimpleNamespace(id=journal_id, branch_id=branch_id, status=status)


def line(account_id, debit, credit, branch_id="branch-1"):
    return SimpleNamespace(
        account_id=account_id,
        debit=Decimal(debit),
        credit=Decimal(credit),
        branch_id=branch_id,
    )


def test_inventory_sale_cost_allocations_reconcile_to_cogs_and_inventory_relief():
    result = evaluate_inventory_cost_journal(
        source_type="sale",
        source_id=44,
        expected_quantity=Decimal("2.000"),
        allocations=[allocation()],
        journal=journal(),
        journal_lines=[line(501, "25.00", "0.00"), line(601, "0.00", "25.00")],
        expected_branch_id="branch-1",
        inventory_asset_account_id=601,
        cogs_expense_account_id=501,
    )

    assert result["status"] == "reconciled"
    assert result["allocated_quantity"] == "2.000"
    assert result["allocation_cost"] == "25.00"
    assert result["debits"] == result["credits"] == "25.00"


def test_inventory_return_reverses_original_cost_to_the_opposite_accounts():
    result = evaluate_inventory_cost_journal(
        source_type="return",
        source_id=45,
        expected_quantity=Decimal("2.000"),
        allocations=[allocation(allocation_type="return")],
        journal=journal(),
        journal_lines=[line(601, "25.00", "0.00"), line(501, "0.00", "25.00")],
        expected_branch_id="branch-1",
        inventory_asset_account_id=601,
        cogs_expense_account_id=501,
    )

    assert result["status"] == "reconciled"


def test_inventory_cost_reconciliation_detects_one_cent_journal_variance():
    result = evaluate_inventory_cost_journal(
        source_type="sale",
        source_id=46,
        expected_quantity=Decimal("2.000"),
        allocations=[allocation()],
        journal=journal(),
        journal_lines=[line(501, "24.99", "0.00"), line(601, "0.00", "24.99")],
        expected_branch_id="branch-1",
        inventory_asset_account_id=601,
        cogs_expense_account_id=501,
    )

    assert result["status"] == "variance"
    assert "inventory_cost_journal_total_differs_from_allocations" in result["exceptions"]


def test_inventory_cost_reconciliation_rejects_missing_quantity_and_wrong_branch():
    result = evaluate_inventory_cost_journal(
        source_type="sale",
        source_id=47,
        expected_quantity=Decimal("3.000"),
        allocations=[allocation(branch_id="branch-2")],
        journal=journal(),
        journal_lines=[line(501, "25.00", "0.00"), line(601, "0.00", "25.00")],
        expected_branch_id="branch-1",
        inventory_asset_account_id=601,
        cogs_expense_account_id=501,
    )

    assert result["status"] == "variance"
    assert "inventory_cost_allocation_quantity_mismatch" in result["exceptions"]
    assert "inventory_cost_allocation_branch_mismatch" in result["exceptions"]
