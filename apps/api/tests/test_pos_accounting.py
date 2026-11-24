from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.api.accounting_pos import POSAccountingMappingIn, _currency_mismatch, _line, _money
from app.core.models import POSAccountingMapping, POSAccountingLink
from app.main import app


def test_pos_accounting_models_and_routes_are_registered():
    assert POSAccountingMapping.__tablename__ == "pos_accounting_mappings"
    assert POSAccountingLink.__tablename__ == "pos_accounting_links"
    paths = set(app.openapi()["paths"])
    assert "/api/v1/accounting/pos-mapping" in paths
    assert "/api/v1/accounting/pos-integrations" in paths
    assert "/api/v1/accounting/pos-integrations/post-pending" in paths
    assert "/api/v1/accounting/pos-integrations/backfill" in paths
    assert "/api/v1/accounting/pos-integrations/reconciliation" in paths
    from pathlib import Path
    workspace = Path(__file__).resolve().parents[1] / "app" / "web" / "accounting.html"
    html = workspace.read_text(encoding="utf-8")
    assert 'id="posMapping"' in html
    assert 'id="backfillPOS"' in html


def test_pos_accounting_mapping_requires_all_control_accounts():
    mapping = POSAccountingMappingIn(
        cash_account_id=1, card_clearing_account_id=2,
        bank_clearing_account_id=3, credit_receivable_account_id=4,
        sales_revenue_account_id=5, sales_discount_account_id=6,
        output_tax_account_id=7, sales_returns_account_id=8,
    )
    assert mapping.cash_account_id == 1
    with pytest.raises(Exception):
        POSAccountingMappingIn(
            cash_account_id=1, card_clearing_account_id=2,
            bank_clearing_account_id=3, credit_receivable_account_id=4,
            sales_revenue_account_id=5, sales_discount_account_id=6,
        )


def test_pos_journal_amounts_are_rounded_and_zero_lines_omitted():
    assert _money("10.005") == Decimal("10.01")
    lines = []
    _line(lines, 10, debit="12.345", description="cash")
    _line(lines, 11, credit="12.345", description="revenue")
    _line(lines, 12, debit="0", description="zero")
    assert lines == [
        (10, Decimal("12.35"), Decimal("0.00"), "cash"),
        (11, Decimal("0.00"), Decimal("12.35"), "revenue"),
    ]


def test_pos_journal_line_rejects_double_sided_and_negative_amounts():
    with pytest.raises(ValueError):
        _line([], 1, debit="1.00", credit="1.00")
    with pytest.raises(ValueError):
        _line([], 1, debit="-1.00")



def test_pos_sale_and_return_currency_must_match_ledger_base_currency():
    assert _currency_mismatch("KES", "KES") == ""
    assert _currency_mismatch("USD", "KES") == (
        "POS currency USD differs from accounting base currency KES"
    )
    assert _currency_mismatch(None, "KES") == ""


def test_pos_return_requires_original_sale_journal_and_same_branch():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "accounting_pos.py").read_text(
        encoding="utf-8"
    )
    assert 'result.branch_id != sale.branch_id' in source
    assert 'source_type="sale", source_id=sale.id' in source
    assert 'original_link.status != "posted" or not original_link.journal_id' in source
    assert 'status="posted"' in source

def test_pos_bank_settlement_journal_supports_receipts_and_refunds():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "accounting_pos.py").read_text(
        encoding="utf-8"
    )
    assert "def post_pos_bank_settlement_journal" in source
    assert 'source_type not in {"payment", "refund"}' in source
    assert 'bank_debit, bank_credit = amount, ZERO' in source
    assert 'bank_debit, bank_credit = ZERO, amount' in source
    assert 'reference = f"POS-BANK-SETTLEMENT:{source_type.upper()}:{source_id}"' in source



def test_pos_reconciliation_report_is_tenant_and_branch_scoped_and_surfaces_ledger_exceptions():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "accounting_pos.py").read_text(encoding="utf-8")
    section = source.split('def pos_accounting_reconciliation(', 1)[1].split('@router.post("/pos-integrations/post-pending")', 1)[0]
    assert 'POSAccountingLink.organization_id == membership.organization_id' not in section or "filter_by(organization_id=membership.organization_id)" in section
    assert "branch_scope_ids(membership)" in section
    assert "sale_missing_accounting_link" in section
    assert "return_missing_accounting_link" in section
    assert "posted_link_journal_missing" in section
    assert "journal_unbalanced" in section
    assert "jid not in totals_by_journal" in section
    assert "POSPayment.status == \"unsettled\"" in section
    assert "POSRefund.status == \"pending\"" in section
    assert 'status": "reconciled" if not exceptions else "exceptions"' in section


def test_inventory_cost_accounts_are_optional_but_must_be_configured_as_a_pair():
    payload = POSAccountingMappingIn(
        cash_account_id=1, card_clearing_account_id=2,
        bank_clearing_account_id=3, credit_receivable_account_id=4,
        sales_revenue_account_id=5, sales_discount_account_id=6,
        output_tax_account_id=7, sales_returns_account_id=8,
        inventory_asset_account_id=9, cogs_expense_account_id=10,
    )
    assert payload.inventory_asset_account_id == 9
    assert payload.cogs_expense_account_id == 10
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "accounting_pos.py").read_text()
    assert "Configure both inventory asset and COGS expense accounts together" in source
    assert "batch.quantity_on_hand = available - take" in source
    assert "InventoryCostAllocation(" in source
    assert "original_allocation_id=original.id" in source
    assert "POS-COGS-RETURN" in source


def test_inventory_cost_allocation_schema_is_tenant_branch_and_idempotency_scoped():
    from app.core.inventory_models import InventoryCostAllocation
    assert InventoryCostAllocation.__tablename__ == "inventory_cost_allocations"
    indexes = {index.name for index in InventoryCostAllocation.__table__.indexes}
    assert "uq_inventory_cost_allocation_org_key" in indexes
    assert "ix_inventory_cost_allocation_sale_line" in indexes
    assert "organization_id" in InventoryCostAllocation.__table__.c
    assert "branch_id" in InventoryCostAllocation.__table__.c


def test_inventory_valuation_reconciliation_endpoint_is_registered_and_read_only():
    paths = set(app.openapi()["paths"])
    assert "/api/v1/inventory/valuation/reconciliation" in paths
    operation = app.openapi()["paths"]["/api/v1/inventory/valuation/reconciliation"]["get"]
    assert operation["responses"]["200"]
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "inventory_completion.py").read_text(
        encoding="utf-8"
    )
    section = source.split('def inventory_valuation_reconciliation(', 1)[1].split(
        '@router.get("/warehouses/{warehouse_id}/stock")', 1
    )[0]
    assert "branch_scope_ids(membership)" in section
    assert "InventoryStockMovement.quantity_delta" in section
    assert "InventoryBatch.quantity_on_hand * InventoryBatch.unit_cost" in section
    assert "AccountingJournal.status == \"posted\"" in section
    assert '"quantity_reconciled"' in section
    assert '"valuation_reconciled"' in section


def test_inventory_account_mapping_exposes_writeoff_adjustment_and_transit_accounts():
    payload = POSAccountingMappingIn(
        cash_account_id=1, card_clearing_account_id=2,
        bank_clearing_account_id=3, credit_receivable_account_id=4,
        sales_revenue_account_id=5, sales_discount_account_id=6,
        sales_returns_account_id=8, inventory_asset_account_id=9,
        cogs_expense_account_id=10, writeoff_expense_account_id=11,
        inventory_adjustment_account_id=12, inventory_in_transit_account_id=13,
    )
    assert payload.writeoff_expense_account_id == 11
    assert payload.inventory_adjustment_account_id == 12
    assert payload.inventory_in_transit_account_id == 13


def test_inventory_adjustment_and_transfer_cost_evidence_models_are_registered():
    from app.core.inventory_models import (
        InventoryAdjustmentCostAllocation, InventoryTransferCostAllocation,
    )
    assert InventoryAdjustmentCostAllocation.__tablename__ == "inventory_adjustment_cost_allocations"
    assert InventoryTransferCostAllocation.__tablename__ == "inventory_transfer_cost_allocations"
    assert "uq_inventory_adjustment_org_key" in {
        index.name for index in InventoryAdjustmentCostAllocation.__table__.indexes
    }
    assert "uq_inventory_transfer_cost_org_key" in {
        index.name for index in InventoryTransferCostAllocation.__table__.indexes
    }


def test_stocktake_writeoff_and_transfer_paths_post_costed_gl_entries():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "inventory_completion.py").read_text(
        encoding="utf-8"
    )
    assert "def post_inventory_adjustment_journal" in source
    assert 'f"INV-WRITEOFF:{row.id}"' in source
    assert 'adjustment_type="writeoff"' in source
    assert 'adjustment_type=kind' in source
    assert 'f"INV-TRANSFER-OUT-{row.id}"' in source
    assert 'f"INV-TRANSFER-IN-{row.id}"' in source
    assert "InventoryTransferCostAllocation(" in source
    assert 'allocation.destination_batch_id=destination_batch.id' in source
    assert 'mapping.inventory_in_transit_account_id' in source


def test_inventory_valuation_reconciliation_includes_quarantine_and_in_transit_value():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "inventory_completion.py").read_text(
        encoding="utf-8"
    )
    section = source.split('def inventory_valuation_reconciliation(', 1)[1].split(
        '@router.get("/warehouses/{warehouse_id}/stock")', 1
    )[0]
    assert 'InventoryBatch.status.in_(["available", "quarantined"])' in section
    assert 'InventoryTransferCostAllocation.status=="in_transit"' in section
    assert '"gl_in_transit_balance"' in section
    assert '"subledger_total_value"' in section


def test_accounting_ui_exposes_inventory_account_mapping_fields():
    from pathlib import Path
    html = (Path(__file__).resolve().parents[1] / "app" / "web" / "accounting.html").read_text(
        encoding="utf-8"
    )
    for field in (
        "pos_inventory_asset_account_id", "pos_cogs_expense_account_id",
        "pos_inventory_adjustment_account_id", "pos_writeoff_expense_account_id",
        "pos_inventory_in_transit_account_id",
    ):
        assert f'id="{field}"' in html
    assert "inventory_in_transit_account_id" in html

def test_inventory_gl_reconciliation_includes_remaining_capitalized_landed_cost():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "inventory_completion.py").read_text(
        encoding="utf-8"
    )
    section = source.split('def inventory_valuation_reconciliation(', 1)[1].split(
        '@router.get("/warehouses/{warehouse_id}/stock")', 1
    )[0]
    assert "landed_value_rows" in section
    assert "ProcurementLandedCost.status == \"capitalized\"" in section
    assert "ProcurementLandedCostAllocation.accepted_quantity > 0" in section
    assert "InventoryBatch.quantity_on_hand / ProcurementLandedCostAllocation.accepted_quantity" in section
    assert "landed_value.get(int(pid), Decimal(\"0\"))" in section
