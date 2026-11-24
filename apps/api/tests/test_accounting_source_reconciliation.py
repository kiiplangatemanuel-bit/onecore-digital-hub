from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import (
    AccountingAccount, AccountingInvoice, AccountingJournal, AccountingJournalLine,
    Membership, Organization, User,
)
from app.api.accounting_source_reconciliation import accounting_source_reconciliation
from app.main import app


def test_source_to_gl_report_checks_invoice_journal_and_control_account():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            organization = Organization(name="Reconciliation tenant", slug="reconciliation-tenant", currency="KES")
            user = User(email="reconciliation@example.test", password_hash="unused")
            db.add_all([organization, user])
            db.flush()
            membership = Membership(
                user_id=user.id, organization_id=organization.id, role="org_admin",
                is_active=True, branch_scope="*",
            )
            receivables = AccountingAccount(
                organization_id=organization.id, code="1100", name="Receivables",
                account_type="asset", created_by=user.id, is_active=True,
            )
            revenue = AccountingAccount(
                organization_id=organization.id, code="4000", name="Revenue",
                account_type="revenue", created_by=user.id, is_active=True,
            )
            db.add_all([membership, receivables, revenue])
            db.flush()
            journal = AccountingJournal(
                organization_id=organization.id, branch_id=None, journal_number="AR-001",
                reference="INV-001", memo="Receivable invoice", status="posted",
                entry_date=datetime(2026, 11, 10, tzinfo=timezone.utc),
                created_by=user.id, posted_by=user.id,
                posted_at=datetime(2026, 11, 10, tzinfo=timezone.utc),
            )
            db.add(journal)
            db.flush()
            db.add_all([
                AccountingJournalLine(
                    organization_id=organization.id, journal_id=journal.id,
                    account_id=receivables.id, branch_id=None, description="AR",
                    debit=Decimal("100.00"), credit=Decimal("0.00"),
                ),
                AccountingJournalLine(
                    organization_id=organization.id, journal_id=journal.id,
                    account_id=revenue.id, branch_id=None, description="Revenue",
                    debit=Decimal("0.00"), credit=Decimal("100.00"),
                ),
            ])
            invoice = AccountingInvoice(
                organization_id=organization.id, branch_id=None, invoice_type="receivable",
                invoice_number="INV-001",
                issue_date=datetime(2026, 11, 10, tzinfo=timezone.utc),
                due_date=datetime(2026, 12, 10, tzinfo=timezone.utc),
                currency="KES", control_account_id=receivables.id,
                subtotal=Decimal("100.00"), tax_total=Decimal("0.00"),
                total=Decimal("100.00"), amount_paid=Decimal("0.00"),
                status="posted", journal_id=journal.id, created_by=user.id,
            )
            db.add(invoice)
            db.commit()

            result = accounting_source_reconciliation(
                start_date=None, end_date=None, membership=membership, db=db,
            )
            assert result["summary"]["sources_checked"] == 1
            assert result["summary"]["ready"] is True
            row = result["results"][0]
            assert row["source_type"] == "receivable_invoice"
            assert row["status"] == "reconciled"
            assert row["control_variance"] == "0.00"
    finally:
        engine.dispose()


def test_source_to_gl_route_is_registered():
    assert "/api/v1/accounting/source-reconciliation" in app.openapi()["paths"]
