from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.procurement_workflow_models import (
    ProcurementSettlement, ProcurementSettlementAllocation, ProcurementApprovalDelegation,
    ProcurementSupplierPortalToken, ProcurementInvoiceDiscrepancy,
    ProcurementSupplierStatement, ProcurementSupplierStatementLine,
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
    user = SimpleNamespace(id=1)

    with pytest.raises(HTTPException) as error:
        workflows.verify_supplier_settlement(
            41, SettlementVerifyIn(provider_reference="BANK-REF-VERIFIED-41"),
            membership, user, db,
        )
    assert error.value.status_code == 409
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
    user = SimpleNamespace(id=1)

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
    assert "target.supplier_id == statement.supplier_id" in matcher
    assert "Decimal(target.amount) != abs(Decimal(line.amount))" in matcher
    assert "target.payment_date.date() < statement.start_date.date()" in matcher
    assert "target.payment_date.date() > statement.end_date.date()" in matcher
