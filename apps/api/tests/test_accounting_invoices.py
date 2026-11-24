from datetime import date
import json
import os
from pathlib import Path
from decimal import Decimal

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import (AccountingAccount, AccountingInvoice, AccountingInvoiceLine, AccountingInvoicePayment, AccountingJournal, AccountingJournalLine, CRMCampaignAttribution, Membership, Organization, User)
from app.core.schemas import AccountingInvoiceIn, AccountingInvoicePaymentIn
from app.main import app
from app.api import routes as accounting_routes


def test_ar_ap_invoice_contracts_require_valid_type_and_lines():
    payload = AccountingInvoiceIn(
        invoice_type="receivable", contact_id=1, crm_sales_order_id=12, invoice_number="INV-001",
        issue_date="2026-11-08", due_date="2026-11-30", control_account_id=10,
        lines=[{"account_id": 20, "description": "Consulting", "quantity": "2",
                "unit_price": "500.00", "tax_rate": "16"}])
    assert payload.invoice_type == "receivable"
    assert payload.crm_sales_order_id == 12
    assert payload.lines[0].quantity == Decimal("2")
    with pytest.raises(ValidationError):
        AccountingInvoiceIn(
            invoice_type="invalid", contact_id=1, invoice_number="INV-002",
            issue_date="2026-11-08", due_date="2026-11-30", control_account_id=10,
            lines=[{"account_id": 20, "description": "Service", "quantity": 1, "unit_price": 10}])
    with pytest.raises(ValidationError):
        AccountingInvoiceIn(
            invoice_type="payable", supplier_id=1, invoice_number="INV-003",
            issue_date="2026-11-08", due_date="2026-11-30", control_account_id=10,
            lines=[])


def test_invoice_payment_requires_positive_amount_and_idempotency_key():
    p = AccountingInvoicePaymentIn(payment_account_id=1, amount="100.00",
                                   payment_date="2026-11-08", idempotency_key="receipt-0001")
    assert p.amount == Decimal("100.00")
    with pytest.raises(ValidationError):
        AccountingInvoicePaymentIn(payment_account_id=1, amount=0,
                                   payment_date="2026-11-08", idempotency_key="receipt-0001")
    with pytest.raises(ValidationError):
        AccountingInvoicePaymentIn(payment_account_id=1, amount="1.005",
                                   payment_date="2026-11-08", idempotency_key="receipt-0002")


def test_ar_ap_models_and_routes_are_registered():
    assert AccountingInvoice.__tablename__ == "accounting_invoices"
    assert hasattr(AccountingInvoice, "crm_sales_order_id")
    assert AccountingInvoiceLine.__tablename__ == "accounting_invoice_lines"
    assert AccountingInvoicePayment.__tablename__ == "accounting_invoice_payments"
    assert hasattr(CRMCampaignAttribution, "accounting_invoice_id")
    paths = set(app.openapi()["paths"])
    assert "/api/v1/accounting/invoices" in paths
    assert "/api/v1/accounting/invoices/{invoice_id}/post" in paths
    assert "/api/v1/accounting/invoices/{invoice_id}/cancel" in paths
    assert "/api/v1/accounting/invoices/{invoice_id}/payments" in paths
    assert "/api/v1/accounting/aging" in paths


def test_period_budget_fixed_asset_models_and_routes_are_registered():
    from app.core.models import AccountingFiscalPeriod, AccountingBudget, AccountingBudgetLine, AccountingFixedAsset, AccountingDepreciationEntry
    from app.core.schemas import AccountingFiscalPeriodIn, AccountingBudgetIn, AccountingFixedAssetIn, AccountingDepreciationIn
    assert AccountingFiscalPeriod.__tablename__ == "accounting_fiscal_periods"
    assert AccountingBudget.__tablename__ == "accounting_budgets"
    assert AccountingBudgetLine.__tablename__ == "accounting_budget_lines"
    assert AccountingFixedAsset.__tablename__ == "accounting_fixed_assets"
    assert AccountingDepreciationEntry.__tablename__ == "accounting_depreciation_entries"
    assert AccountingFiscalPeriodIn(code="FY2026", start_date="2026-01-01", end_date="2026-12-31").code == "FY2026"
    assert AccountingBudgetIn(fiscal_period_id=1, name="FY budget",
        lines=[{"account_id":1,"amount":"1200.00"}]).name == "FY budget"
    multi_line_budget = AccountingBudgetIn(
        fiscal_period_id=1, name="Multi-line operating budget",
        lines=[
            {"account_id": 1, "branch_id": None, "amount": "1200.00"},
            {"account_id": 2, "branch_id": "branch-a", "amount": "2400.00"},
            {"account_id": 3, "branch_id": "branch-b", "amount": "3600.00"},
            {"account_id": 4, "branch_id": None, "amount": "4800.00"},
        ],
    )
    assert len(multi_line_budget.lines) == 4
    assert AccountingDepreciationIn(period_date="2026-11-08", idempotency_key="depreciation-1").period_date.day == 8
    with pytest.raises(ValidationError):
        AccountingFixedAssetIn(asset_code="FA-01",name="Laptop",acquisition_date="2026-01-01",
            cost="100.00",salvage_value="100.00",useful_life_months=36,
            asset_account_id=1,accumulated_depreciation_account_id=2,
            depreciation_expense_account_id=3,payment_account_id=4)
    paths = set(app.openapi()["paths"])
    assert "/api/v1/accounting/fiscal-periods" in paths
    assert "/api/v1/accounting/fiscal-periods/{period_id}/close" in paths
    assert "/api/v1/accounting/budgets" in paths
    assert "/api/v1/accounting/budgets/{budget_id}/performance" in paths
    assert "/api/v1/accounting/fixed-assets" in paths
    assert "/api/v1/accounting/fixed-assets/{asset_id}/depreciation" in paths
    assert "/api/v1/accounting/financial-statements" in paths


def test_budget_approval_requires_a_distinct_checker():
    from fastapi import HTTPException
    from app.api.routes import _require_distinct_budget_approver

    _require_distinct_budget_approver(creator_user_id=10, approver_user_id=11)
    with pytest.raises(HTTPException) as error:
        _require_distinct_budget_approver(creator_user_id=10, approver_user_id=10)
    assert error.value.status_code == 403
    assert "cannot approve their own budget" in error.value.detail


def test_bank_statement_reconciliation_contract_and_routes():
    from app.core.models import AccountingBankStatement, AccountingBankStatementLine
    from app.core.schemas import AccountingBankStatementIn, AccountingBankMatchIn
    assert AccountingBankStatement.__tablename__ == "accounting_bank_statements"
    assert AccountingBankStatementLine.__tablename__ == "accounting_bank_statement_lines"
    statement = AccountingBankStatementIn(
        bank_account_id=1, statement_reference="BANK-2026-11",
        start_date="2026-11-01", end_date="2026-11-30",
        opening_balance="1000.00", closing_balance="1125.00",
        lines=[{"transaction_date":"2026-11-05","description":"Customer deposit","amount":"125.00"}])
    assert statement.lines[0].amount == Decimal("125.00")
    with pytest.raises(ValidationError):
        AccountingBankStatementIn(bank_account_id=1,statement_reference="BANK-02",
            start_date="2026-11-01",end_date="2026-11-30",
            opening_balance="100.00",closing_balance="100.00",
            lines=[{"transaction_date":"2026-11-05","description":"Zero line","amount":"0.00"}])
    assert AccountingBankMatchIn(statement_line_id=1,journal_line_id=2).journal_line_id == 2
    paths = set(app.openapi()["paths"])
    assert "/api/v1/accounting/bank-statements" in paths
    assert "/api/v1/accounting/bank-statements/{statement_id}" in paths
    assert "/api/v1/accounting/bank-statements/{statement_id}/match" in paths
    assert "/api/v1/accounting/bank-statements/{statement_id}/reconcile" in paths


def test_invoice_approval_and_credit_note_contracts_and_routes():
    from app.core.models import AccountingInvoiceApproval, AccountingCreditNote, AccountingCreditNoteLine, CRMCampaignAttribution
    from app.core.schemas import (
        AccountingInvoiceApprovalDecisionIn, AccountingCreditNoteIn,
    )
    assert AccountingInvoiceApproval.__tablename__ == "accounting_invoice_approvals"
    assert AccountingCreditNote.__tablename__ == "accounting_credit_notes"
    assert AccountingCreditNoteLine.__tablename__ == "accounting_credit_note_lines"
    assert AccountingInvoiceApprovalDecisionIn(decision="approved", note="Checked").decision == "approved"
    payload = AccountingCreditNoteIn(
        credit_note_number="CN-001", issue_date="2026-11-08",
        reason="Returned defective goods", idempotency_key="credit-note-0001",
        lines=[{"invoice_line_id": 1, "quantity": "1.000"}],
    )
    assert payload.lines[0].quantity == Decimal("1.000")
    with pytest.raises(ValidationError):
        AccountingInvoiceApprovalDecisionIn(decision="pending")
    with pytest.raises(ValidationError):
        AccountingCreditNoteIn(
            credit_note_number="CN-002", issue_date="2026-11-08",
            reason="Duplicate lines", idempotency_key="credit-note-0002",
            lines=[{"invoice_line_id": 1, "quantity": "1"},
                   {"invoice_line_id": 1, "quantity": "2"}],
        )
    paths = set(app.openapi()["paths"])
    assert "/api/v1/accounting/invoices/{invoice_id}/submit-for-approval" in paths
    assert "/api/v1/accounting/invoices/{invoice_id}/approval" in paths
    assert "/api/v1/accounting/invoices/{invoice_id}/approval-decision" in paths
    assert "/api/v1/accounting/invoices/{invoice_id}/credit-notes" in paths
    assert "/api/v1/accounting/credit-notes" in paths


def test_fiscal_period_close_check_endpoint_is_registered():
    paths = set(app.openapi()["paths"])
    assert "/api/v1/accounting/fiscal-periods/{period_id}/close-check" in paths
    operation = app.openapi()["paths"][
        "/api/v1/accounting/fiscal-periods/{period_id}/close-check"
    ]["get"]
    assert {item["name"] for item in operation["parameters"]} >= {"period_id"}


def test_accounting_bank_statement_csv_parser_handles_quoted_fields_and_rejects_bad_rows():
    from fastapi import HTTPException
    from app.api.routes import _parse_accounting_bank_statement_csv
    csv_text = """transaction_date,description,reference,amount
2026-11-05,"Customer, retail deposit",DEP-001,1250.00
"""
    parsed = _parse_accounting_bank_statement_csv(csv_text)
    assert parsed[0]["description"] == "Customer, retail deposit"
    assert parsed[0]["amount"] == Decimal("1250.00")
    duplicate_csv = csv_text + """2026-11-05,"Customer, retail deposit",DEP-001,1250.00
"""
    with pytest.raises(HTTPException) as duplicate:
        _parse_accounting_bank_statement_csv(duplicate_csv)
    assert duplicate.value.status_code == 422
    with pytest.raises(HTTPException) as invalid:
        _parse_accounting_bank_statement_csv("date,description,amount\n2026-11-05,Deposit,100\n")
    assert invalid.value.status_code == 422

def test_accounting_bank_statement_csv_import_route_is_registered():
    assert "/api/v1/accounting/bank-statements/import-csv" in app.openapi()["paths"]


def test_bank_statement_reconcile_rejects_branchless_statement_for_branch_scoped_user():
    from types import SimpleNamespace
    from fastapi import HTTPException
    membership = SimpleNamespace(organization_id=8, branch_scope="branch-a", _effective_permissions={"manage"})
    statement = SimpleNamespace(branch_id=None)
    class FakeQuery:
        def filter_by(self, **kwargs): return self
        def with_for_update(self): return self
        def first(self): return statement
    class FakeDB:
        def query(self, model): return FakeQuery()
    with pytest.raises(HTTPException) as denied:
        accounting_routes.reconcile_accounting_bank_statement(
            22, membership=membership, user=SimpleNamespace(id=3), db=FakeDB()
        )
    assert denied.value.status_code == 404


def test_accounting_budget_list_route_is_registered_and_exposes_period_filter():
    from app.main import app
    operation = app.openapi()["paths"]["/api/v1/accounting/budgets"]["get"]
    assert "fiscal_period_id" in {item["name"] for item in operation["parameters"]}


def test_invoice_posting_requires_an_explicit_independent_approval():
    from types import SimpleNamespace
    from app.api.routes import _accounting_assert_invoice_approved

    with pytest.raises(HTTPException) as missing:
        _accounting_assert_invoice_approved(None)
    assert missing.value.status_code == 409
    with pytest.raises(HTTPException) as pending:
        _accounting_assert_invoice_approved(SimpleNamespace(status="pending"))
    assert pending.value.status_code == 409
    _accounting_assert_invoice_approved(SimpleNamespace(status="approved", submitted_by=1, approver_user_id=2), SimpleNamespace(created_by=3))


def test_supplier_invoice_payment_requires_imported_bank_statement_evidence():
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.api.routes import _accounting_validate_payment_bank_evidence

    invoice = SimpleNamespace(invoice_type="payable", branch_id=None)
    account = SimpleNamespace(id=3)
    membership = SimpleNamespace(organization_id=4, branch_scope="*", _effective_permissions={"manage"})
    payload = SimpleNamespace(bank_statement_line_id=None, amount=Decimal("125.00"),
                              payment_date=date(2026, 11, 19), reference="PAY-001")
    with pytest.raises(HTTPException) as missing:
        _accounting_validate_payment_bank_evidence(object(), membership, invoice, account, payload)
    assert missing.value.status_code == 409


def test_supplier_invoice_payment_requires_matching_unmatched_bank_evidence():
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.api.routes import _accounting_validate_payment_bank_evidence
    from app.core.models import AccountingBankStatementLine, AccountingBankStatement, AccountingBankMatchAllocation

    bank_line = SimpleNamespace(
        id=10, statement_id=7, bank_account_id=3, matched_journal_line_id=None,
        amount=Decimal("-125.00"), transaction_date=datetime(2026, 11, 19, tzinfo=timezone.utc),
        reference="PAY-001",
    )
    statement = SimpleNamespace(bank_account_id=3, branch_id=None)
    allocation_exists = {"value": False}
    class Query:
        def __init__(self, model): self.model=model
        def filter_by(self, **kwargs): return self
        def with_for_update(self): return self
        def first(self):
            if self.model is AccountingBankStatementLine: return bank_line
            if self.model is AccountingBankStatement: return statement
            if self.model is AccountingBankMatchAllocation.id:
                return SimpleNamespace(id=1) if allocation_exists["value"] else None
            return None
    class DB:
        def query(self, model): return Query(model)
    membership = SimpleNamespace(organization_id=4, branch_scope=None, _effective_permissions={"manage"})
    invoice = SimpleNamespace(invoice_type="payable", branch_id=None)
    account = SimpleNamespace(id=3)
    payload = SimpleNamespace(bank_statement_line_id=10, amount=Decimal("125.00"),
                              payment_date=date(2026, 11, 19), reference="pay-001")
    assert _accounting_validate_payment_bank_evidence(DB(), membership, invoice, account, payload) is bank_line
    allocation_exists["value"] = True
    with pytest.raises(HTTPException) as allocated:
        _accounting_validate_payment_bank_evidence(DB(), membership, invoice, account, payload)
    assert allocated.value.status_code == 409
    allocation_exists["value"] = False
    bank_line.matched_journal_line_id = 99
    with pytest.raises(HTTPException) as duplicate:
        _accounting_validate_payment_bank_evidence(DB(), membership, invoice, account, payload)
    assert duplicate.value.status_code == 409


def test_unmatched_bank_evidence_route_is_registered():
    assert "/api/v1/accounting/bank-statements/unmatched" in app.openapi()["paths"]
    assert "bank_account_id" in {
        item["name"] for item in app.openapi()["paths"]["/api/v1/accounting/bank-statements/unmatched"]["get"]["parameters"]
    }


def test_invoice_posting_rejects_self_approved_legacy_records():
    from types import SimpleNamespace
    from app.api.routes import _accounting_assert_invoice_approved

    with pytest.raises(HTTPException) as exc:
        _accounting_assert_invoice_approved(
            SimpleNamespace(status="approved", submitted_by=7, approver_user_id=7)
        )
    assert exc.value.status_code == 409


def test_invoice_posting_rejects_creator_as_approver():
    from types import SimpleNamespace
    from app.api.routes import _accounting_assert_invoice_approved

    with pytest.raises(HTTPException) as exc:
        _accounting_assert_invoice_approved(
            SimpleNamespace(status="approved", submitted_by=2, approver_user_id=3),
            SimpleNamespace(created_by=3),
        )
    assert exc.value.status_code == 409



def test_bank_statement_import_match_and_reconcile_commit_audit_atomically():
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from app.core.models import (
        AuditEvent, AccountingBankStatement, AccountingBankStatementLine,
    )
    from app.core.schemas import AccountingBankStatementIn, AccountingBankMatchIn

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org = Organization(name="Finance E2E Tenant", slug="finance-e2e-tenant", currency="KES")
            user = User(email="finance-e2e@example.test", password_hash="unused")
            db.add_all([org, user])
            db.flush()

            bank = AccountingAccount(
                organization_id=org.id, code="1000", name="Bank",
                account_type="asset", created_by=user.id, is_active=True,
            )
            revenue = AccountingAccount(
                organization_id=org.id, code="4000", name="Revenue",
                account_type="revenue", created_by=user.id, is_active=True,
            )
            db.add_all([bank, revenue])
            db.flush()

            entry_date = datetime(2026, 11, 5, tzinfo=timezone.utc)
            journal = AccountingJournal(
                organization_id=org.id, journal_number="JRN-FIN-E2E-001",
                reference="DEP-001", memo="Customer receipt",
                status="posted", entry_date=entry_date, created_by=user.id,
                posted_by=user.id, posted_at=entry_date,
            )
            db.add(journal)
            db.flush()
            db.add_all([
                AccountingJournalLine(
                    organization_id=org.id, journal_id=journal.id, account_id=bank.id,
                    description="Bank receipt", debit=Decimal("125.00"), credit=Decimal("0.00"),
                ),
                AccountingJournalLine(
                    organization_id=org.id, journal_id=journal.id, account_id=revenue.id,
                    description="Revenue", debit=Decimal("0.00"), credit=Decimal("125.00"),
                ),
            ])
            db.commit()

            membership = SimpleNamespace(
                organization_id=org.id, branch_scope=None,
                _effective_permissions={"manage"},
            )
            audit_commits = []

            def require_audit_in_same_commit(session):
                pending = [row for row in session.new if isinstance(row, AuditEvent)]
                assert pending, "Finance state changes must include their audit event in the same commit"
                audit_commits.append(pending[0].action)

            event.listen(db, "before_commit", require_audit_in_same_commit)
            imported = accounting_routes.import_accounting_bank_statement(
                AccountingBankStatementIn(
                    bank_account_id=bank.id, statement_reference="BANK-E2E-001",
                    start_date="2026-11-01", end_date="2026-11-30",
                    opening_balance="0.00", closing_balance="125.00",
                    lines=[{
                        "transaction_date": "2026-11-05",
                        "description": "Customer deposit", "reference": "DEP-001",
                        "amount": "125.00",
                    }],
                ),
                membership=membership, user=user, db=db,
            )
            statement_id = imported["id"]
            statement_line = db.query(AccountingBankStatementLine).filter_by(
                statement_id=statement_id, organization_id=org.id,
            ).one()
            bank_line = db.query(AccountingJournalLine).filter_by(
                journal_id=journal.id, account_id=bank.id,
            ).one()

            matched = accounting_routes.match_accounting_bank_statement_line(
                statement_id,
                AccountingBankMatchIn(
                    statement_line_id=statement_line.id,
                    journal_line_id=bank_line.id,
                ),
                membership=membership, user=user, db=db,
            )
            assert matched["status"] == "matched"

            reconciled = accounting_routes.reconcile_accounting_bank_statement(
                statement_id, membership=membership, user=user, db=db,
            )
            assert reconciled["status"] == "reconciled"
            assert Decimal(reconciled["closing_balance"]) == Decimal("125.00")
            assert audit_commits == [
                "accounting.bank_statement.imported",
                "accounting.bank_statement.line_matched",
                "accounting.bank_statement.reconciled",
            ]
            persisted = db.query(AuditEvent).filter(
                AuditEvent.organization_id == org.id,
                AuditEvent.action.in_(audit_commits),
            ).all()
            assert len(persisted) == 3
            assert db.query(AccountingBankStatement).filter_by(
                id=statement_id, status="reconciled",
            ).one()
    finally:
        engine.dispose()



def test_customer_invoice_payment_and_journal_commit_audit_atomically():
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from app.core.models import AuditEvent

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org = Organization(name="Receivables E2E Tenant", slug="receivables-e2e-tenant", currency="KES")
            user = User(email="receivables-e2e@example.test", password_hash="unused")
            db.add_all([org, user])
            db.flush()

            cash = AccountingAccount(
                organization_id=org.id, code="1000", name="Cash at Bank",
                account_type="asset", created_by=user.id, is_active=True,
            )
            receivables = AccountingAccount(
                organization_id=org.id, code="1100", name="Trade Receivables",
                account_type="asset", created_by=user.id, is_active=True,
            )
            db.add_all([cash, receivables])
            db.flush()

            invoice = AccountingInvoice(
                organization_id=org.id, invoice_type="receivable",
                invoice_number="INV-RECEIPT-E2E-001",
                issue_date=datetime(2026, 11, 1, tzinfo=timezone.utc),
                due_date=datetime(2026, 11, 30, tzinfo=timezone.utc),
                currency="KES", control_account_id=receivables.id,
                subtotal=Decimal("125.00"), tax_total=Decimal("0.00"),
                total=Decimal("125.00"), amount_paid=Decimal("0.00"),
                status="posted", created_by=user.id,
            )
            db.add(invoice)
            db.commit()

            membership = SimpleNamespace(
                organization_id=org.id, branch_scope=None,
                _effective_permissions={"create"},
            )
            audit_commits = []

            def require_payment_audit_in_same_commit(session):
                pending = [
                    row for row in session.new
                    if isinstance(row, AuditEvent) and row.action == "accounting.invoice.payment"
                ]
                assert pending, "Invoice payment and its audit event must share one commit"
                audit_commits.append(pending[0].action)

            event.listen(db, "before_commit", require_payment_audit_in_same_commit)
            result = accounting_routes.record_accounting_invoice_payment(
                invoice.id,
                AccountingInvoicePaymentIn(
                    payment_account_id=cash.id, amount="125.00",
                    payment_date="2026-11-10", reference="RCPT-E2E-001",
                    idempotency_key="receivable-payment-e2e-001",
                ),
                membership=membership, user=user, db=db,
            )

            db.refresh(invoice)
            assert result["status"] == "paid"
            assert result["amount_paid"] == "125.00"
            assert invoice.status == "paid"
            assert db.query(AccountingInvoicePayment).filter_by(
                organization_id=org.id, invoice_id=invoice.id,
            ).count() == 1
            payment_journal = db.query(AccountingJournal).filter_by(
                id=result["journal_id"], organization_id=org.id,
            ).one()
            assert payment_journal.status == "posted"
            totals = db.query(
                AccountingJournalLine.debit, AccountingJournalLine.credit,
            ).filter_by(journal_id=payment_journal.id).all()
            assert sum((row.debit for row in totals), Decimal("0.00")) == Decimal("125.00")
            assert sum((row.credit for row in totals), Decimal("0.00")) == Decimal("125.00")
            assert audit_commits == ["accounting.invoice.payment"]
            assert db.query(AuditEvent).filter_by(
                organization_id=org.id, action="accounting.invoice.payment",
                resource_id=str(invoice.id),
            ).count() == 1
    finally:
        engine.dispose()


def test_invoice_to_payment_http_workflow_enforces_approval_tenant_permissions_and_atomic_ledger():
    """Exercise invoice creation through the HTTP API using an isolated SQLite database."""
    from fastapi.testclient import TestClient
    from types import SimpleNamespace
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.core.database import get_db
    from app.core.models import AuditEvent, AccountingInvoiceApproval
    from app.core.security import current_user
    from app.core.tenancy import active_membership

    test_database_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if test_database_url:
        engine = create_engine(test_database_url, pool_pre_ping=True)
    else:
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False,
    )
    db = TestingSession()
    creator = User(email="invoice-creator@example.test", full_name="Invoice Creator", password_hash="x")
    reviewer = User(email="invoice-reviewer@example.test", full_name="Independent Reviewer", password_hash="x")
    other_user = User(email="invoice-other@example.test", full_name="Other Tenant User", password_hash="x")
    org = Organization(name="Invoice Workflow Test", slug="invoice-workflow-test", industry="general", currency="KES")
    other_org = Organization(name="Other Invoice Tenant", slug="other-invoice-tenant", industry="general", currency="KES")
    db.add_all([creator, reviewer, other_user, org, other_org])
    db.flush()
    org.owner_user_id = creator.id
    contact = CRMContact(
        organization_id=org.id, full_name="Test Customer",
        email="customer@invoice-test.example", created_by=creator.id,
    )
    control = AccountingAccount(
        organization_id=org.id, code="1100", name="Trade Receivables",
        account_type="asset", created_by=creator.id, is_active=True,
    )
    revenue = AccountingAccount(
        organization_id=org.id, code="4000", name="Service Revenue",
        account_type="revenue", created_by=creator.id, is_active=True,
    )
    cash = AccountingAccount(
        organization_id=org.id, code="1000", name="Cash at Bank",
        account_type="asset", created_by=creator.id, is_active=True,
    )
    db.add_all([contact, control, revenue, cash])
    db.commit()
    org_id, other_org_id = org.id, other_org.id
    contact_id, control_id, revenue_id, cash_id = contact.id, control.id, revenue.id, cash.id
    state = {
        "user": creator,
        "membership": SimpleNamespace(organization_id=org_id, role="org_admin", branch_scope="*"),
    }
    db.close()

    def override_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = lambda: state["user"]
    app.dependency_overrides[active_membership] = lambda: state["membership"]

    invoice_payload = {
        "invoice_type": "receivable",
        "contact_id": contact_id,
        "invoice_number": "INV-HTTP-E2E-001",
        "issue_date": "2026-11-10",
        "due_date": "2026-12-10",
        "currency": "KES",
        "control_account_id": control_id,
        "lines": [{
            "account_id": revenue_id,
            "description": "Professional services",
            "quantity": "2",
            "unit_price": "500.00",
            "tax_rate": "0",
        }],
    }
    try:
        with TestClient(app) as client:
            # A user without create permission cannot create invoices.
            state["membership"] = SimpleNamespace(
                organization_id=org_id, role="viewer", branch_scope="*",
            )
            denied_create = client.post("/api/v1/accounting/invoices", json=invoice_payload)
            assert denied_create.status_code == 403

            state["membership"] = SimpleNamespace(
                organization_id=org_id, role="org_admin", branch_scope="*",
            )
            created = client.post("/api/v1/accounting/invoices", json=invoice_payload)
            assert created.status_code == 201, created.text
            invoice_id = created.json()["id"]
            assert created.json()["status"] == "draft"
            assert created.json()["total"] == "1000.00"

            # Replaying the same invoice request cannot create a second invoice.
            duplicate_invoice = client.post("/api/v1/accounting/invoices", json=invoice_payload)
            assert duplicate_invoice.status_code == 409
            duplicate_check = TestingSession()
            assert duplicate_check.query(AccountingInvoice).filter_by(
                organization_id=org_id, invoice_number=invoice_payload["invoice_number"],
            ).count() == 1
            duplicate_check.close()

            # Submit for review; the creator is forbidden from approving their own invoice.
            submitted = client.post(f"/api/v1/accounting/invoices/{invoice_id}/submit-for-approval")
            assert submitted.status_code == 200, submitted.text
            self_approval = client.post(
                f"/api/v1/accounting/invoices/{invoice_id}/approval-decision",
                json={"decision": "approved", "note": "Attempted self-approval"},
            )
            assert self_approval.status_code == 409

            # An independent reviewer may approve. Posting is separately permission-gated.
            state["user"] = reviewer
            state["membership"] = SimpleNamespace(
                organization_id=org_id, role="accountant", branch_scope="*",
            )
            denied_post = client.post(f"/api/v1/accounting/invoices/{invoice_id}/post")
            assert denied_post.status_code == 403
            state["membership"] = SimpleNamespace(
                organization_id=org_id, role="org_admin", branch_scope="*",
            )

            approved = client.post(
                f"/api/v1/accounting/invoices/{invoice_id}/approval-decision",
                json={"decision": "approved", "note": "Invoice and supporting records checked"},
            )
            assert approved.status_code == 200, approved.text
            assert approved.json()["approver_user_id"] == reviewer.id

            # Verify a legacy/corrupt approval row cannot bypass creator separation at posting.
            check = TestingSession()
            approval = check.query(AccountingInvoiceApproval).filter_by(invoice_id=invoice_id).one()
            approval.approver_user_id = creator.id
            check.commit()
            check.close()
            blocked_legacy_post = client.post(f"/api/v1/accounting/invoices/{invoice_id}/post")
            assert blocked_legacy_post.status_code == 409

            # Restore the independent reviewer and post successfully.
            check = TestingSession()
            approval = check.query(AccountingInvoiceApproval).filter_by(invoice_id=invoice_id).one()
            approval.approver_user_id = reviewer.id
            check.commit()
            check.close()
            posted = client.post(f"/api/v1/accounting/invoices/{invoice_id}/post")
            assert posted.status_code == 200, posted.text
            assert posted.json()["status"] == "posted"
            journal_id = posted.json()["journal_id"]

            check = TestingSession()
            invoice = check.query(AccountingInvoice).filter_by(id=invoice_id, organization_id=org_id).one()
            journal = check.query(AccountingJournal).filter_by(id=journal_id, organization_id=org_id).one()
            journal_lines = check.query(AccountingJournalLine).filter_by(journal_id=journal_id).all()
            assert invoice.status == "posted" and invoice.journal_id == journal.id
            assert journal.status == "posted"
            assert sum((Decimal(line.debit) for line in journal_lines), Decimal("0.00")) == Decimal("1000.00")
            assert sum((Decimal(line.credit) for line in journal_lines), Decimal("0.00")) == Decimal("1000.00")
            assert check.query(AccountingInvoiceLine).filter_by(invoice_id=invoice_id).count() == 1
            check.close()

            # An unauthorized user cannot record a receipt.
            state["membership"] = SimpleNamespace(
                organization_id=org_id, role="viewer", branch_scope="*",
            )
            denied_payment = client.post(
                f"/api/v1/accounting/invoices/{invoice_id}/payments",
                json={
                    "payment_account_id": cash_id, "amount": "1000.00",
                    "payment_date": "2026-11-12", "reference": "RCPT-HTTP-001",
                    "idempotency_key": "http-payment-e2e-001",
                },
            )
            assert denied_payment.status_code == 403

            # A different tenant cannot discover or mutate this invoice.
            state["membership"] = SimpleNamespace(
                organization_id=other_org_id, role="org_admin", branch_scope="*",
            )
            wrong_tenant = client.post(
                f"/api/v1/accounting/invoices/{invoice_id}/payments",
                json={
                    "payment_account_id": cash_id, "amount": "1000.00",
                    "payment_date": "2026-11-12", "reference": "RCPT-HTTP-001",
                    "idempotency_key": "http-payment-other-001",
                },
            )
            assert wrong_tenant.status_code == 404
            wrong_tenant_read = client.get(f"/api/v1/accounting/invoices/{invoice_id}/approval")
            assert wrong_tenant_read.status_code == 404

            # Return to the invoice tenant and pay the exact balance.
            state["membership"] = SimpleNamespace(
                organization_id=org_id, role="org_admin", branch_scope="*",
            )
            first_payment_payload = {
                "payment_account_id": cash_id,
                "amount": "600.00",
                "payment_date": "2026-11-12",
                "reference": "RCPT-HTTP-001",
                "idempotency_key": "http-payment-e2e-001",
            }
            first_payment = client.post(
                f"/api/v1/accounting/invoices/{invoice_id}/payments", json=first_payment_payload,
            )
            assert first_payment.status_code == 201, first_payment.text
            assert first_payment.json()["status"] == "partially_paid"
            assert first_payment.json()["amount_paid"] == "600.00"
            assert first_payment.json()["balance"] == "400.00"

            # An amount above the outstanding balance is rejected without side effects.
            overpayment = client.post(
                f"/api/v1/accounting/invoices/{invoice_id}/payments",
                json={**first_payment_payload, "amount": "400.01", "idempotency_key": "http-payment-over-001"},
            )
            assert overpayment.status_code == 422

            final_payment_payload = {
                **first_payment_payload,
                "amount": "400.00",
                "reference": "RCPT-HTTP-002",
                "idempotency_key": "http-payment-e2e-002",
            }
            payment = client.post(
                f"/api/v1/accounting/invoices/{invoice_id}/payments", json=final_payment_payload,
            )
            assert payment.status_code == 201, payment.text
            payment_data = payment.json()
            assert payment_data["status"] == "paid"
            assert payment_data["amount_paid"] == "1000.00"
            assert payment_data["balance"] == "0.00"

            # Exact replay remains successful even after the invoice has become paid.
            replay = client.post(
                f"/api/v1/accounting/invoices/{invoice_id}/payments", json=first_payment_payload,
            )
            assert replay.status_code == 201, replay.text
            assert replay.json()["status"] == "already_applied"
            assert replay.json()["journal_id"] == first_payment.json()["journal_id"]

            # A new payment request against the settled invoice is rejected.
            settled_overpayment = client.post(
                f"/api/v1/accounting/invoices/{invoice_id}/payments",
                json={**final_payment_payload, "amount": "0.01", "idempotency_key": "http-payment-over-002"},
            )
            assert settled_overpayment.status_code == 409

            check = TestingSession()
            invoice = check.query(AccountingInvoice).filter_by(id=invoice_id, organization_id=org_id).one()
            payment_rows = check.query(AccountingInvoicePayment).filter_by(
                organization_id=org_id, invoice_id=invoice_id,
            ).all()
            payment_journal = check.query(AccountingJournal).filter_by(
                id=payment_data["journal_id"], organization_id=org_id,
            ).one()
            payment_lines = check.query(AccountingJournalLine).filter_by(
                journal_id=payment_journal.id,
            ).all()
            assert invoice.status == "paid"
            assert Decimal(invoice.amount_paid) == Decimal("1000.00")
            assert len(payment_rows) == 2
            assert sum((Decimal(row.amount) for row in payment_rows), Decimal("0.00")) == Decimal("1000.00")
            assert {Decimal(row.amount) for row in payment_rows} == {Decimal("600.00"), Decimal("400.00")}
            assert len({row.idempotency_key for row in payment_rows}) == 2
            assert {row.journal_id for row in payment_rows} == {
                first_payment.json()["journal_id"], payment_journal.id,
            }
            assert payment_journal.status == "posted"
            assert sum((Decimal(line.debit) for line in payment_lines), Decimal("0.00")) == Decimal("1000.00")
            assert sum((Decimal(line.credit) for line in payment_lines), Decimal("0.00")) == Decimal("1000.00")
            audit_actions = {
                row.action for row in check.query(AuditEvent).filter_by(
                    organization_id=org_id, resource_id=str(invoice_id),
                ).all()
            }
            assert {
                "accounting.invoice.created",
                "accounting.invoice.submitted_for_approval",
                "accounting.invoice.approval_approved",
                "accounting.invoice.posted",
                "accounting.invoice.payment",
            }.issubset(audit_actions)
            payment_audit_count = check.query(AuditEvent).filter_by(
                organization_id=org_id, action="accounting.invoice.payment",
                resource_id=str(invoice_id),
            ).count()
            assert payment_audit_count == len(payment_rows) == 2

            invoice_journal_lines = check.query(AccountingJournalLine).filter_by(
                journal_id=invoice.journal_id,
            ).all()
            payment_journal_ids = sorted({row.journal_id for row in payment_rows})
            payment_journal_evidence = []
            for payment_journal_id in payment_journal_ids:
                journal = check.query(AccountingJournal).filter_by(
                    id=payment_journal_id, organization_id=org_id,
                ).one()
                lines = check.query(AccountingJournalLine).filter_by(
                    journal_id=payment_journal_id,
                ).all()
                debit_total = sum((Decimal(line.debit) for line in lines), Decimal("0.00"))
                credit_total = sum((Decimal(line.credit) for line in lines), Decimal("0.00"))
                assert journal.status == "posted"
                assert debit_total == credit_total
                payment_journal_evidence.append({
                    "journal_id": journal.id,
                    "status": journal.status,
                    "debits": str(debit_total),
                    "credits": str(credit_total),
                })

            evidence = {
                "test": "invoice_to_payment_http_workflow",
                "database_backend": check.bind.dialect.name,
                "invoice": {
                    "id": invoice.id,
                    "number": invoice.invoice_number,
                    "status": invoice.status,
                    "total": str(invoice.total),
                    "amount_paid": str(invoice.amount_paid),
                    "balance": str(Decimal(invoice.total) - Decimal(invoice.amount_paid)),
                    "journal_id": invoice.journal_id,
                    "journal_debits": str(sum((Decimal(line.debit) for line in invoice_journal_lines), Decimal("0.00"))),
                    "journal_credits": str(sum((Decimal(line.credit) for line in invoice_journal_lines), Decimal("0.00"))),
                    "duplicate_create_http_status": 409,
                },
                "payments": [
                    {
                        "id": row.id,
                        "amount": str(row.amount),
                        "journal_id": row.journal_id,
                        "idempotency_key": row.idempotency_key,
                    }
                    for row in payment_rows
                ],
                "payment_journals": payment_journal_evidence,
                "payment_audit_events": payment_audit_count,
                "duplicate_payment_replay": "already_applied",
                "overpayment_http_status": overpayment.status_code,
                "unauthorized_payment_http_status": denied_payment.status_code,
                "wrong_tenant_payment_http_status": wrong_tenant.status_code,
                "rejected_invoice_post_http_status": rejected_post.status_code,
            }
            evidence_dir = Path("artifacts")
            evidence_dir.mkdir(parents=True, exist_ok=True)
            (evidence_dir / "invoice-lifecycle-evidence.json").write_text(
                json.dumps(evidence, indent=2), encoding="utf-8",
            )
            check.close()

            # A rejected invoice cannot be posted or paid.
            state["user"] = creator
            rejected_payload = {**invoice_payload, "invoice_number": "INV-HTTP-REJECT-001"}
            rejected_create = client.post("/api/v1/accounting/invoices", json=rejected_payload)
            assert rejected_create.status_code == 201, rejected_create.text
            rejected_id = rejected_create.json()["id"]
            state["user"] = creator
            client.post(f"/api/v1/accounting/invoices/{rejected_id}/submit-for-approval")
            state["user"] = reviewer
            rejected = client.post(
                f"/api/v1/accounting/invoices/{rejected_id}/approval-decision",
                json={"decision": "rejected", "note": "Supporting documents are incomplete"},
            )
            assert rejected.status_code == 200, rejected.text
            rejected_post = client.post(f"/api/v1/accounting/invoices/{rejected_id}/post")
            assert rejected_post.status_code == 409

    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_user, None)
        app.dependency_overrides.pop(active_membership, None)
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_bank_allocation_api_supports_split_matches_replay_and_overallocation_guards():
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from sqlalchemy.orm import Session
    from app.api.routes import (
        allocate_accounting_bank_statement_line,
        accounting_bank_statement_match_candidates,
        import_accounting_bank_statement,
        reconcile_accounting_bank_statement,
    )
    from app.core.models import (
        AccountingBankMatchAllocation, AccountingBankStatement, AccountingBankStatementLine,
    )
    from app.core.schemas import AccountingBankAllocationIn, AccountingBankStatementIn

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org = Organization(name="Bank Allocation Tenant", slug="bank-allocation-tenant", currency="KES")
            user = User(email="bank-allocation@example.test", password_hash="unused")
            db.add_all([org, user])
            db.flush()
            bank = AccountingAccount(
                organization_id=org.id, code="1000", name="Operating Bank",
                account_type="asset", created_by=user.id, is_active=True,
            )
            revenue = AccountingAccount(
                organization_id=org.id, code="4000", name="Revenue",
                account_type="revenue", created_by=user.id, is_active=True,
            )
            db.add_all([bank, revenue])
            db.flush()
            entry_date = datetime(2026, 11, 5, tzinfo=timezone.utc)
            bank_journal_lines = []
            for index, amount in enumerate(("60.00", "40.00", "100.00"), start=1):
                journal = AccountingJournal(
                    organization_id=org.id, journal_number=f"JRN-ALLOC-{index}",
                    reference=f"ALLOC-{index}", memo="Bank allocation acceptance",
                    status="posted", entry_date=entry_date, created_by=user.id,
                    posted_by=user.id, posted_at=entry_date,
                )
                db.add(journal)
                db.flush()
                bank_line = AccountingJournalLine(
                    organization_id=org.id, journal_id=journal.id, account_id=bank.id,
                    description=f"Bank deposit {index}", debit=Decimal(amount), credit=Decimal("0.00"),
                )
                db.add_all([bank_line, AccountingJournalLine(
                    organization_id=org.id, journal_id=journal.id, account_id=revenue.id,
                    description=f"Revenue {index}", debit=Decimal("0.00"), credit=Decimal(amount),
                )])
                db.flush()
                bank_journal_lines.append(bank_line)
            db.commit()

            membership = SimpleNamespace(
                organization_id=org.id, branch_scope=None, _effective_permissions={"manage", "read"},
            )
            imported = import_accounting_bank_statement(
                AccountingBankStatementIn(
                    bank_account_id=bank.id, statement_reference="BANK-ALLOC-001",
                    start_date="2026-11-01", end_date="2026-11-30",
                    opening_balance="0.00", closing_balance="200.00",
                    lines=[
                        {"transaction_date":"2026-11-05","description":"Combined receipt",
                         "reference":"COMBINED-001","amount":"100.00"},
                        {"transaction_date":"2026-11-05","description":"First split receipt",
                         "reference":"SPLIT-001","amount":"35.00"},
                        {"transaction_date":"2026-11-05","description":"Second split receipt",
                         "reference":"SPLIT-002","amount":"65.00"},
                    ],
                ), membership=membership, user=user, db=db,
            )
            statement_id = imported["id"]
            statement_lines = db.query(AccountingBankStatementLine).filter_by(
                organization_id=org.id, statement_id=statement_id,
            ).order_by(AccountingBankStatementLine.line_number).all()
            candidates = accounting_bank_statement_match_candidates(
                statement_id, membership=membership, db=db,
            )
            assert {item["available_amount"] for item in candidates} == {"60.00", "40.00", "100.00"}

            first_payload = AccountingBankAllocationIn(
                statement_line_id=statement_lines[0].id, journal_line_id=bank_journal_lines[0].id,
                amount=Decimal("60.00"), idempotency_key="allocation-combined-060",
            )
            first = allocate_accounting_bank_statement_line(
                statement_id, first_payload, membership=membership, user=user, db=db,
            )
            assert first["status"] == "allocated"
            replay = allocate_accounting_bank_statement_line(
                statement_id, first_payload, membership=membership, user=user, db=db,
            )
            assert replay["status"] == "already_applied"

            allocate_accounting_bank_statement_line(
                statement_id, AccountingBankAllocationIn(
                    statement_line_id=statement_lines[0].id, journal_line_id=bank_journal_lines[1].id,
                    amount=Decimal("40.00"), idempotency_key="allocation-combined-040",
                ), membership=membership, user=user, db=db,
            )
            # One posted journal line is split across two different statement lines.
            allocate_accounting_bank_statement_line(
                statement_id, AccountingBankAllocationIn(
                    statement_line_id=statement_lines[1].id, journal_line_id=bank_journal_lines[2].id,
                    amount=Decimal("35.00"), idempotency_key="allocation-split-035",
                ), membership=membership, user=user, db=db,
            )
            allocate_accounting_bank_statement_line(
                statement_id, AccountingBankAllocationIn(
                    statement_line_id=statement_lines[2].id, journal_line_id=bank_journal_lines[2].id,
                    amount=Decimal("65.00"), idempotency_key="allocation-split-065",
                ), membership=membership, user=user, db=db,
            )

            with pytest.raises(HTTPException) as overallocated:
                allocate_accounting_bank_statement_line(
                    statement_id, AccountingBankAllocationIn(
                        statement_line_id=statement_lines[0].id, journal_line_id=bank_journal_lines[0].id,
                        amount=Decimal("0.01"), idempotency_key="allocation-over-001",
                    ), membership=membership, user=user, db=db,
                )
            assert overallocated.value.status_code == 409

            allocations = db.query(AccountingBankMatchAllocation).filter_by(
                organization_id=org.id, statement_id=statement_id,
            ).all()
            assert len(allocations) == 4
            assert all(line.matched_journal_line_id is None for line in statement_lines)
            reconciled = reconcile_accounting_bank_statement(
                statement_id, membership=membership, user=user, db=db,
            )
            assert reconciled["status"] == "reconciled"
            assert Decimal(reconciled["closing_balance"]) == Decimal("200.00")
            persisted = db.query(AccountingBankStatement).filter_by(
                id=statement_id, organization_id=org.id,
            ).one()
            assert persisted.status == "reconciled"
    finally:
        engine.dispose()
