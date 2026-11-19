from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.models import AccountingRefund, AccountingProcurementLink
from app.api.accounting_completion import (AccountingRefundIn, ProcurementAPIntegrationIn, AccountingYearEndCloseIn)
from app.main import app


def test_accounting_completion_models_and_payloads():
    assert AccountingRefund.__tablename__ == "accounting_refunds"
    assert AccountingProcurementLink.__tablename__ == "accounting_procurement_links"

    refund = AccountingRefundIn(
        payment_account_id=1, amount="125.00", refund_date="2026-11-07",
        reference="CN-REFUND-01", idempotency_key="refund-key-0001",
    )
    assert refund.amount == Decimal("125.00")
    with pytest.raises(ValidationError):
        AccountingRefundIn(
            payment_account_id=1, amount="0", refund_date="2026-11-07",
            idempotency_key="refund-key-0002",
        )
    with pytest.raises(ValidationError):
        AccountingRefundIn(
            payment_account_id=1, amount="1.005", refund_date="2026-11-07",
            idempotency_key="refund-key-0003",
        )

    mapping = ProcurementAPIntegrationIn(
        due_date="2026-11-30", payable_control_account_id=2,
        tax_account_id=3,
        lines=[{"supplier_invoice_line_id": 10, "expense_account_id": 20}],
    )
    assert mapping.lines[0].expense_account_id == 20
    with pytest.raises(ValidationError):
        ProcurementAPIntegrationIn(
            due_date="2026-11-30", payable_control_account_id=2,
            lines=[
                {"supplier_invoice_line_id": 10, "expense_account_id": 20},
                {"supplier_invoice_line_id": 10, "expense_account_id": 21},
            ],
        )


def test_accounting_completion_routes_are_registered():
    paths = set(app.openapi()["paths"])
    assert "/api/v1/accounting/cash-flow" in paths
    assert "/api/v1/accounting/industry-reconciliation" in paths
    assert "/api/v1/accounting/statutory-tax-summary" in paths
    statement_params = app.openapi()["paths"]["/api/v1/accounting/financial-statements"]["get"]["parameters"]
    assert {item["name"]: item["required"] for item in statement_params}["start_date"] is False
    assert {item["name"]: item["required"] for item in statement_params}["end_date"] is False
    assert "/api/v1/accounting/procurement-invoices/{supplier_invoice_id}/integrate" in paths
    assert "/api/v1/accounting/credit-notes/{credit_note_id}/refund" in paths
    assert "/api/v1/accounting/refunds" in paths
    assert "/api/v1/accounting/fiscal-periods/{period_id}/year-end-close-preview" in paths
    assert "/api/v1/accounting/fiscal-periods/{period_id}/year-end-close" in paths


def test_year_end_close_requires_explicit_confirmation_code():
    payload = AccountingYearEndCloseIn(retained_earnings_account_id=4, confirmation_code="FY2026")
    assert payload.confirmation_code == "FY2026"
    with pytest.raises(ValidationError):
        AccountingYearEndCloseIn(retained_earnings_account_id=4, confirmation_code="")



def test_cross_industry_reconciliation_cannot_report_ready_without_source_adapters():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "accounting_completion.py").read_text()
    assert '"industry_source_reconciliation_adapters"' in source
    assert '"not_implemented"' in source
    assert '"ready": not blockers' in source
    for family in (
        "school_fees", "healthcare_encounters", "pharmacy_dispensing",
        "laboratory_orders", "sacco_loans", "property_rent",
        "hotel_folios", "restaurant_consumption", "service_work_orders",
    ):
        assert family in source



def test_industry_reconciliation_never_reports_ready_without_source_adapters(monkeypatch):
    from app.api import accounting_completion as accounting

    class Query:
        def __init__(self, model=None):
            self.model = model
        def filter_by(self, **kwargs):
            return self
        def filter(self, *args, **kwargs):
            return self
        def join(self, *args, **kwargs):
            return self
        def order_by(self, *args, **kwargs):
            return self
        def limit(self, *args, **kwargs):
            return self
        def group_by(self, *args, **kwargs):
            return self
        def all(self):
            return []
        def count(self):
            return 0

    class DB:
        def query(self, *models):
            return Query(models[0] if models else None)

    class Membership:
        organization_id = 7001
        branch_scope = "*"

    monkeypatch.setattr(accounting, "require_permission", lambda *args: None)
    monkeypatch.setattr(accounting, "branch_scope_ids", lambda *args: None)
    result = accounting.accounting_industry_reconciliation(
        start_date=None, end_date=None, membership=Membership(), db=DB(),
    )
    assert result["ready"] is False
    adapters = result["checks"]["industry_source_reconciliation"]
    assert len(adapters) == 9
    assert all(value["status"] == "not_implemented" for value in adapters.values())
    assert any(item["check"] == "industry_source_reconciliation_adapters" for item in result["blockers"])



def test_industry_reconciliation_fails_closed_for_unimplemented_source_adapters():
    from app.api.accounting_completion import (
        INDUSTRY_SOURCE_RECONCILIATION_FAMILIES,
        industry_source_reconciliation_status,
    )

    status = industry_source_reconciliation_status()
    assert set(status) == set(INDUSTRY_SOURCE_RECONCILIATION_FAMILIES)
    assert len(status) == 9
    assert all(row["status"] == "not_implemented" for row in status.values())
    assert all(row["checked"] == 0 and row["mismatches"] == [] for row in status.values())
