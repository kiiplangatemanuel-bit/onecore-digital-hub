from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.procurement_workflow_models import (
    ProcurementSettlement, ProcurementSettlementAllocation, ProcurementApprovalDelegation,
    ProcurementSupplierPortalToken, ProcurementInvoiceDiscrepancy,
    ProcurementSupplierStatement, ProcurementSupplierStatementLine, ProcurementPurchaseOrderAmendment, ProcurementDeliveryMilestone,
    ProcurementLandedCost, ProcurementLandedCostAllocation,
)
from app.main import app


def test_procurement_workflow_tables_are_registered():
    assert ProcurementSettlement.__tablename__ == "procurement_settlements"
    assert ProcurementSettlementAllocation.__tablename__ == "procurement_settlement_allocations"
    assert ProcurementApprovalDelegation.__tablename__ == "procurement_approval_delegations"
    assert ProcurementSupplierPortalToken.__tablename__ == "procurement_supplier_portal_tokens"
    assert ProcurementInvoiceDiscrepancy.__tablename__ == "procurement_invoice_discrepancies"
    assert ProcurementSupplierStatement.__tablename__ == "procurement_supplier_statements"
    assert ProcurementSupplierStatementLine.__tablename__ == "procurement_supplier_statement_lines"
    assert ProcurementPurchaseOrderAmendment.__tablename__ == "procurement_purchase_order_amendments"
    assert ProcurementLandedCost.__tablename__ == "procurement_landed_costs"
    assert ProcurementLandedCostAllocation.__tablename__ == "procurement_landed_cost_allocations"


def test_procurement_workflow_routes_are_registered():
    paths = set(app.openapi()["paths"])
    expected = {
        "/api/v1/procurement/supplier-settlements",
        "/api/v1/procurement/supplier-settlements/{settlement_id}/verify",
        "/api/v1/procurement/supplier-settlements/{settlement_id}/bank-evidence",
        "/api/v1/procurement/supplier-settlements/{settlement_id}/remittance",
        "/api/v1/procurement/supplier-settlements/callbacks/b2c/result/{token}",
        "/api/v1/procurement/supplier-settlements/callbacks/b2c/timeout/{token}",
        "/api/v1/procurement/approval-delegations",
        "/api/v1/procurement/orders/{order_id}/approve-as-delegate",
        "/api/v1/procurement/orders/{order_id}/escalate-approval",
        "/api/v1/procurement/supplier-portal/tokens",
        "/api/v1/procurement/supplier-portal/rfqs",
        "/api/v1/procurement/supplier-portal/rfqs/{rfq_id}/quotes",
        "/api/v1/procurement/supplier-portal/purchase-orders",
        "/api/v1/procurement/supplier-portal/invoices",
        "/api/v1/procurement/supplier-portal/delivery-updates",
        "/api/v1/procurement/supplier-statements",
        "/api/v1/procurement/supplier-statements/{statement_id}/lines/{line_id}/match",
        "/api/v1/procurement/supplier-statements/{statement_id}/reconcile",
        "/api/v1/procurement/supplier-invoices/{supplier_invoice_id}/integrate-to-ap",
        "/api/v1/procurement/supplier-returns/{return_id}/post-credit-note",
        "/api/v1/procurement/invoice-discrepancies/{discrepancy_id}/resolve",
        "/api/v1/procurement/invoice-discrepancies/{discrepancy_id}/auto-resolve",
        "/api/v1/procurement/accounting-reconciliation",
        "/api/v1/procurement/goods-receipts/{receipt_id}/landed-costs",
        "/api/v1/procurement/landed-costs",
        "/api/v1/procurement/landed-costs/{landed_cost_id}/capitalize",
        "/api/v1/procurement/orders/{order_id}/amendments",
        "/api/v1/procurement/purchase-order-amendments",
        "/api/v1/procurement/purchase-order-amendments/{amendment_id}/approve",
        "/api/v1/procurement/orders/{order_id}/amendments/{amendment_id}/approve",
        "/api/v1/procurement/supplier-portal/purchase-orders/{order_id}/amendments",
        "/api/v1/procurement/supplier-portal/purchase-orders/{order_id}/amendments/{amendment_id}/respond",
        "/api/v1/procurement/orders/{order_id}/delivery-milestones",
        "/api/v1/procurement/delivery-milestones",
        "/api/v1/procurement/supplier-portal/purchase-orders/{order_id}/delivery-milestones",
        "/api/v1/procurement/supplier-portal/purchase-orders/{order_id}/delivery-milestones/{milestone_id}/respond",
        "/api/v1/procurement/delivery-milestones/{milestone_id}/confirm-receipt",
        "/api/v1/procurement/supplier-performance/delivery-analytics",
        "/api/v1/procurement/supplier-performance/delivery-analytics.csv",
    }
    assert expected <= paths


def test_settlement_contract_rejects_duplicate_invoice_allocations():
    from app.api.procurement_workflows import SettlementCreateIn
    valid = SettlementCreateIn(
        supplier_id=1, payment_account_id=2, payment_date="2026-11-08",
        provider="manual", reference="PAY-001", idempotency_key="settlement-001",
        allocations=[{"invoice_id": 3, "amount": "100.00"}],
    )
    assert valid.allocations[0].amount == Decimal("100.00")
    with pytest.raises(ValidationError):
        SettlementCreateIn(
            supplier_id=1, payment_account_id=2, payment_date="2026-11-08",
            provider="manual", reference="PAY-001", idempotency_key="settlement-002",
            allocations=[{"invoice_id": 3, "amount": "40.00"},
                         {"invoice_id": 3, "amount": "60.00"}],
        )


def test_supplier_statement_match_requires_exactly_one_target():
    from app.api.procurement_workflows import StatementMatchIn
    assert StatementMatchIn(invoice_id=1).invoice_id == 1
    assert StatementMatchIn(payment_id=1).payment_id == 1
    assert StatementMatchIn(settlement_id=1).settlement_id == 1
    with pytest.raises(ValidationError):
        StatementMatchIn(invoice_id=1, payment_id=2)
    with pytest.raises(ValidationError):
        StatementMatchIn(invoice_id=1, settlement_id=2)
    with pytest.raises(ValidationError):
        StatementMatchIn()


def test_supplier_portal_quote_requires_unique_complete_line_ids():
    from app.api.procurement_workflows import SupplierPortalQuoteIn
    quote = SupplierPortalQuoteIn(
        currency="KES", delivery_days=3,
        lines=[{"rfq_line_id": 1, "unit_price": "10.00"},
               {"rfq_line_id": 2, "unit_price": "20.00"}],
    )
    assert len(quote.lines) == 2
    with pytest.raises(ValidationError):
        SupplierPortalQuoteIn(
            currency="KES", delivery_days=3,
            lines=[{"rfq_line_id": 1, "unit_price": "10.00"},
                   {"rfq_line_id": 1, "unit_price": "11.00"}],
        )


def test_procurement_workflow_migration_is_reversible_and_chained():
    from pathlib import Path
    migration = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0033_procurement_workflows.py"
    source = migration.read_text(encoding="utf-8")
    assert 'revision = "0033_procurement_workflows"' in source
    assert 'down_revision = "0032_crm_forecast_attribution"' in source
    assert 'def upgrade():' in source and 'def downgrade():' in source
    for table in (
        "procurement_settlements", "procurement_settlement_allocations",
        "procurement_approval_delegations", "procurement_supplier_portal_tokens",
        "procurement_invoice_discrepancies", "procurement_supplier_statements",
        "procurement_supplier_statement_lines",
    ):
        assert f'"{table}"' in source


def _procurement_callback_session():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.core.models import MpesaPaymentIntent, MpesaRefundIntent
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        ProcurementSettlement.__table__, MpesaPaymentIntent.__table__, MpesaRefundIntent.__table__,
    ])
    return sessionmaker(bind=engine)()


def test_supplier_b2c_callback_confirms_exact_amount_and_receipt_before_posting():
    import hashlib
    from app.api.procurement_workflows import _supplier_b2c_callback
    db = _procurement_callback_session()
    token = "supplier-b2c-test-token"
    row = ProcurementSettlement(
        id=1, organization_id=1, supplier_id=10, payment_account_id=20,
        amount=Decimal("125.00"), currency="KES", provider="mpesa",
        provider_phone_number="254712345678",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending_provider", payment_date=__import__("datetime").datetime(2026, 11, 8),
        idempotency_key="supplier-payment-0001", created_by=1,
    )
    db.add(row)
    db.commit()
    body = {"Result": {
        "ConversationID": "AG_SUPPLIER_1", "OriginatorConversationID": "OR_SUPPLIER_1",
        "ResultCode": 0, "ResultDesc": "Success",
        "ResultParameters": {"ResultParameter": [
            {"Key": "TransactionReceipt", "Value": "QABSUPPLIER001"},
            {"Key": "TransactionAmount", "Value": 125},
        ]},
    }}
    assert _supplier_b2c_callback(db, token, body) is True
    db.refresh(row)
    assert row.status == "provider_confirmed"
    assert row.provider_reference == "QABSUPPLIER001"
    # Provider confirmation is not yet AP settlement: a manager must post it.
    assert row.journal_id is None
    assert _supplier_b2c_callback(db, token, body) is True
    assert row.status == "provider_confirmed"
    db.close()


def test_supplier_b2c_callback_rejects_amount_mismatch_and_duplicate_receipt():
    import hashlib
    from app.api.procurement_workflows import _supplier_b2c_callback
    db = _procurement_callback_session()
    token = "supplier-b2c-duplicate-token"
    duplicate = ProcurementSettlement(
        id=1, organization_id=1, supplier_id=10, payment_account_id=20,
        amount=Decimal("100.00"), currency="KES", provider="mpesa",
        provider_reference="QABUSED", status="failed",
        payment_date=__import__("datetime").datetime(2026, 11, 8),
        idempotency_key="supplier-payment-duplicate", created_by=1,
    )
    row = ProcurementSettlement(
        id=2, organization_id=1, supplier_id=10, payment_account_id=20,
        amount=Decimal("125.00"), currency="KES", provider="mpesa",
        provider_phone_number="254712345678",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending_provider", payment_date=__import__("datetime").datetime(2026, 11, 8),
        idempotency_key="supplier-payment-0002", created_by=1,
    )
    db.add_all([duplicate, row])
    db.commit()
    mismatch = {"Result": {
        "ConversationID": "AG_SUPPLIER_2", "ResultCode": 0,
        "ResultParameters": {"ResultParameter": [
            {"Key": "TransactionReceipt", "Value": "QABUSED"},
            {"Key": "TransactionAmount", "Value": 125},
        ]},
    }}
    assert _supplier_b2c_callback(db, token, mismatch) is True
    db.refresh(row)
    assert row.status == "exception"
    assert row.provider_reference == ""
    db.close()


def test_supplier_b2c_timeout_is_unknown_and_not_marked_settled():
    import hashlib
    from app.api.procurement_workflows import _supplier_b2c_callback
    db = _procurement_callback_session()
    token = "supplier-b2c-timeout-token"
    row = ProcurementSettlement(
        id=3, organization_id=1, supplier_id=10, payment_account_id=20,
        amount=Decimal("75.00"), currency="KES", provider="mpesa",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending_provider", payment_date=__import__("datetime").datetime(2026, 11, 8),
        idempotency_key="supplier-payment-0003", created_by=1,
    )
    db.add(row)
    db.commit()
    body = {"Result": {"ConversationID": "AG_TIMEOUT", "OriginatorConversationID": "OR_TIMEOUT"}}
    assert _supplier_b2c_callback(db, token, body, timeout=True) is True
    db.refresh(row)
    assert row.status == "unknown"
    assert row.journal_id is None
    db.close()


def test_supplier_b2c_callback_rejects_wrong_transaction_amount():
    import hashlib
    from datetime import datetime
    from app.api.procurement_workflows import _supplier_b2c_callback
    db = _procurement_callback_session()
    token = "supplier-b2c-wrong-amount"
    row = ProcurementSettlement(
        id=4, organization_id=1, supplier_id=10, payment_account_id=20,
        amount=Decimal("125.00"), currency="KES", provider="mpesa",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending_provider", payment_date=datetime(2026, 11, 8),
        idempotency_key="supplier-payment-0004", created_by=1,
    )
    db.add(row)
    db.commit()
    body = {"Result": {
        "ConversationID": "AG_WRONG_AMOUNT", "ResultCode": 0,
        "ResultParameters": {"ResultParameter": [
            {"Key": "TransactionReceipt", "Value": "QABWRONG"},
            {"Key": "TransactionAmount", "Value": 124},
        ]},
    }}
    assert _supplier_b2c_callback(db, token, body) is True
    db.refresh(row)
    assert row.status == "exception"
    assert row.provider_reference == ""
    assert row.journal_id is None
    db.close()


def test_procurement_workspace_exposes_settlement_approval_portal_and_reconciliation_controls():
    from pathlib import Path
    html = Path(__file__).resolve().parents[1] / "app" / "web" / "procurement.html"
    source = html.read_text(encoding="utf-8")
    for control in (
        'id="autoApIntegration"', 'id="supplierSettlement"', 'id="settlementVerify"',
        'id="remittance"', 'id="delegation"', 'id="approvalEscalation"',
        'id="portalToken"', 'id="supplierStatement"', 'id="supplierStatementMatch"',
        'id="supplierCreditNote"', 'id="autoResolveDiscrepancy"',
        'id="runProcurementReconciliation"',
    ):
        assert control in source
    assert "/supplier-settlements" in source
    assert "/post-credit-note" in source
    assert "/escalate-approval" in source
    assert "/auto-resolve" in source


def _procurement_settlement_session():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.core.models import (
        AccountingAccount, AccountingInvoice, AccountingInvoicePayment, AuditEvent,
        AccountingBankStatement, AccountingBankStatementLine,
    )
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        AccountingAccount.__table__, AccountingInvoice.__table__,
        AccountingInvoicePayment.__table__, AuditEvent.__table__,
        AccountingBankStatement.__table__, AccountingBankStatementLine.__table__,
        ProcurementSettlement.__table__, ProcurementSettlementAllocation.__table__,
    ])
    return sessionmaker(bind=engine)()


def test_manual_supplier_settlement_requires_independent_bank_statement_evidence(monkeypatch):
    from datetime import datetime
    from types import SimpleNamespace
    import app.api.procurement_workflows as workflows
    from app.core.models import AccountingAccount, AccountingInvoice
    from app.api.procurement_workflows import SettlementVerifyIn
    from fastapi import HTTPException

    db = _procurement_settlement_session()
    payable = AccountingAccount(
        id=11, organization_id=1, code="2100", name="Accounts payable",
        account_type="liability", created_by=1,
    )
    bank = AccountingAccount(
        id=12, organization_id=1, code="1000", name="Bank",
        account_type="asset", created_by=1,
    )
    invoice = AccountingInvoice(
        id=21, organization_id=1, invoice_type="payable", supplier_id=31,
        invoice_number="SUP-INV-21", issue_date=datetime(2026, 11, 1),
        due_date=datetime(2026, 11, 30), currency="KES", control_account_id=11,
        subtotal=Decimal("100.00"), tax_total=Decimal("0.00"),
        total=Decimal("100.00"), amount_paid=Decimal("0.00"),
        status="posted", created_by=1,
    )
    settlement = ProcurementSettlement(
        id=41, organization_id=1, supplier_id=31, payment_account_id=12,
        amount=Decimal("100.00"), currency="KES", provider="manual",
        reference="BANK-REF-41", status="pending_verification",
        payment_date=datetime(2026, 11, 8), idempotency_key="settlement-0041", created_by=1,
    )
    allocation = ProcurementSettlementAllocation(
        id=51, organization_id=1, settlement_id=41, invoice_id=21,
        amount=Decimal("100.00"),
    )
    db.add_all([payable, bank, invoice, settlement, allocation])
    db.commit()
    monkeypatch.setattr(workflows, "_accounting_assert_period_open", lambda *args, **kwargs: None)
    membership = SimpleNamespace(organization_id=1, role="org_admin", branch_scope="*")
    user = SimpleNamespace(id=2)

    with pytest.raises(HTTPException) as error:
        workflows.verify_supplier_settlement(
            41, SettlementVerifyIn(provider_reference="BANK-REF-VERIFIED-41"),
            membership, user, db,
        )
    assert error.value.status_code == 422
    assert "bank-statement line" in error.value.detail
    db.refresh(invoice)
    db.refresh(settlement)
    assert settlement.status == "pending_verification"
    assert invoice.amount_paid == Decimal("0.00")
    db.close()


def test_supplier_statement_reconciliation_requires_all_lines_and_balanced_closing(monkeypatch):
    from datetime import datetime
    from types import SimpleNamespace
    import app.api.procurement_workflows as workflows
    from app.core.models import AuditEvent
    from app.core.database import Base
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        ProcurementSupplierStatement.__table__, ProcurementSupplierStatementLine.__table__,
        AuditEvent.__table__,
    ])
    db = sessionmaker(bind=engine)()
    statement = ProcurementSupplierStatement(
        id=81, organization_id=1, supplier_id=31, statement_reference="STAT-81",
        start_date=datetime(2026, 11, 1), end_date=datetime(2026, 11, 30),
        opening_balance=Decimal("100.00"), closing_balance=Decimal("150.00"),
        status="open", created_by=1,
    )
    line = ProcurementSupplierStatementLine(
        id=82, organization_id=1, statement_id=81, line_number=1,
        transaction_date=datetime(2026, 11, 8), description="Supplier invoice",
        reference="INV-81", amount=Decimal("50.00"), matched_invoice_id=91, matched_by=1,
    )
    db.add_all([statement, line])
    db.commit()
    membership = SimpleNamespace(organization_id=1, role="org_admin", branch_scope="*")
    user = SimpleNamespace(id=1)
    result = workflows.reconcile_supplier_statement(81, membership, user, db)
    db.refresh(statement)
    assert result["status"] == "reconciled"
    assert statement.status == "reconciled"
    assert result["closing_balance"] == "150.00"
    retry = workflows.reconcile_supplier_statement(81, membership, user, db)
    assert retry["status"] == "already_reconciled"
    db.close()



def test_purchase_order_amendment_payload_requires_unique_changed_lines():
    from app.api.procurement_workflows import PurchaseOrderAmendmentIn, SupplierAmendmentResponseIn
    amendment = PurchaseOrderAmendmentIn(
        reason="Supplier revised the confirmed delivery quantity",
        lines=[{"line_id": 7, "quantity_ordered": "12.000"},
               {"line_id": 8, "unit_cost": "125.50"}],
    )
    assert len(amendment.lines) == 2
    with pytest.raises(ValidationError):
        PurchaseOrderAmendmentIn(
            reason="Duplicate amendment line",
            lines=[{"line_id": 7, "quantity_ordered": "12"},
                   {"line_id": 7, "unit_cost": "125"}],
        )
    with pytest.raises(ValidationError):
        PurchaseOrderAmendmentIn(reason="No actual changes", lines=[{"line_id": 7}])
    with pytest.raises(ValidationError):
        PurchaseOrderAmendmentIn(reason="     ", lines=[{"line_id": 9, "quantity_ordered": "1"}])
    with pytest.raises(ValidationError):
        PurchaseOrderAmendmentIn(reason="Precision test", lines=[{"line_id": 9, "quantity_ordered": "1.0001"}])
    with pytest.raises(ValidationError):
        SupplierAmendmentResponseIn(decision="reject", note="no")


def test_purchase_order_amendment_migration_is_reversible_and_chained():
    from pathlib import Path
    migration = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0109_procurement_amendments.py"
    source = migration.read_text(encoding="utf-8")
    assert 'revision = "0109_procurement_amendments"' in source
    assert 'down_revision = "0108_merge_current_heads"' in source
    assert 'def upgrade():' in source and 'def downgrade():' in source
    assert '"procurement_purchase_order_amendments"' in source


def test_delivery_milestone_payload_requires_timezone_future_date_and_valid_rejection():
    from datetime import datetime, timedelta, timezone
    from app.api.procurement_workflows import DeliveryMilestonesIn, SupplierDeliveryMilestoneResponseIn
    valid = DeliveryMilestonesIn(lines=[{
        "purchase_order_line_id": 4,
        "quantity_expected": "2.500",
        "expected_delivery_at": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(),
    }])
    assert valid.lines[0].quantity_expected == Decimal("2.500")
    with pytest.raises(ValidationError):
        DeliveryMilestonesIn(lines=[{
            "purchase_order_line_id": 4, "quantity_expected": "1",
            "expected_delivery_at": "2026-12-01T10:00:00",
        }])
    with pytest.raises(ValidationError):
        SupplierDeliveryMilestoneResponseIn(decision="reject", note="no")


def test_delivery_milestone_model_and_migration_contract():
    from app.core.procurement_workflow_models import ProcurementDeliveryMilestone
    from pathlib import Path
    assert ProcurementDeliveryMilestone.__tablename__ == "procurement_delivery_milestones"
    migration = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0110_procurement_delivery_milestones.py"
    source = migration.read_text(encoding="utf-8")
    assert 'revision = "0110_procurement_delivery_milestones"' in source
    assert 'down_revision = "0109_procurement_amendments"' in source
    assert "def upgrade():" in source and "def downgrade():" in source
    assert "ENABLE ROW LEVEL SECURITY" in source and "FORCE ROW LEVEL SECURITY" in source


def test_delivery_milestone_receipt_payload_requires_positive_grn_line():
    from app.api.procurement_workflows import DeliveryMilestoneReceiptIn
    assert DeliveryMilestoneReceiptIn(goods_receipt_line_id=3).goods_receipt_line_id == 3
    with pytest.raises(ValidationError):
        DeliveryMilestoneReceiptIn(goods_receipt_line_id=0)


def test_delivery_receipt_evidence_migration_is_reversible_and_chained():
    from pathlib import Path
    migration = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0111_procurement_delivery_receipt_evidence.py"
    source = migration.read_text(encoding="utf-8")
    assert 'revision = "0111_procurement_delivery_receipt_evidence"' in source
    assert 'down_revision = "0110_procurement_delivery_milestones"' in source
    assert "goods_receipt_line_id" in source and "actual_received_at" in source
    assert "unique=True" in source
    assert "def upgrade():" in source and "def downgrade():" in source


def test_delivery_milestone_listing_joins_orders_and_filters_branch_scope_before_limit():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "procurement_workflows.py").read_text(encoding="utf-8")
    start = source.index('def list_delivery_milestones(')
    end = source.index('@router.get("/supplier-portal/purchase-orders/{order_id}/delivery-milestones")', start)
    handler = source[start:end]
    assert ".join(" in handler
    assert "branch_scope_ids(membership)" in handler
    assert "ProcurementPurchaseOrder.branch_id.in_(allowed)" in handler
    assert "for row, order in rows" in handler
    assert "db.query(ProcurementPurchaseOrder)" not in handler


def test_delivery_receipt_confirmation_rechecks_active_branch_access():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "procurement_workflows.py").read_text(encoding="utf-8")
    start = source.index('def confirm_delivery_milestone_receipt(')
    end = source.index('def _supplier_delivery_analytics(', start)
    handler = source[start:end]
    assert "_procurement_branch_check(db, membership, order.branch_id)" in handler

    schedule_start = source.index('def create_delivery_milestones(')
    schedule_end = source.index('@router.get("/delivery-milestones")', schedule_start)
    assert "_procurement_branch_check(db, membership, order.branch_id)" in source[schedule_start:schedule_end]



def test_procurement_csv_exports_are_registered_and_spreadsheet_safe():
    from app.api.procurement_workflows import _procurement_csv_cell, router
    paths = {route.path for route in router.routes}
    assert "/api/v1/procurement/suppliers/export.csv" in paths
    assert "/api/v1/procurement/orders/export.csv" in paths
    assert _procurement_csv_cell("=HYPERLINK(\"https://example.invalid\")").startswith("'")
    assert _procurement_csv_cell("+SUM(A1:A2)").startswith("'")
    assert _procurement_csv_cell("Supplier Ltd") == "Supplier Ltd"
    assert _procurement_csv_cell(None) == ""


def test_procurement_order_csv_export_enforces_branch_scope_and_bounded_rows():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "procurement_workflows.py").read_text(encoding="utf-8")
    start = source.index('def export_procurement_purchase_orders(')
    end = source.index('\n\n', source.index('return Response(', start))
    handler = source[start:end]
    assert "branch_scope_ids(membership)" in handler
    assert "ProcurementPurchaseOrder.branch_id.in_(allowed)" in handler
    assert ".limit(10001)" in handler
    assert "len(rows) > 10000" in handler


def test_supplier_csv_export_is_tenant_scoped_and_bounded():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "procurement_workflows.py").read_text(encoding="utf-8")
    start = source.index('def export_procurement_suppliers(')
    end = source.index('\n\n', source.index('return Response(', start))
    handler = source[start:end]
    assert "ProcurementSupplier.organization_id == membership.organization_id" in handler
    assert ".limit(10001)" in handler
    assert "len(rows) > 10000" in handler



def test_procurement_transaction_csv_exports_are_registered_and_branch_scoped():
    from pathlib import Path
    from app.api.procurement_workflows import router
    paths = {route.path for route in router.routes}
    assert "/api/v1/procurement/supplier-invoices/export.csv" in paths
    assert "/api/v1/procurement/goods-receipts/export.csv" in paths
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "procurement_workflows.py").read_text(encoding="utf-8")
    for name, branch_model in [
        ("export_procurement_supplier_invoices", "ProcurementPurchaseOrder.branch_id.in_(allowed)"),
        ("export_procurement_goods_receipts", "ProcurementGoodsReceipt.branch_id.in_(allowed)"),
    ]:
        start = source.index(f"def {name}(")
        end = source.find("\n@router.", start)
        if end == -1:
            end = len(source)
        handler = source[start:end]
        assert "require_permission(membership, \"read\")" in handler
        assert "branch_scope_ids(membership)" in handler
        assert branch_model in handler
        assert ".limit(10001)" in handler
        assert "len(rows) > 10000" in handler



def test_supplier_csv_import_preview_validates_headers_rows_and_in_file_duplicates():
    from app.api.procurement_workflows import _parse_supplier_import_csv
    csv_text = (
        "name,email,phone,tax_pin\n"
        "Acme Supplies,BUY@ACME.CO.KE,+254700000001,P051234567X\n"
        "Second Supplier,buy@acme.co.ke,+254700000002,P051234567Y\n"
    )
    rows, errors = _parse_supplier_import_csv(csv_text)
    assert len(rows) == 2
    assert rows[0]["email"] == "buy@acme.co.ke"
    assert rows[0]["tax_pin"] == "P051234567X"
    assert any(error["field"] == "email" and error["row"] == 3 for error in errors)
    bom_rows, bom_errors = _parse_supplier_import_csv("\ufeffname,email,phone,tax_pin\nAcme Supplies,bom@example.co.ke,+254700000001,P051234567Z\n")
    assert len(bom_rows) == 1 and not bom_errors

    rows, errors = _parse_supplier_import_csv("supplier,email\nAcme,buy@example.com\n")
    assert rows == []
    assert errors[0]["field"] == "header"


def test_supplier_csv_import_rejects_invalid_email_and_overlong_phone():
    from app.api.procurement_workflows import _parse_supplier_import_csv
    rows, errors = _parse_supplier_import_csv(
        "name,email,phone,tax_pin\nAcme Supplies,not-an-email,123,PIN123\n"
    )
    assert len(rows) == 1
    assert {error["field"] for error in errors} == {"email", "phone"}


def test_supplier_csv_import_routes_are_registered_and_atomic_under_org_lock():
    from pathlib import Path
    from app.api.procurement_workflows import router
    paths = {route.path for route in router.routes}
    assert "/api/v1/procurement/suppliers/import/preview" in paths
    assert "/api/v1/procurement/suppliers/import" in paths
    root = Path(__file__).resolve().parents[1]
    workflows = (root / "app" / "api" / "procurement_workflows.py").read_text(encoding="utf-8")
    start = workflows.index('def import_supplier_csv(')
    end = workflows.index('\n\n', workflows.index('return {"created_count"', start))
    handler = workflows[start:end]
    assert ".with_for_update()" in handler
    assert "_supplier_import_db_duplicates" in handler
    assert "db.flush()" in handler
    assert "procurement.suppliers.imported" in handler
    routes = (root / "app" / "api" / "routes.py").read_text(encoding="utf-8")
    manual = routes[routes.index('def create_procurement_supplier('):]
    assert ".with_for_update()" in manual
    assert "A supplier with this email or tax PIN already exists" in manual



def test_supplier_csv_import_enforces_500_supplier_limit():
    from app.api.procurement_workflows import _parse_supplier_import_csv
    lines = ["name,email,phone,tax_pin"]
    lines.extend(f"Supplier {i},supplier{i}@example.co.ke,+254700000001,PIN{i}" for i in range(501))
    rows, errors = _parse_supplier_import_csv("\n".join(lines))
    assert len(rows) == 500
    assert any(error["field"] == "file" and "500" in error["message"] for error in errors)


def test_grn_inspection_requires_explicit_warehouse_and_never_posts_unbatched_stock():
    from pathlib import Path
    from app.core.schemas import GoodsReceiptInspectionIn
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "routes.py").read_text(encoding="utf-8")
    start = source.index('def inspect_goods_receipt(')
    end = source.index('@router.get("/procurement/orders/{order_id}")', start)
    handler = source[start:end]
    assert "payload.warehouse_id" in handler
    assert "Select the destination warehouse before inspecting this goods receipt" in handler
    assert "Create an active inventory warehouse for this branch before inspecting goods" in handler
    assert "warehouse_id=receipt_warehouse.id" in handler
    assert "InventoryBatch(" in handler
    assert "row.inventory_batch_id = batch.id" in handler
    assert '"batch_management":"explicit_or_single_branch_warehouse"' in handler
    assert "legacy_unbatched" not in handler
    assert "warehouse_id" in GoodsReceiptInspectionIn.model_fields
    assert GoodsReceiptInspectionIn(warehouse_id=7, lines=[
        {"receipt_line_id": 1, "quantity_accepted": "2", "quantity_rejected": "0"}
    ]).warehouse_id == 7



def test_supplier_settlement_accepts_exact_imported_bank_debit_and_posts_once(monkeypatch):
    """Positive evidence path: exact imported debit is linked to the posted cash journal."""
    from datetime import datetime, timezone
    from types import SimpleNamespace
    import app.api.procurement_workflows as workflows
    from app.api.procurement_workflows import SettlementVerifyIn
    from app.core.models import (
        AccountingAccount, AccountingInvoice, AccountingInvoicePayment,
        AccountingBankStatement, AccountingBankStatementLine,
        AccountingJournal, AccountingJournalLine,
    )

    db = _procurement_settlement_session()
    # The helper creates the accounting evidence and payment tables; add journal
    # tables because the production path posts and then links the cash journal line.
    AccountingJournal.__table__.create(db.bind, checkfirst=True)
    AccountingJournalLine.__table__.create(db.bind, checkfirst=True)

    payable = AccountingAccount(
        id=11, organization_id=1, code="2100", name="Accounts payable",
        account_type="liability", created_by=1,
    )
    bank = AccountingAccount(
        id=12, organization_id=1, code="1000", name="Operating bank",
        account_type="asset", created_by=1,
    )
    invoice = AccountingInvoice(
        id=21, organization_id=1, invoice_type="payable", supplier_id=31,
        invoice_number="SUP-INV-21", issue_date=datetime(2026, 11, 1),
        due_date=datetime(2026, 11, 30), currency="KES", control_account_id=11,
        subtotal=Decimal("100.00"), tax_total=Decimal("0.00"),
        total=Decimal("100.00"), amount_paid=Decimal("0.00"),
        status="posted", created_by=1,
    )
    settlement = ProcurementSettlement(
        id=41, organization_id=1, supplier_id=31, payment_account_id=12,
        amount=Decimal("100.00"), currency="KES", provider="bank_transfer",
        provider_reference="", reference="SUP-PAY-41", status="pending_verification",
        payment_date=datetime(2026, 11, 8), idempotency_key="settlement-positive-0041",
        created_by=1,
    )
    allocation = ProcurementSettlementAllocation(
        id=51, organization_id=1, settlement_id=41, invoice_id=21,
        amount=Decimal("100.00"),
    )
    statement = AccountingBankStatement(
        id=61, organization_id=1, bank_account_id=12, branch_id=None,
        statement_reference="BANK-STMT-61",
        start_date=datetime(2026, 11, 1), end_date=datetime(2026, 11, 30),
        opening_balance=Decimal("1000.00"), closing_balance=Decimal("900.00"),
        status="draft", created_by=1,
    )
    evidence = AccountingBankStatementLine(
        id=71, organization_id=1, statement_id=61, line_number=1,
        bank_account_id=12,
        transaction_date=datetime(2026, 11, 8), description="Supplier transfer",
        reference="BANK-TRACE-41", amount=Decimal("-100.00"),
    )
    db.add_all([payable, bank, invoice, settlement, allocation, statement, evidence])
    db.commit()

    def post_journal(session, membership, user, entry_date, reference, memo, lines, branch_id):
        journal = AccountingJournal(
            id=91, organization_id=membership.organization_id, branch_id=branch_id,
            journal_number="JRN-SUP-91", reference=reference, memo=memo,
            status="posted", entry_date=datetime.combine(entry_date, datetime.min.time()),
            created_by=user.id, posted_by=user.id, posted_at=datetime.now(timezone.utc),
        )
        session.add(journal)
        session.flush()
        for item in lines:
            session.add(AccountingJournalLine(
                organization_id=membership.organization_id, journal_id=journal.id,
                account_id=item["account_id"], branch_id=branch_id,
                description=item["description"], debit=item["debit"], credit=item["credit"],
            ))
        session.flush()
        return journal

    monkeypatch.setattr(workflows, "_accounting_assert_period_open", lambda *args, **kwargs: None)
    monkeypatch.setattr(workflows, "_accounting_make_journal", post_journal)
    membership = SimpleNamespace(organization_id=1, role="org_admin", branch_scope="*")
    user = SimpleNamespace(id=2)

    result = workflows.verify_supplier_settlement(
        41, SettlementVerifyIn(
            provider_reference="BANK-TRACE-41",
            bank_statement_line_id=71,
            verification_note="Confirmed against imported bank statement",
        ), membership, user, db,
    )

    db.refresh(invoice)
    db.refresh(settlement)
    db.refresh(evidence)
    assert result["status"] == "settled"
    assert settlement.status == "settled"
    assert settlement.provider_reference == "BANK-TRACE-41"
    assert settlement.journal_id == 91
    assert settlement.bank_statement_line_id == 71
    assert invoice.amount_paid == Decimal("100.00")
    assert invoice.status == "paid"
    assert evidence.matched_journal_line_id is not None
    assert evidence.matched_by == user.id
    cash_line = db.query(AccountingJournalLine).filter_by(
        id=evidence.matched_journal_line_id, organization_id=1, journal_id=91,
        account_id=12,
    ).one()
    assert cash_line.credit == Decimal("100.00")
    assert cash_line.debit == Decimal("0.00")

    # A replay is idempotent and cannot create a second AP payment or journal.
    replay = workflows.verify_supplier_settlement(
        41, SettlementVerifyIn(provider_reference="BANK-TRACE-41"),
        membership, user, db,
    )
    assert replay["status"] == "already_settled"
    assert db.query(AccountingInvoicePayment).filter_by(
        organization_id=1, invoice_id=21,
    ).count() == 1
    assert db.query(AccountingJournal).filter_by(organization_id=1).count() == 1
    db.close()



@pytest.mark.parametrize(
    ("matched", "closing", "expected_detail"),
    [
        (False, Decimal("150.00"), "All supplier statement lines must be matched"),
        (True, Decimal("151.00"), "opening/closing balances do not reconcile"),
    ],
)
def test_supplier_statement_reconciliation_rejects_unmatched_or_unbalanced_statement(
    matched, closing, expected_detail
):
    from datetime import datetime
    from types import SimpleNamespace
    from fastapi import HTTPException
    import app.api.procurement_workflows as workflows
    from app.core.models import AuditEvent
    from app.core.database import Base
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        ProcurementSupplierStatement.__table__, ProcurementSupplierStatementLine.__table__,
        AuditEvent.__table__,
    ])
    db = sessionmaker(bind=engine)()
    statement = ProcurementSupplierStatement(
        id=181, organization_id=1, supplier_id=31, statement_reference="STAT-181",
        start_date=datetime(2026, 11, 1), end_date=datetime(2026, 11, 30),
        opening_balance=Decimal("100.00"), closing_balance=closing,
        status="open", created_by=1,
    )
    line = ProcurementSupplierStatementLine(
        id=182, organization_id=1, statement_id=181, line_number=1,
        transaction_date=datetime(2026, 11, 8), description="Supplier payment",
        reference="PAY-181", amount=Decimal("50.00"),
        matched_payment_id=91 if matched else None, matched_by=1 if matched else None,
    )
    db.add_all([statement, line])
    db.commit()
    membership = SimpleNamespace(organization_id=1, role="org_admin", branch_scope="*")
    user = SimpleNamespace(id=1)

    with pytest.raises(HTTPException) as error:
        workflows.reconcile_supplier_statement(181, membership, user, db)
    assert error.value.status_code == 409
    assert expected_detail in str(error.value.detail)
    db.refresh(statement)
    assert statement.status == "open"
    db.close()


def test_supplier_statement_payment_and_settlement_matching_prevents_double_counting():
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "app" / "api" / "procurement_workflows.py"
    code = source.read_text(encoding="utf-8")
    matcher = code.split('def match_supplier_statement_line(', 1)[1].split(
        '@router.post("/supplier-statements/{statement_id}/reconcile")', 1
    )[0]
    assert "payment_in_matched_batch" in matcher
    assert "allocation_payment_ids" in matcher
    assert "individually_matched" in matcher
    assert "duplicate_target" in matcher
    assert "supplier_id=statement.supplier_id" in matcher
    assert "AccountingInvoice.supplier_id == statement.supplier_id" in matcher
    assert "Decimal(target.amount) != abs(Decimal(line.amount))" in matcher
    assert "target.payment_date.date() < statement.start_date.date()" in matcher
    assert "target.payment_date.date() > statement.end_date.date()" in matcher



def test_supplier_settlement_creator_cannot_verify_own_payment():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.api.procurement_workflows import _require_independent_settlement_verifier

    with pytest.raises(HTTPException) as exc:
        _require_independent_settlement_verifier(
            SimpleNamespace(created_by=9), SimpleNamespace(id=9)
        )
    assert exc.value.status_code == 403
    _require_independent_settlement_verifier(
        SimpleNamespace(created_by=9), SimpleNamespace(id=10)
    )


def test_landed_cost_payload_validates_currency_basis_and_dates():
    from app.api.procurement_workflows import LandedCostCreateIn
    valid = LandedCostCreateIn(
        invoice_number="FREIGHT-001", invoice_date="2026-11-19", due_date="2026-12-19",
        reference="Container freight", amount="1250.00", tax_total="200.00", tax_account_id=12,
        currency="KES", allocation_basis="value", inventory_asset_account_id=10,
        payable_control_account_id=11, idempotency_key="landed-cost-001",
    )
    assert valid.amount == Decimal("1250.00")
    assert valid.tax_total == Decimal("200.00")
    assert valid.allocation_basis == "value"
    with pytest.raises(ValidationError):
        LandedCostCreateIn(
            invoice_number="FREIGHT-002", invoice_date="2026-12-01", due_date="2026-11-30",
            reference="Invalid dates", amount="100.00", currency="KES",
            allocation_basis="lifo", inventory_asset_account_id=10,
            payable_control_account_id=11, idempotency_key="landed-cost-002",
        )


def test_landed_cost_inventory_valuation_includes_capitalized_allocations():
    from types import SimpleNamespace
    from app.api.inventory_completion import _value_inventory_batch_layers
    layers = [
        SimpleNamespace(id=1, quantity_on_hand=Decimal("10.000"), unit_cost=Decimal("10.00")),
        SimpleNamespace(id=2, quantity_on_hand=Decimal("10.000"), unit_cost=Decimal("20.00")),
    ]
    landed = {1: Decimal("10.00"), 2: Decimal("30.00")}
    fifo = _value_inventory_batch_layers(layers, Decimal("10.000"), "fifo", landed)
    weighted = _value_inventory_batch_layers(layers, Decimal("10.000"), "weighted_average", landed)
    assert fifo == Decimal("230.00000")
    assert weighted == Decimal("170.000000")


def test_landed_cost_is_not_capitalized_until_linked_ap_invoice_is_posted():
    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / "app" / "api" / "procurement_workflows.py"
    code = source.read_text(encoding="utf-8")
    section = code.split('def capitalize_landed_cost(', 1)[1].split('@router.get("/landed-costs")', 1)[0]
    assert 'invoice.status not in {"posted", "partially_paid", "paid"}' in section
    assert 'landed.created_by == user.id' in section
    assert 'landed.status = "capitalized"' in section


def test_goods_receipt_inspection_captures_valid_batch_expiry_date():
    from app.core.schemas import GoodsReceiptInspectionLineIn
    line = GoodsReceiptInspectionLineIn(
        receipt_line_id=1, quantity_accepted="5", quantity_rejected="0", expiry_date="2027-12-31"
    )
    assert line.expiry_date.isoformat() == "2027-12-31"
    with pytest.raises(ValidationError):
        GoodsReceiptInspectionLineIn(
            receipt_line_id=2, quantity_accepted="5", quantity_rejected="0", expiry_date="2020-01-01"
        )


def test_landed_cost_migration_backfills_existing_grn_batch_links_and_enables_rls():
    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0110_inventory_landed_costs.py"
    code = source.read_text(encoding="utf-8")
    assert "SET inventory_batch_id = batch.id" in code
    assert "'GRN-' || CAST(gr.id AS VARCHAR) || '-LINE-' || CAST(grl.id AS VARCHAR)" in code
    assert '_tenant_rls("procurement_landed_costs")' in code
    assert '_tenant_rls("procurement_landed_cost_allocations")' in code


def test_procurement_mpesa_b2c_settlement_uses_tenant_provider_runtime(monkeypatch):
    from datetime import date, datetime
    from types import SimpleNamespace
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    import app.api.mpesa as mpesa
    import app.api.procurement_workflows as workflows
    from app.core.database import Base
    from app.core.models import (
        AccountingAccount, AccountingInvoice, AuditEvent, Organization, ProcurementSupplier,
    )
    from app.services.organization_provider_runtime import OrganizationProviderRuntime

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        Organization.__table__, ProcurementSupplier.__table__,
        AccountingAccount.__table__, AccountingInvoice.__table__,
        AuditEvent.__table__,
        ProcurementSettlement.__table__, ProcurementSettlementAllocation.__table__,
    ])
    db = sessionmaker(bind=engine)()
    try:
        db.add(Organization(id=1, name="Tenant One", slug="tenant-one", currency="KES", is_active=True))
        db.add(ProcurementSupplier(id=10, organization_id=1, name="Supplier 10", is_active=True, created_by=1))
        db.add(AccountingAccount(id=11, organization_id=1, code="2100", name="AP", account_type="liability", is_active=True, created_by=1))
        db.add(AccountingAccount(id=12, organization_id=1, code="1010", name="M-Pesa Cash", account_type="asset", is_active=True, created_by=1))
        db.add(AccountingInvoice(
            id=21, organization_id=1, invoice_type="payable", supplier_id=10,
            invoice_number="AP-21", issue_date=datetime(2026, 11, 1), due_date=datetime(2026, 11, 30),
            currency="KES", control_account_id=11,
            subtotal=Decimal("500.00"), tax_total=Decimal("0.00"),
            total=Decimal("500.00"), amount_paid=Decimal("0.00"),
            status="posted", created_by=1,
        ))
        db.commit()

        tenant_runtime = OrganizationProviderRuntime(
            organization_id=1,
            provider_key="mpesa_daraja",
            status="ready",
            config={
                "base_url": "https://sandbox.safaricom.co.ke",
                "callback_url": "https://tenant.example.test/callbacks",
                "b2c_result_url": "https://tenant.example.test/b2c/result",
                "b2c_timeout_url": "https://tenant.example.test/b2c/timeout",
                "transaction_type": "CustomerPayBillOnline",
            },
            credentials={
                "consumer_key": "tenant-ck",
                "consumer_secret": "tenant-cs",
                "shortcode": "600999",
                "passkey": "tenant-passkey",
                "initiator_name": "tenant-initiator",
                "security_credential": "tenant-sec-cred",
            },
            missing_credentials=(),
        )
        monkeypatch.setattr(workflows, "require_permission", lambda *args: None)
        monkeypatch.setattr(workflows.settings, "integration_mpesa_enabled", True)
        # Ensure platform settings do NOT bleed into tenant B2C settlement.
        monkeypatch.setattr(workflows.settings, "mpesa_shortcode", "PLATFORM-000")
        monkeypatch.setattr(workflows.settings, "mpesa_initiator_name", "platform-initiator")
        monkeypatch.setattr(mpesa, "require_organization_provider", lambda _db, org_id, key: (
            tenant_runtime if (org_id == 1 and key == "mpesa_daraja") else None
        ))

        captured = {}

        def fake_post(path, body, runtime):
            captured["path"] = path
            captured["body"] = body
            captured["runtime"] = runtime
            return {
                "ResponseCode": "0",
                "ConversationID": "AG_PROC_B2C_1",
                "OriginatorConversationID": "OR_PROC_B2C_1",
            }

        monkeypatch.setattr(mpesa, "_post", fake_post)

        payload = workflows.SettlementCreateIn(
            supplier_id=10,
            payment_account_id=12,
            payment_date=date(2026, 11, 8),
            provider="mpesa",
            provider_phone_number="0712345678",
            reference="SUP-B2C-001",
            idempotency_key="proc-b2c-tenant-1",
            allocations=[{"invoice_id": 21, "amount": "500.00"}],
        )
        result = workflows.create_supplier_settlement(
            payload,
            membership=SimpleNamespace(organization_id=1, role="org_admin", branch_scope="*", _active_branch_id=None),
            user=SimpleNamespace(id=5),
            db=db,
        )
        assert result["status"] == "pending_provider"
        assert captured["path"] == "mpesa/b2c/v1/paymentrequest"
        assert captured["runtime"] is tenant_runtime
        assert captured["body"]["PartyA"] == "600999"
        assert captured["body"]["InitiatorName"] == "tenant-initiator"
        assert captured["body"]["SecurityCredential"] == "tenant-sec-cred"
        assert captured["body"]["PartyB"] == "254712345678"
        assert captured["body"]["Amount"] == 500
        assert captured["body"]["ResultURL"].startswith("https://tenant.example.test/b2c/result/")
        assert captured["body"]["QueueTimeOutURL"].startswith("https://tenant.example.test/b2c/timeout/")
    finally:
        db.close()
        engine.dispose()

