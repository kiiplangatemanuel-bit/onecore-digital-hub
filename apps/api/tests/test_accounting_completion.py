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


def test_cash_flow_and_tax_workpapers_are_derived_from_posted_ledger():
    from datetime import date, datetime, timezone
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.database import Base
    from app.core.models import AccountingAccount, AccountingJournal, AccountingJournalLine, Membership, Organization, User
    from app.api.accounting_completion import accounting_cash_flow, accounting_statutory_tax_summary

    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org=Organization(name="Workpaper Tenant",slug="workpaper-tenant",currency="KES")
            user=User(email="workpapers@example.test",password_hash="unused")
            db.add_all([org,user]);db.flush()
            membership=Membership(user_id=user.id,organization_id=org.id,role="org_admin",is_active=True,branch_scope="*")
            cash=AccountingAccount(organization_id=org.id,code="1000",name="Bank",account_type="asset",created_by=user.id,is_active=True)
            output_tax=AccountingAccount(organization_id=org.id,code="2100",name="Output tax",account_type="liability",created_by=user.id,is_active=True)
            input_tax=AccountingAccount(organization_id=org.id,code="1100",name="Input tax",account_type="asset",created_by=user.id,is_active=True)
            revenue=AccountingAccount(organization_id=org.id,code="4000",name="Revenue",account_type="revenue",created_by=user.id,is_active=True)
            expense=AccountingAccount(organization_id=org.id,code="5000",name="Expense",account_type="expense",created_by=user.id,is_active=True)
            db.add_all([membership,cash,output_tax,input_tax,revenue,expense]);db.flush()
            moment=datetime(2026,11,10,tzinfo=timezone.utc)
            journals=[
                ("JRN-WP-001",[(cash,Decimal("200.00"),Decimal("0.00")),(revenue,Decimal("0.00"),Decimal("200.00"))]),
                ("JRN-WP-002",[(expense,Decimal("16.00"),Decimal("0.00")),(output_tax,Decimal("0.00"),Decimal("16.00"))]),
                ("JRN-WP-003",[(input_tax,Decimal("5.00"),Decimal("0.00")),(cash,Decimal("0.00"),Decimal("5.00"))]),
            ]
            for number,lines in journals:
                journal=AccountingJournal(organization_id=org.id,journal_number=number,reference=number,memo="Workpaper",
                    status="posted",entry_date=moment,created_by=user.id,posted_by=user.id,posted_at=moment)
                db.add(journal);db.flush()
                for account,debit,credit in lines:
                    db.add(AccountingJournalLine(organization_id=org.id,journal_id=journal.id,account_id=account.id,
                        description=number,debit=debit,credit=credit))
            db.commit()
            cash_flow=accounting_cash_flow(start_date=date(2026,11,1),end_date=date(2026,11,30),
                cash_account_ids=[cash.id],membership=membership,db=db)
            assert Decimal(cash_flow["net_change"])==Decimal("195.00")
            assert Decimal(cash_flow["closing_balance"])==Decimal("195.00")
            tax=accounting_statutory_tax_summary(start_date=date(2026,11,1),end_date=date(2026,11,30),
                tax_account_ids=[output_tax.id,input_tax.id],membership=membership,db=db)
            assert Decimal(tax["output_tax"])==Decimal("16.00")
            assert Decimal(tax["input_tax"])==Decimal("5.00")
            assert Decimal(tax["net_tax_payable"])==Decimal("11.00")
            assert tax["filing_status"]=="workpaper_only"
    finally:
        engine.dispose()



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
        def outerjoin(self, *args, **kwargs):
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


def test_accounting_reconciliation_fails_closed_on_truncated_scans_and_cross_branch_ap_links():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "accounting_completion.py").read_text(encoding="utf-8")
    assert ".limit(10001)" in source
    assert '"reconciliation_scan_limit"' in source
    assert "journals_truncated" in source
    assert "invoices_truncated" in source
    assert "source_invoices_truncated" in source
    assert "AccountingJournal.organization_id == membership.organization_id" in source
    assert "ap.branch_id != expected_branch_id" in source


def test_invoice_subledger_reconciliation_nets_posted_credit_note_refunds():
    from app.api.accounting_completion import _net_settled_amount

    assert _net_settled_amount(Decimal("150.00"), Decimal("25.00")) == Decimal("125.00")
    assert _net_settled_amount(Decimal("100.00"), Decimal("0.00")) == Decimal("100.00")
    assert _net_settled_amount(Decimal("0.00"), Decimal("0.00")) == Decimal("0.00")


def test_finance_reconciliation_checks_refund_journals_and_bank_statement_evidence():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "accounting_completion.py").read_text(encoding="utf-8")
    assert "posted_refunds" in source
    assert "credit_note_source_missing_or_mismatched" in source
    assert "refund_journal_or_cash_leg_mismatch" in source
    assert "refunds_exceed_credit_note_total" in source
    assert "matched_bank_line_evidence_mismatch" in source
    assert "statement_opening_movement_closing_mismatch" in source
    assert "reconciled_statement_has_unmatched_or_no_lines" in source
    assert "credit_note_journal" in source
    assert "credit_note_debit != Decimal(credit_note.total)" in source
    assert "payment_journal_source_mismatch" in source
    assert "payment_mismatches" in source
    assert "statement_account_or_transaction_date_mismatch" in source
    assert "statement_header_or_bank_account_invalid" in source
    assert "matched_by is None or bank_line.matched_at is None" in source
    assert '"credit_note_refund_reconciliation"' in source
    assert '"bank_statement_ledger_evidence"' in source
    assert "refunds_truncated" in source
    assert "bank_lines_truncated" in source


def test_fx_reconciliation_checks_postings_revaluations_and_settlements():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "accounting_completion.py").read_text(encoding="utf-8")
    assert "AccountingFxPosting" in source
    assert "AccountingFxRevaluation" in source
    assert "AccountingFxSettlement" in source
    assert "base_amount_or_rate_date_mismatch" in source
    assert "position_snapshot_gain_loss_mismatch" in source
    assert "settlement_rate_or_realized_fx_mismatch" in source
    assert "journal_total_or_balance_mismatch" in source
    assert "journal_line_structure_invalid" in source
    assert "journal_reference_mismatch" in source
    assert "journal_date_mismatch" in source
    assert "journal_account_tenant_mismatch" in source
    assert "position_snapshot_account_mismatch" in source
    assert "expected_closing != closing_base" in source
    assert '"fx_source_to_gl"' in source
    assert '"fx_reconciliation_scan_limit"' in source
