"""PostgreSQL accounting posting acceptance on an explicitly disposable database."""
import os
import hashlib
from datetime import date
from decimal import Decimal
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, func, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.models import (
    AccountingAccount, AccountingJournal, AccountingJournalLine, AuditEvent,
    Membership, Organization, User,
)
from app.core.schemas import AccountingJournalIn
from app.api import routes as accounting_routes


POSTGRES_URL = os.getenv("ONECORE_POSTGRES_ACCEPTANCE_URL", "").strip()
pytestmark = pytest.mark.skipif(
    not POSTGRES_URL.startswith(("postgresql://", "postgresql+psycopg://", "postgresql+psycopg2://")),
    reason="Requires the dedicated disposable PostgreSQL acceptance database",
)


def test_postgres_journal_requires_independent_approval_and_posts_balanced_once(monkeypatch):
    parsed = make_url(POSTGRES_URL)
    database_name = (parsed.database or "").lower()
    assert database_name == "onecore_test" or database_name.endswith(("_test", "_staging", "_acceptance")), (
        "Refusing accounting acceptance against a database not explicitly named test/staging/acceptance"
    )
    engine = create_engine(POSTGRES_URL, pool_pre_ping=True)
    suffix = uuid4().hex[:16]
    db = Session(engine, autoflush=False, expire_on_commit=False)
    state = {}
    monkeypatch.setattr(accounting_routes, "_accounting_assert_period_open", lambda *args, **kwargs: None)
    try:
        maker = User(
            email=f"finance-maker-{suffix}@example.test",
            full_name="Finance maker", password_hash="test-only",
        )
        checker = User(
            email=f"finance-checker-{suffix}@example.test",
            full_name="Finance checker", password_hash="test-only",
        )
        reverser = User(
            email=f"finance-reverser-{suffix}@example.test",
            full_name="Finance reversal checker", password_hash="test-only",
        )
        foreign_owner = User(
            email=f"finance-foreign-{suffix}@example.test",
            full_name="Foreign tenant owner", password_hash="test-only",
        )
        cleanup_root = User(
            email=f"finance-cleanup-{suffix}@example.test",
            full_name="Finance acceptance cleanup", password_hash="test-only",
            platform_role="root_superadmin", is_active=True,
        )
        db.add_all([maker, checker, reverser, foreign_owner, cleanup_root])
        db.flush()
        org = Organization(
            name=f"Finance acceptance {suffix}", slug=f"finance-accept-{suffix}",
            currency="KES", industry="general", owner_user_id=maker.id,
        )
        foreign_org = Organization(
            name=f"Foreign finance {suffix}", slug=f"finance-foreign-{suffix}",
            currency="KES", industry="general", owner_user_id=foreign_owner.id,
        )
        db.add_all([org, foreign_org])
        db.flush()
        maker_membership = Membership(
            user_id=maker.id, organization_id=org.id, role="org_admin",
            is_active=True, branch_scope="*",
        )
        checker_membership = Membership(
            user_id=checker.id, organization_id=org.id, role="org_admin",
            is_active=True, branch_scope="*",
        )
        reverser_membership = Membership(
            user_id=reverser.id, organization_id=org.id, role="org_admin",
            is_active=True, branch_scope="*",
        )
        cash = AccountingAccount(
            organization_id=org.id, code=f"CASH-{suffix}", name="Cash",
            account_type="asset", created_by=maker.id, is_active=True,
        )
        revenue = AccountingAccount(
            organization_id=org.id, code=f"REV-{suffix}", name="Revenue",
            account_type="income", created_by=maker.id, is_active=True,
        )
        foreign_cash = AccountingAccount(
            organization_id=foreign_org.id, code=f"FCASH-{suffix}", name="Foreign cash",
            account_type="asset", created_by=foreign_owner.id, is_active=True,
        )
        db.add_all([maker_membership, checker_membership, reverser_membership, cash, revenue, foreign_cash])
        db.commit()
        state.update(
            org_id=org.id, foreign_org_id=foreign_org.id,
            maker_id=maker.id, checker_id=checker.id, reverser_id=reverser.id,
            cash_id=cash.id, revenue_id=revenue.id, foreign_cash_id=foreign_cash.id,
            cleanup_root_id=cleanup_root.id,
        )

        payload = AccountingJournalIn(
            entry_date=date(2026, 11, 23),
            reference=f"PG-ACCEPT-{suffix}",
            memo="Disposable PostgreSQL maker-checker acceptance",
            idempotency_key=f"finance-journal-{suffix}",
            lines=[
                {"account_id": cash.id, "debit": "250.00", "credit": "0.00"},
                {"account_id": revenue.id, "debit": "0.00", "credit": "250.00"},
            ],
        )
        submitted = accounting_routes.post_accounting_journal(payload, maker_membership, maker, db)
        assert submitted["status"] == "pending_approval"
        assert submitted["replayed"] is False
        replayed = accounting_routes.post_accounting_journal(payload, maker_membership, maker, db)
        assert replayed["id"] == submitted["id"]
        assert replayed["journal_number"] == submitted["journal_number"]
        assert replayed["replayed"] is True
        with pytest.raises(HTTPException) as changed_payload:
            accounting_routes.post_accounting_journal(
                payload.model_copy(update={"memo": "Changed request under same key"}),
                maker_membership, maker, db,
            )
        assert changed_payload.value.status_code == 409
        journal = db.query(AccountingJournal).filter_by(
            id=submitted["id"], organization_id=org.id,
        ).one()
        assert db.query(AccountingJournal).filter_by(
            organization_id=org.id, idempotency_key=payload.idempotency_key,
        ).count() == 1
        assert db.query(AuditEvent).filter_by(
            organization_id=org.id, action="accounting.journal.submitted",
            resource_id=str(submitted["id"]),
        ).count() == 1
        assert journal.status == "pending_approval"

        # Exercise the unique-key race with two independent PostgreSQL sessions.
        concurrent_payload = payload.model_copy(update={
            "idempotency_key": f"finance-race-{suffix}",
            "reference": f"PG-RACE-{suffix}",
            "memo": "Concurrent journal idempotency acceptance",
        })
        def submit_concurrently():
            session = Session(engine, autoflush=False, expire_on_commit=False)
            try:
                return accounting_routes.post_accounting_journal(
                    concurrent_payload, maker_membership, maker, session,
                )
            finally:
                session.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            concurrent_results = list(pool.map(lambda _index: submit_concurrently(), range(2)))
        assert concurrent_results[0]["id"] == concurrent_results[1]["id"]
        assert sorted(result["replayed"] for result in concurrent_results) == [False, True]
        race_journal_id = concurrent_results[0]["id"]
        assert db.query(AccountingJournal).filter_by(
            organization_id=org.id, idempotency_key=concurrent_payload.idempotency_key,
        ).count() == 1
        assert db.query(AccountingJournalLine).filter_by(
            organization_id=org.id, journal_id=race_journal_id,
        ).count() == 2
        assert db.query(AuditEvent).filter_by(
            organization_id=org.id, action="accounting.journal.submitted",
            resource_id=str(race_journal_id),
        ).count() == 1

        # Fail after the journal header, lines and audit event have been flushed
        # but before commit; all three must roll back together.
        from sqlalchemy import event
        rollback_payload = payload.model_copy(update={
            "idempotency_key": f"finance-rollback-{suffix}",
            "reference": f"PG-ROLLBACK-{suffix}",
        })
        def abort_before_commit(session):
            session.flush()
            raise RuntimeError("forced finance acceptance rollback")
        event.listen(db, "before_commit", abort_before_commit)
        try:
            with pytest.raises(RuntimeError, match="forced finance acceptance rollback"):
                accounting_routes.post_accounting_journal(
                    rollback_payload, maker_membership, maker, db,
                )
        finally:
            event.remove(db, "before_commit", abort_before_commit)
            db.rollback()
        assert db.query(AccountingJournal).filter_by(
            organization_id=org.id, idempotency_key=rollback_payload.idempotency_key,
        ).count() == 0
        assert db.query(AccountingJournalLine).join(
            AccountingJournal, AccountingJournal.id == AccountingJournalLine.journal_id,
        ).filter(
            AccountingJournal.organization_id == org.id,
            AccountingJournal.reference == rollback_payload.reference,
        ).count() == 0
        rollback_key_hash = hashlib.sha256(
            rollback_payload.idempotency_key.encode("utf-8")
        ).hexdigest()
        assert db.query(AuditEvent).filter_by(
            organization_id=org.id, action="accounting.journal.submitted",
        ).filter(AuditEvent.detail.like(f"%{rollback_key_hash}%")).count() == 0
        assert db.query(AccountingJournalLine).filter_by(
            journal_id=journal.id, organization_id=org.id,
        ).count() == 2

        with pytest.raises(HTTPException) as self_approval:
            accounting_routes.approve_accounting_journal(journal.id, maker_membership, maker, db)
        assert self_approval.value.status_code in {403, 409}
        assert db.query(AccountingJournal).filter_by(id=journal.id).one().status == "pending_approval"

        posted = accounting_routes.approve_accounting_journal(
            journal.id, checker_membership, checker, db,
        )
        assert posted["status"] == "posted"
        assert db.query(AccountingJournal).filter_by(id=journal.id).one().status == "posted"
        with pytest.raises(HTTPException) as duplicate_approval:
            accounting_routes.approve_accounting_journal(journal.id, checker_membership, checker, db)
        assert duplicate_approval.value.status_code == 409

        totals = db.query(
            func.coalesce(func.sum(AccountingJournalLine.debit), 0),
            func.coalesce(func.sum(AccountingJournalLine.credit), 0),
        ).filter(AccountingJournalLine.journal_id == journal.id).one()
        assert Decimal(totals[0]) == Decimal("250.00")
        assert Decimal(totals[1]) == Decimal("250.00")

        # Reversal is naturally idempotent by original journal: exact retries
        # return the same compensating journal; altered intent conflicts.
        reversal_payload = accounting_routes.AccountingJournalReverseIn(
            reason="Correct source document", entry_date=date(2026, 11, 24),
        )
        reversal = accounting_routes.reverse_accounting_journal(
            journal.id, reversal_payload, reverser_membership, reverser, db,
        )
        assert reversal["status"] == "posted"
        assert reversal["replayed"] is False
        reversal_replay = accounting_routes.reverse_accounting_journal(
            journal.id, reversal_payload, reverser_membership, reverser, db,
        )
        assert reversal_replay["reversal_journal_id"] == reversal["reversal_journal_id"]
        assert reversal_replay["replayed"] is True
        with pytest.raises(HTTPException) as changed_reversal:
            accounting_routes.reverse_accounting_journal(
                journal.id,
                reversal_payload.model_copy(update={"reason": "Different reason"}),
                reverser_membership, reverser, db,
            )
        assert changed_reversal.value.status_code == 409
        assert db.query(AccountingJournal).filter_by(
            organization_id=org.id, reversal_of_id=journal.id,
        ).count() == 1
        assert db.query(AuditEvent).filter_by(
            organization_id=org.id, action="accounting.journal.reversed",
            resource_id=str(journal.id),
        ).count() == 1

        with pytest.raises(HTTPException) as cross_tenant:
            accounting_routes.post_accounting_journal(
                AccountingJournalIn(
                    entry_date=date(2026, 11, 23),
                    reference=f"PG-CROSS-{suffix}",
                    lines=[
                        {"account_id": foreign_cash.id, "debit": "10.00", "credit": "0.00"},
                        {"account_id": revenue.id, "debit": "0.00", "credit": "10.00"},
                    ],
                ),
                maker_membership, maker, db,
            )
        assert cross_tenant.value.status_code == 404
        assert db.query(AccountingJournal).filter_by(organization_id=org.id).count() == 3  # original + concurrent winner + reversal
        assert db.query(AuditEvent).filter(
            AuditEvent.organization_id == org.id,
            AuditEvent.action.in_({"accounting.journal.submitted", "accounting.journal.posted"}),
        ).count() >= 2
    finally:
        try:
            db.rollback()
            if state.get("org_id"):
                db.query(AccountingJournalLine).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(AccountingJournal).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.execute(text("SELECT set_config('app.user_id', :user_id, true)"),
                           {"user_id": str(state["cleanup_root_id"])})
                db.execute(text("SELECT set_config('app.audit_admin_delete', 'on', true)"))
                db.query(AuditEvent).filter(AuditEvent.organization_id.in_([state["org_id"], state["foreign_org_id"]])).delete(synchronize_session=False)
                db.execute(text("SELECT set_config('app.audit_admin_delete', '', true)"))
                db.query(AccountingAccount).filter(AccountingAccount.organization_id.in_([state["org_id"], state["foreign_org_id"]])).delete(synchronize_session=False)
                db.query(Membership).filter(Membership.organization_id.in_([state["org_id"], state["foreign_org_id"]])).delete(synchronize_session=False)
                db.query(Organization).filter(Organization.id.in_([state["org_id"], state["foreign_org_id"]])).delete(synchronize_session=False)
                db.query(User).filter(User.id.in_([state["maker_id"], state["checker_id"], state["reverser_id"]])).delete(synchronize_session=False)
                db.query(User).filter(User.email.like(f"finance-foreign-{suffix}@example.test")).delete(synchronize_session=False)
                db.query(User).filter(User.id == state["cleanup_root_id"]).delete(synchronize_session=False)
                db.commit()
        except Exception:
            db.rollback()
            raise
        db.close()
        engine.dispose()
