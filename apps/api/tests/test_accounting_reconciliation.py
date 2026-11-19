from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import (
    User, Organization, AccountingAccount, AccountingJournal, AccountingJournalLine,
)
from app.services.accounting_reconciliation import reconcile_posted_journal


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, AccountingAccount.__table__,
        AccountingJournal.__table__, AccountingJournalLine.__table__,
    ])
    return engine


def test_shared_reconciliation_accepts_balanced_tenant_owned_posted_journal():
    engine = _session()
    with Session(engine) as db:
        org = Organization(name="Tenant A", slug="tenant-a")
        db.add(org)
        db.flush()
        user = User(email="finance@example.com", full_name="Finance", password_hash="unused")
        db.add(user)
        db.flush()
        debit = AccountingAccount(organization_id=org.id, code="1000", name="Cash",
                                  account_type="asset", created_by=user.id)
        credit = AccountingAccount(organization_id=org.id, code="4000", name="Revenue",
                                   account_type="income", created_by=user.id)
        db.add_all([debit, credit])
        db.flush()
        journal = AccountingJournal(
            organization_id=org.id, journal_number="JRN-1", reference="TEST-1",
            memo="Test", status="posted", entry_date=datetime.now(timezone.utc),
            created_by=user.id, posted_by=user.id, posted_at=datetime.now(timezone.utc),
        )
        db.add(journal)
        db.flush()
        db.add_all([
            AccountingJournalLine(organization_id=org.id, journal_id=journal.id,
                account_id=debit.id, description="Cash", debit=Decimal("25.00"), credit=Decimal("0.00")),
            AccountingJournalLine(organization_id=org.id, journal_id=journal.id,
                account_id=credit.id, description="Revenue", debit=Decimal("0.00"), credit=Decimal("25.00")),
        ])
        db.flush()
        result = reconcile_posted_journal(
            db, organization_id=org.id, journal_id=journal.id,
            expected_total=Decimal("25.00"), expected_accounts={debit.id, credit.id},
        )
        assert result["matched"] is True
        assert result["debit"] == result["credit"] == Decimal("25.00")
    engine.dispose()


def test_shared_reconciliation_rejects_cross_tenant_journal_and_wrong_branch():
    engine = _session()
    with Session(engine) as db:
        org_a = Organization(name="A", slug="a")
        org_b = Organization(name="B", slug="b")
        db.add_all([org_a, org_b])
        db.flush()
        user = User(email="finance@example.com", full_name="Finance", password_hash="unused")
        db.add(user)
        db.flush()
        account = AccountingAccount(organization_id=org_a.id, code="1000", name="Cash",
                                    account_type="asset", created_by=user.id)
        db.add(account)
        db.flush()
        journal = AccountingJournal(
            organization_id=org_a.id, journal_number="JRN-2", reference="TEST-2",
            memo="Test", status="posted", entry_date=datetime.now(timezone.utc),
            created_by=user.id, posted_by=user.id, posted_at=datetime.now(timezone.utc),
        )
        db.add(journal)
        db.flush()
        db.add(AccountingJournalLine(organization_id=org_a.id, journal_id=journal.id,
            account_id=account.id, description="Cash", debit=Decimal("5.00"), credit=Decimal("5.00")))
        db.flush()
        foreign = reconcile_posted_journal(db, organization_id=org_b.id, journal_id=journal.id)
        wrong_branch = reconcile_posted_journal(
            db, organization_id=org_a.id, journal_id=journal.id, branch_id="branch-not-this-one",
        )
        assert foreign["matched"] is False and foreign["status"] == "journal_missing"
        assert wrong_branch["matched"] is False and wrong_branch["status"] == "branch_mismatch"
    engine.dispose()


def test_shared_reconciliation_rejects_unposted_or_unbalanced_journal():
    engine = _session()
    with Session(engine) as db:
        org = Organization(name="Tenant", slug="tenant")
        db.add(org)
        db.flush()
        user = User(email="finance@example.com", full_name="Finance", password_hash="unused")
        db.add(user)
        db.flush()
        account = AccountingAccount(organization_id=org.id, code="1000", name="Cash",
                                    account_type="asset", created_by=user.id)
        db.add(account)
        db.flush()
        journal = AccountingJournal(
            organization_id=org.id, journal_number="JRN-3", reference="TEST-3",
            memo="Test", status="draft", entry_date=datetime.now(timezone.utc), created_by=user.id,
        )
        db.add(journal)
        db.flush()
        db.add(AccountingJournalLine(organization_id=org.id, journal_id=journal.id,
            account_id=account.id, description="Cash", debit=Decimal("10.00"), credit=Decimal("0.00")))
        db.flush()
        result = reconcile_posted_journal(db, organization_id=org.id, journal_id=journal.id)
        assert result["matched"] is False and result["status"] == "journal_not_posted"
    engine.dispose()



def test_shared_reconciliation_rejects_journal_lines_from_another_branch():
    from types import SimpleNamespace
    from app.core.models import AccountingAccount, AccountingJournal, AccountingJournalLine

    journal = SimpleNamespace(id=9, status="posted", branch_id="branch-a")
    line = SimpleNamespace(
        branch_id="branch-b", account_id=3, debit=Decimal("10.00"), credit=Decimal("10.00")
    )

    class Query:
        def __init__(self, model):
            self.model = model
        def filter_by(self, **kwargs):
            return self
        def filter(self, *args, **kwargs):
            return self
        def first(self):
            return journal
        def all(self):
            return [line]

    class DB:
        def query(self, model):
            return Query(model)

    result = reconcile_posted_journal(
        DB(), organization_id=1, journal_id=9, branch_id="branch-a"
    )
    assert result["matched"] is False
    assert result["status"] == "line_branch_mismatch"
