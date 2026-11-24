from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import (
    AccountingAccount, AccountingBankMatchAllocation, AccountingBankStatement,
    AccountingBankStatementLine, AccountingJournal, AccountingJournalLine,
    Membership, Organization, User,
)
from app.core.schemas import AccountingBankAllocationIn
from app.api.accounting_bank_allocations import allocate_bank_statement_line
from app.api import routes as accounting_routes
from app.services.accounting_bank_allocations import validate_bank_allocation


def test_signed_bank_allocation_supports_partial_split_and_rejects_overallocation():
    first = validate_bank_allocation(
        amount="60.00", statement_amount="100.00", statement_allocated="0.00",
        journal_movement="60.00", journal_allocated="0.00",
    )
    second = validate_bank_allocation(
        amount="40.00", statement_amount="100.00",
        statement_allocated=first["statement_line_allocated"],
        journal_movement="40.00", journal_allocated="0.00",
    )
    assert second["statement_line_remaining"] == Decimal("0.00")
    assert second["journal_line_remaining"] == Decimal("0.00")

    split_first = validate_bank_allocation(
        amount="35.00", statement_amount="35.00", statement_allocated="0.00",
        journal_movement="100.00", journal_allocated="0.00",
    )
    split_second = validate_bank_allocation(
        amount="65.00", statement_amount="65.00", statement_allocated="0.00",
        journal_movement="100.00", journal_allocated=split_first["journal_line_allocated"],
    )
    assert split_second["journal_line_remaining"] == Decimal("0.00")

    with pytest.raises(ValueError, match="statement_line_overallocated"):
        validate_bank_allocation(
            amount="101.00", statement_amount="100.00", statement_allocated="0.00",
            journal_movement="200.00", journal_allocated="0.00",
        )
    with pytest.raises(ValueError, match="allocation_sign_mismatch"):
        validate_bank_allocation(
            amount="-5.00", statement_amount="10.00", statement_allocated="0.00",
            journal_movement="10.00", journal_allocated="0.00",
        )


def test_bank_allocation_api_is_tenant_scoped_idempotent_and_reconciles_statement():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org = Organization(name="Allocation tenant", slug="allocation-tenant", currency="KES")
            user = User(email="bank-allocator@example.test", password_hash="unused")
            db.add_all([org, user])
            db.flush()
            membership = Membership(
                user_id=user.id, organization_id=org.id, role="org_admin",
                is_active=True, branch_scope="*",
            )
            bank = AccountingAccount(
                organization_id=org.id, code="1000", name="Bank",
                account_type="asset", created_by=user.id, is_active=True,
            )
            revenue = AccountingAccount(
                organization_id=org.id, code="4000", name="Revenue",
                account_type="revenue", created_by=user.id, is_active=True,
            )
            db.add_all([membership, bank, revenue])
            db.flush()
            statement = AccountingBankStatement(
                organization_id=org.id, bank_account_id=bank.id, branch_id=None,
                statement_reference="STMT-ALLOC-001",
                start_date=datetime(2026, 11, 1, tzinfo=timezone.utc),
                end_date=datetime(2026, 11, 30, 23, 59, tzinfo=timezone.utc),
                opening_balance=Decimal("0.00"), closing_balance=Decimal("100.00"),
                status="draft", created_by=user.id,
            )
            db.add(statement)
            db.flush()
            statement_line = AccountingBankStatementLine(
                organization_id=org.id, statement_id=statement.id, bank_account_id=bank.id,
                line_number=1, transaction_date=datetime(2026, 11, 10, tzinfo=timezone.utc),
                description="Customer settlement", reference="SETTLE-001",
                amount=Decimal("100.00"),
            )
            db.add(statement_line)
            journal_lines = []
            for index, amount in enumerate((Decimal("60.00"), Decimal("40.00")), start=1):
                journal = AccountingJournal(
                    organization_id=org.id, branch_id=None, journal_number=f"JRN-ALLOC-{index}",
                    reference=f"SETTLE-{index}", memo="Bank receipt", status="posted",
                    entry_date=datetime(2026, 11, 10, tzinfo=timezone.utc), created_by=user.id,
                    posted_by=user.id, posted_at=datetime(2026, 11, 10, tzinfo=timezone.utc),
                )
                db.add(journal)
                db.flush()
                bank_line = AccountingJournalLine(
                    organization_id=org.id, journal_id=journal.id, account_id=bank.id,
                    branch_id=None, description="Bank receipt", debit=amount, credit=Decimal("0.00"),
                )
                offset_line = AccountingJournalLine(
                    organization_id=org.id, journal_id=journal.id, account_id=revenue.id,
                    branch_id=None, description="Revenue", debit=Decimal("0.00"), credit=amount,
                )
                db.add_all([bank_line, offset_line])
                journal_lines.append(bank_line)
            db.commit()

            first = allocate_bank_statement_line(
                statement.id,
                AccountingBankAllocationIn(
                    statement_line_id=statement_line.id, journal_line_id=journal_lines[0].id,
                    amount=Decimal("60.00"), idempotency_key="allocation-001",
                ),
                membership, user, db,
            )
            replay = allocate_bank_statement_line(
                statement.id,
                AccountingBankAllocationIn(
                    statement_line_id=statement_line.id, journal_line_id=journal_lines[0].id,
                    amount=Decimal("60.00"), idempotency_key="allocation-001",
                ),
                membership, user, db,
            )
            assert first["status"] == "allocated"
            assert replay["status"] == "already_applied"
            allocate_bank_statement_line(
                statement.id,
                AccountingBankAllocationIn(
                    statement_line_id=statement_line.id, journal_line_id=journal_lines[1].id,
                    amount=Decimal("40.00"), idempotency_key="allocation-002",
                ),
                membership, user, db,
            )
            assert db.query(AccountingBankMatchAllocation).filter_by(
                organization_id=org.id, statement_id=statement.id
            ).count() == 2

            with pytest.raises(HTTPException) as over:
                allocate_bank_statement_line(
                    statement.id,
                    AccountingBankAllocationIn(
                        statement_line_id=statement_line.id, journal_line_id=journal_lines[1].id,
                        amount=Decimal("1.00"), idempotency_key="allocation-003",
                    ),
                    membership, user, db,
                )
            assert over.value.status_code == 422

            other_org = Organization(name="Other tenant", slug="other-allocation-tenant", currency="KES")
            other_user = User(email="other-bank-user@example.test", password_hash="unused")
            db.add_all([other_org, other_user])
            db.flush()
            other_bank = AccountingAccount(
                organization_id=other_org.id, code="1000", name="Other bank",
                account_type="asset", created_by=other_user.id, is_active=True,
            )
            other_revenue = AccountingAccount(
                organization_id=other_org.id, code="4000", name="Other revenue",
                account_type="revenue", created_by=other_user.id, is_active=True,
            )
            db.add_all([other_bank, other_revenue])
            db.flush()
            foreign_journal = AccountingJournal(
                organization_id=other_org.id, branch_id=None, journal_number="FOREIGN-001",
                reference="FOREIGN-001", memo="Foreign tenant", status="posted",
                entry_date=datetime(2026, 11, 10, tzinfo=timezone.utc),
                created_by=other_user.id, posted_by=other_user.id,
            )
            db.add(foreign_journal)
            db.flush()
            foreign_line = AccountingJournalLine(
                organization_id=other_org.id, journal_id=foreign_journal.id,
                account_id=other_bank.id, branch_id=None, description="Foreign bank",
                debit=Decimal("5.00"), credit=Decimal("0.00"),
            )
            db.add(foreign_line)
            db.commit()
            with pytest.raises(HTTPException) as cross_tenant:
                allocate_bank_statement_line(
                    statement.id,
                    AccountingBankAllocationIn(
                        statement_line_id=statement_line.id, journal_line_id=foreign_line.id,
                        amount=Decimal("1.00"), idempotency_key="allocation-cross-tenant",
                    ),
                    membership, user, db,
                )
            assert cross_tenant.value.status_code == 404

            reconciled = accounting_routes.reconcile_accounting_bank_statement(
                statement.id, membership, user, db,
            )
            assert reconciled["status"] == "reconciled"
            db.refresh(statement)
            assert statement.status == "reconciled"
    finally:
        engine.dispose()


def test_allocation_model_and_routes_are_registered():
    from app.main import app

    assert AccountingBankMatchAllocation.__tablename__ == "accounting_bank_match_allocations"
    paths = set(app.openapi()["paths"])
    assert "/api/v1/accounting/bank-statements/{statement_id}/allocations" in paths
    assert "/api/v1/accounting/source-reconciliation" in paths
