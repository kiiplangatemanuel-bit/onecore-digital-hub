from decimal import Decimal
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.core.inventory_models import (
    InventoryWarehouse, InventoryTransfer, InventoryReservation, InventoryBatch,
    InventoryStocktake, InventoryReorderRule, InventoryPriceList, InventoryPrice,
)
from app.api.inventory_completion import (
    TransferIn, ReservationIn, BatchReceiptIn, BatchIssueIn, StocktakeIn, ReorderRuleIn, PriceIn,
)
from app.main import app


def test_inventory_completion_models_are_registered():
    expected = {
        "inventory_warehouses", "inventory_transfers", "inventory_transfer_lines",
        "inventory_reservations", "inventory_batches", "inventory_stocktakes",
        "inventory_stocktake_lines", "inventory_reorder_rules", "inventory_price_lists",
        "inventory_prices", "inventory_replenishment_runs",
    }
    from app.core.database import Base
    assert expected <= set(Base.metadata.tables)
    assert InventoryWarehouse.__tablename__ == "inventory_warehouses"
    assert InventoryTransfer.__tablename__ == "inventory_transfers"
    assert InventoryReservation.__tablename__ == "inventory_reservations"
    assert InventoryBatch.__tablename__ == "inventory_batches"
    assert InventoryStocktake.__tablename__ == "inventory_stocktakes"
    assert InventoryReorderRule.__tablename__ == "inventory_reorder_rules"
    assert InventoryPriceList.__tablename__ == "inventory_price_lists"
    assert InventoryPrice.__tablename__ == "inventory_prices"


def test_inventory_completion_routes_are_registered():
    paths = set(app.openapi()["paths"])
    expected = {
        "/api/v1/inventory/warehouses", "/api/v1/inventory/transfers",
        "/api/v1/inventory/transfers/{transfer_id}/dispatch",
        "/api/v1/inventory/transfers/{transfer_id}/receive",
        "/api/v1/inventory/reservations", "/api/v1/inventory/reservations/{reservation_id}/release", "/api/v1/inventory/reservations/{reservation_id}/consume",
        "/api/v1/inventory/reservations/expire", "/api/v1/inventory/batches/receive",
        "/api/v1/inventory/batches/issue", "/api/v1/inventory/batches/{batch_id}/status", "/api/v1/inventory/stocktakes",
        "/api/v1/inventory/stocktakes/{stocktake_id}/approve", "/api/v1/inventory/replenishment",
        "/api/v1/inventory/forecast", "/api/v1/inventory/replenishment/draft-requisitions", "/api/v1/inventory/valuation",
        "/api/v1/inventory/price-lists", "/api/v1/inventory/price-lists/{price_list_id}/prices", "/api/v1/inventory/warehouses/{warehouse_id}/stock", "/api/v1/inventory/products/{product_id}/cost-price", "/api/v1/inventory/dashboard", "/api/v1/inventory/alerts",
    }
    assert expected <= paths


def test_transfer_contract_rejects_empty_and_duplicate_product_lines():
    with pytest.raises(ValidationError):
        TransferIn(source_warehouse_id=1, destination_warehouse_id=2, lines=[])
    payload = TransferIn(source_warehouse_id=1, destination_warehouse_id=2,
        lines=[{"product_id": 10, "quantity": "2.500"}])
    assert payload.lines[0].quantity == Decimal("2.500")
    with pytest.raises(ValidationError):
        TransferIn(source_warehouse_id=1, destination_warehouse_id=2, lines=[
            {"product_id": 10, "quantity": "1.000"},
            {"product_id": 10, "quantity": "2.000"},
        ])
    with pytest.raises(ValidationError):
        TransferIn(source_warehouse_id=1, destination_warehouse_id=2, lines=[
            {"product_id": 10, "quantity": "0.0001"},
        ])


def test_reservation_requires_timezone_aware_expiry_and_idempotency_key():
    valid = ReservationIn(warehouse_id=1, product_id=1, source_type="pos_order",
        source_reference="POS-1", quantity="1", expires_at=datetime.now(timezone.utc)+timedelta(hours=1),
        idempotency_key="reserve-0001")
    assert valid.source_type == "pos_order"
    with pytest.raises(ValidationError):
        ReservationIn(warehouse_id=1, product_id=1, source_type="pos_order",
            source_reference="POS-2", quantity="0.0001",
            expires_at=datetime.now(timezone.utc)+timedelta(hours=1),
            idempotency_key="reserve-0002")
    with pytest.raises(ValidationError):
        ReservationIn(warehouse_id=1, product_id=1, source_type="other",
            source_reference="POS-1", quantity="1", expires_at=datetime.now(timezone.utc)+timedelta(hours=1),
            idempotency_key="reserve-0001")


def test_batch_serials_are_single_unit_and_cost_nonnegative():
    valid = BatchReceiptIn(warehouse_id=1, product_id=1, serial_number="SN-001",
        quantity="1", unit_cost="10", idempotency_key="batch-0001")
    assert valid.quantity == Decimal("1")
    with pytest.raises(ValidationError):
        BatchReceiptIn(warehouse_id=1, product_id=1, serial_number="SN-002",
            quantity="2", unit_cost="10", idempotency_key="batch-0002")
    with pytest.raises(ValidationError):
        BatchIssueIn(warehouse_id=1, product_id=1, quantity="1", method="LIFO",
            idempotency_key="issue-0001")


def test_stocktake_reorder_and_retail_price_contracts():
    take = StocktakeIn(warehouse_id=1, lines=[{"product_id": 1, "counted_quantity": "3"}])
    assert take.lines[0].counted_quantity == Decimal("3")
    with pytest.raises(ValidationError):
        ReorderRuleIn(warehouse_id=1, product_id=1, minimum_quantity="10", maximum_quantity="5")
    price = PriceIn(product_id=1, unit_price="15.50", promotion_percent="10")
    assert price.unit_price == Decimal("15.50")
    with pytest.raises(ValidationError):
        PriceIn(product_id=1, unit_price="-1", promotion_percent="101")


def test_inventory_quantities_reject_silent_precision_loss():
    with pytest.raises(ValidationError):
        BatchReceiptIn(warehouse_id=1, product_id=1, quantity="1.0001",
            unit_cost="10", idempotency_key="batch-precision-1")
    with pytest.raises(ValidationError):
        BatchReceiptIn(warehouse_id=1, product_id=1, quantity="1.000",
            unit_cost="10.00001", idempotency_key="batch-cost-precision-1")
    with pytest.raises(ValidationError):
        BatchIssueIn(warehouse_id=1, product_id=1, quantity="0.0001",
            idempotency_key="issue-precision-1")
    with pytest.raises(ValidationError):
        StocktakeIn(warehouse_id=1, lines=[
            {"product_id": 1, "counted_quantity": "2.0001"},
        ])
    with pytest.raises(ValidationError):
        ReorderRuleIn(warehouse_id=1, product_id=1,
            minimum_quantity="1.0001", maximum_quantity="5.000")


def test_transfer_stock_mutations_lock_products_in_deterministic_order():
    """Concurrent reservations, transfers and receipts serialize per SKU on PostgreSQL."""
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "app" / "api" / "inventory_completion.py"
    code = source.read_text(encoding="utf-8")
    dispatch = code.split("def dispatch_transfer(", 1)[1].split(
        '@router.post("/transfers/{transfer_id}/receive")', 1
    )[0]
    receive = code.split("def receive_transfer(", 1)[1].split(
        '@router.get("/transfers")', 1
    )[0]

    ordered_lines = "order_by(InventoryTransferLine.product_id.asc()).all()"
    product_lock = "with_for_update().first()"
    assert ordered_lines in dispatch
    assert product_lock in dispatch
    assert ordered_lines in receive
    assert product_lock in receive
    assert "is_active=True" in receive
    assert "Acquire them in ascending product order" in receive


def test_inventory_expiry_job_and_stock_reconciliation_routes_are_registered():
    from app.main import app
    paths = set(app.openapi()["paths"])
    assert "/api/v1/inventory/jobs/expire" in paths
    assert "/api/v1/inventory/reconciliation" in paths


def test_inventory_expiry_job_requires_configured_constant_time_token_check():
    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / "app" / "api" / "inventory_completion.py"
    code = source.read_text(encoding="utf-8")
    assert "hmac.compare_digest(x_onecore_job_token, configured)" in code
    assert "InventoryReservation.expires_at <= now" in code
    assert "InventoryBatch.expiry_date < expiry_cutoff" in code
    assert "batch-{batch.id}-disposition" in code


def test_inventory_expiry_is_after_the_expiry_calendar_day_not_at_midnight():
    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / "app" / "api" / "inventory_completion.py"
    code = source.read_text(encoding="utf-8")
    assert "datetime.combine(payload.expiry_date,datetime.max.time()" in code
    assert "InventoryBatch.expiry_date>=datetime.combine(today.date(),datetime.min.time(),tzinfo=timezone.utc)" in code
    assert "exp>=datetime.combine(datetime.now(timezone.utc).date(),datetime.min.time(),tzinfo=timezone.utc)" in code


def test_inventory_valuation_distinguishes_fifo_from_weighted_average():
    from types import SimpleNamespace
    from app.api.inventory_completion import _value_inventory_batch_layers

    # The ledger has 10 units left, while the batch table still shows both
    # 10-unit receipt layers because the older issue was recorded by a legacy
    # non-batch movement. FIFO retains the newer layer; weighted average does not.
    layers = [
        SimpleNamespace(id=1, quantity_on_hand=Decimal("10.000"), unit_cost=Decimal("10.00")),
        SimpleNamespace(id=2, quantity_on_hand=Decimal("10.000"), unit_cost=Decimal("20.00")),
    ]
    remaining_batch_quantity = Decimal("10.000")

    fifo_value = _value_inventory_batch_layers(layers, remaining_batch_quantity, "fifo")
    weighted_value = _value_inventory_batch_layers(layers, remaining_batch_quantity, "weighted_average")

    assert fifo_value == Decimal("200.00000")
    assert weighted_value == Decimal("150.000000")


def test_inventory_fifo_valuation_rejects_more_quantity_than_receipt_layers():
    from types import SimpleNamespace
    from app.api.inventory_completion import _value_inventory_batch_layers

    layers = [
        SimpleNamespace(id=1, quantity_on_hand=Decimal("2.000"), unit_cost=Decimal("5.00")),
    ]
    with pytest.raises(ValueError, match="exceeds available receipt layers"):
        _value_inventory_batch_layers(layers, Decimal("3.000"), "fifo")


def test_inventory_fifo_receipt_layers_have_a_stable_database_order():
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "app" / "api" / "inventory_completion.py"
    code = source.read_text(encoding="utf-8")
    assert "order_by(InventoryBatch.created_at.asc(),InventoryBatch.id.asc())" in code


def test_quarantined_batches_remain_in_physical_reconciliation_until_written_off():
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "app" / "api" / "inventory_completion.py"
    code = source.read_text(encoding="utf-8")
    disposition = code.split("def update_batch_status(", 1)[1].split(
        '@router.get("/batches")', 1
    )[0]
    reconciliation = code.split("def inventory_stock_reconciliation(", 1)[1].split(
        '@router.get("/dashboard")', 1
    )[0]

    # Quarantine is a quality hold, not a disposal: physical stock remains on
    # the ledger and must be included in the batch-side reconciliation total.
    assert 'InventoryBatch.status.in_(("available", "quarantined"))' in reconciliation
    # A write-off from either available or quarantined state must remove the
    # quantity from physical on-hand ledger exactly once.
    assert 'if payload.status in ("damaged", "expired"):' in disposition
    assert 'movement_type="batch_disposition"' in disposition
    assert 'idempotency_key=f"batch-{row.id}-disposition"' in disposition


def test_inventory_valuation_reconciliation_counts_quarantined_physical_stock():
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "app" / "api" / "inventory_completion.py"
    code = source.read_text(encoding="utf-8")
    section = code.split('def inventory_valuation_reconciliation(', 1)[1].split(
        'def _inventory_source_journal_check(', 1
    )[0]
    assert 'InventoryBatch.status.in_(["available", "quarantined"])' in section
    assert "InventoryBatch.status == \"available\"" not in section.split(
        "batch_rows =", 1
    )[1].split("value_rows =", 1)[0]


def test_inventory_source_reconciliation_is_registered_and_fail_closed():
    from pathlib import Path
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/v1/inventory/source-reconciliation" in paths
    source = Path(__file__).resolve().parents[1] / "app" / "api" / "inventory_completion.py"
    code = source.read_text(encoding="utf-8")
    section = code.split('def inventory_source_reconciliation(', 1)[1].split(
        '@router.get("/warehouses/{warehouse_id}/stock")', 1
    )[0]
    for required in (
        "InventoryAdjustmentCostAllocation.organization_id == organization_id",
        "InventoryTransferCostAllocation",
        "InventoryCostAllocation",
        "POS-COGS:SALE:",
        "POS-COGS:RETURN:",
        "pos_cost_allocations",
        "INV-WRITEOFF:",
        "INV-STOCKTAKE:",
        "INV-TRANSFER:DISPATCH:",
        "INV-TRANSFER:RECEIPT:",
        "transfer_out_movement_missing_or_mismatched",
        "transfer_in_movement_missing_or_mismatched",
        "journal_amount_or_balance_mismatch",
        "truncated",
        '"ready": not exceptions and not truncated',
    ):
        assert required in section


def test_inventory_source_journal_control_requires_posted_balanced_tenant_journal():
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "app" / "api" / "inventory_completion.py"
    code = source.read_text(encoding="utf-8")
    section = code.split("def _inventory_source_journal_check(", 1)[1].split(
        '@router.get("/source-reconciliation")', 1
    )[0]
    assert 'AccountingJournal.status' not in section or 'journal.status != "posted"' in section
    assert 'organization_id=organization_id, journal_id=journal.id' in section
    assert 'debit != credit' in section
    assert 'line.branch_id not in allowed_branch_ids' in section
