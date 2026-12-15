from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.database import Base
from app.core.models import (AccountingAccount, AccountingJournal, AccountingJournalLine, AuditEvent, Membership, Organization, User, Branch)
from app.core.schemas import AccountingAccountIn, AccountingAccountUpdateIn, AccountingJournalIn
from app.services.accounting import validate_journal_lines
from app.main import app
from app.api import routes as accounting_routes


def test_journal_requires_balanced_debits_and_credits():
    payload = AccountingJournalIn(
        entry_date="2026-11-07",
        lines=[
            {"account_id": 1, "debit": "100.00", "credit": "0"},
            {"account_id": 2, "debit": "0", "credit": "100.00"},
        ],
    )
    assert validate_journal_lines(payload.lines) == (Decimal("100.00"), Decimal("100.00"))


def test_journal_rejects_unbalanced_amounts():
    lines = [
        type("Line", (), {"debit": Decimal("100"), "credit": Decimal("0")})(),
        type("Line", (), {"debit": Decimal("0"), "credit": Decimal("99")})(),
    ]
    with pytest.raises(HTTPException) as exc:
        validate_journal_lines(lines)
    assert exc.value.status_code == 422


def test_journal_rejects_line_with_both_debit_and_credit():
    lines = [
        type("Line", (), {"debit": Decimal("10"), "credit": Decimal("10")})(),
        type("Line", (), {"debit": Decimal("0"), "credit": Decimal("20")})(),
    ]
    with pytest.raises(HTTPException) as exc:
        validate_journal_lines(lines)
    assert exc.value.status_code == 422


def test_chart_of_accounts_contract_limits_account_type():
    account = AccountingAccountIn(code="1000", name="Cash", account_type="asset")
    assert account.account_type == "asset"
    assert account.category == "other" and account.allow_posting is True
    assert account.normal_balance is None
    summary = AccountingAccountIn(code="1100", name="Current Assets", account_type="asset", allow_posting=False)
    assert summary.allow_posting is False
    with pytest.raises(ValidationError):
        AccountingAccountIn(code="1000", name="Cash", account_type="unknown")


def test_accounting_tables_and_routes_exist():
    assert AccountingAccount.__tablename__ == "accounting_accounts"
    assert AccountingJournal.__tablename__ == "accounting_journals"
    assert AccountingJournalLine.__tablename__ == "accounting_journal_lines"
    paths = set(app.openapi()["paths"])
    assert "/api/v1/accounting/accounts" in paths
    assert "/api/v1/accounting/accounts/{account_id}" in paths
    assert "/api/v1/accounting/journals" in paths
    assert "/api/v1/accounting/trial-balance" in paths


def test_posted_journal_flows_into_tenant_trial_balance_and_rejects_cross_tenant_accounts(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(accounting_routes, "_accounting_assert_period_open", lambda *args, **kwargs: None)

    with Session(engine) as db:
        org_a = Organization(name="Tenant A", slug="tenant-a", currency="KES")
        org_b = Organization(name="Tenant B", slug="tenant-b", currency="KES")
        user = User(email="finance-a@example.test", full_name="Finance A", password_hash="unused")
        reviewer = User(email="finance-reviewer@example.test", full_name="Finance Reviewer", password_hash="unused")
        db.add_all([org_a, org_b, user, reviewer])
        db.flush()
        membership = Membership(
            user_id=user.id, organization_id=org_a.id, role="org_admin",
            is_active=True, branch_scope="*",
        )
        reviewer_membership = Membership(
            user_id=reviewer.id, organization_id=org_a.id, role="org_admin",
            is_active=True, branch_scope="*",
        )
        cash = AccountingAccount(
            organization_id=org_a.id, code="1000", name="Cash", account_type="asset",
            created_by=user.id, is_active=True,
        )
        revenue = AccountingAccount(
            organization_id=org_a.id, code="4000", name="Revenue", account_type="income",
            created_by=user.id, is_active=True,
        )
        foreign = AccountingAccount(
            organization_id=org_b.id, code="1000", name="Other tenant cash", account_type="asset",
            created_by=user.id, is_active=True,
        )
        db.add_all([membership, reviewer_membership, cash, revenue, foreign])
        db.commit()

        payload = AccountingJournalIn(
            entry_date=date(2026, 11, 14),
            reference="UAT-REVENUE-001",
            memo="Verified test receipt",
            lines=[
                {"account_id": cash.id, "debit": "250.00", "credit": "0.00"},
                {"account_id": revenue.id, "debit": "0.00", "credit": "250.00"},
            ],
        )
        submitted = accounting_routes.post_accounting_journal(payload, membership, user, db)
        assert submitted["status"] == "pending_approval"
        assert db.query(AccountingJournal).filter_by(organization_id=org_a.id).count() == 1
        assert db.query(AccountingJournalLine).filter_by(organization_id=org_a.id).count() == 2
        assert db.query(AuditEvent).filter_by(
            organization_id=org_a.id, action="accounting.journal.submitted"
        ).count() == 1

        pending_report = accounting_routes.accounting_trial_balance(membership, db)
        assert pending_report["balanced"] is True
        assert Decimal(pending_report["total_debits"]) == Decimal("0.00")
        assert Decimal(pending_report["total_credits"]) == Decimal("0.00")
        with pytest.raises(HTTPException) as self_approval:
            accounting_routes.approve_accounting_journal(submitted["id"],membership,user,db)
        assert self_approval.value.status_code == 409

        posted = accounting_routes.approve_accounting_journal(submitted["id"],reviewer_membership,reviewer,db)
        assert posted["status"] == "posted"
        assert db.query(AuditEvent).filter_by(
            organization_id=org_a.id, action="accounting.journal.posted"
        ).count() == 1

        report = accounting_routes.accounting_trial_balance(membership, db)
        assert report["balanced"] is True
        assert Decimal(report["total_debits"]) == Decimal("250.00")
        assert Decimal(report["total_credits"]) == Decimal("250.00")
        assert {row["code"] for row in report["accounts"]} == {"1000", "4000"}

        cross_tenant_payload = AccountingJournalIn(
            entry_date=date(2026, 11, 14),
            lines=[
                {"account_id": foreign.id, "debit": "10.00", "credit": "0.00"},
                {"account_id": revenue.id, "debit": "0.00", "credit": "10.00"},
            ],
        )
        with pytest.raises(HTTPException) as denied:
            accounting_routes.post_accounting_journal(cross_tenant_payload, membership, user, db)
        assert denied.value.status_code == 404
        assert db.query(AccountingJournal).filter_by(organization_id=org_a.id).count() == 1

        rejected_submission=accounting_routes.post_accounting_journal(payload,membership,user,db)
        rejected=accounting_routes.reject_accounting_journal(
            rejected_submission["id"],
            accounting_routes.AccountingJournalRejectIn(reason="Incorrect account mapping"),
            reviewer_membership,reviewer,db)
        assert rejected["status"]=="rejected"
        assert db.query(AuditEvent).filter_by(
            organization_id=org_a.id,action="accounting.journal.rejected"
        ).count()==1

    engine.dispose()


def test_branch_scoped_journals_require_and_inherit_branch_and_hide_foreign_branch_lines(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(accounting_routes, "_accounting_assert_period_open", lambda *args, **kwargs: None)

    with Session(engine) as db:
        org = Organization(name="Branch Finance", slug="branch-finance", currency="KES")
        user = User(email="branch-finance@example.test", full_name="Branch Finance", password_hash="unused")
        db.add_all([org, user])
        db.flush()
        branch_a = Branch(id="branch-a", organization_id=org.id, code="A", name="Branch A", is_active=True)
        branch_b = Branch(id="branch-b", organization_id=org.id, code="B", name="Branch B", is_active=True)
        cash = AccountingAccount(organization_id=org.id, code="1000", name="Cash", account_type="asset", created_by=user.id, is_active=True)
        income = AccountingAccount(organization_id=org.id, code="4000", name="Income", account_type="income", created_by=user.id, is_active=True)
        db.add_all([branch_a, branch_b, cash, income])
        db.flush()
        scoped = Membership(user_id=user.id, organization_id=org.id, role="org_admin", is_active=True, branch_scope="branch-a")
        unrestricted = Membership(user_id=user.id, organization_id=org.id, role="org_admin", is_active=True, branch_scope="*")
        db.add_all([scoped, unrestricted])
        db.commit()

        missing_branch = AccountingJournalIn(
            entry_date=date(2026, 11, 14),
            lines=[{"account_id": cash.id, "debit": "25", "credit": "0"},
                   {"account_id": income.id, "debit": "0", "credit": "25"}],
        )
        with pytest.raises(HTTPException) as missing:
            accounting_routes.post_accounting_journal(missing_branch, scoped, user, db)
        assert missing.value.status_code == 403

        inferred_branch = AccountingJournalIn(
            entry_date=date(2026, 11, 14),
            lines=[{"account_id": cash.id, "branch_id": "branch-a", "debit": "25", "credit": "0"},
                   {"account_id": income.id, "branch_id": "branch-a", "debit": "0", "credit": "25"}],
        )
        created = accounting_routes.post_accounting_journal(inferred_branch, scoped, user, db)
        journal = db.query(AccountingJournal).filter_by(id=created["id"]).one()
        assert journal.branch_id == "branch-a"
        assert {line.branch_id for line in db.query(AccountingJournalLine).filter_by(journal_id=journal.id).all()} == {"branch-a"}

        other_branch_journal = AccountingJournalIn(
            entry_date=date(2026, 11, 14),
            lines=[{"account_id": cash.id, "branch_id": "branch-b", "debit": "10", "credit": "0"},
                   {"account_id": income.id, "branch_id": "branch-b", "debit": "0", "credit": "10"}],
        )
        accounting_routes.post_accounting_journal(other_branch_journal, unrestricted, user, db)
        visible = accounting_routes.list_accounting_journals(scoped, db, 100)
        assert len(visible) == 1
        assert visible[0]["id"] == created["id"]
    engine.dispose()



def test_accounting_journal_rejection_requires_nonblank_reason():
    with pytest.raises(ValidationError):
        accounting_routes.AccountingJournalRejectIn(reason="   ")


def test_accounting_journal_approval_routes_are_registered():
    paths=app.openapi()["paths"]
    assert "/api/v1/accounting/journals/{journal_id}/approve" in paths
    assert "/api/v1/accounting/journals/{journal_id}/reject" in paths


def test_budget_performance_ignores_unposted_draft_journals(monkeypatch):
    from datetime import datetime, timezone
    from app.core.models import (
        AccountingAccount, AccountingBudget, AccountingBudgetLine, AccountingFiscalPeriod,
        AccountingJournal, AccountingJournalLine, Membership, Organization, User,
    )
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(accounting_routes,"require_permission",lambda *args,**kwargs:None)
    try:
        with Session(engine) as db:
            org=Organization(name="Budget Tenant",slug="budget-tenant",currency="KES")
            creator=User(email="budget-creator@example.test",password_hash="unused")
            db.add_all([org,creator]);db.flush()
            membership=Membership(user_id=creator.id,organization_id=org.id,role="org_admin",
                is_active=True,branch_scope="*")
            expense=AccountingAccount(organization_id=org.id,code="6100",name="Payroll expense",
                account_type="expense",created_by=creator.id,is_active=True)
            period=AccountingFiscalPeriod(organization_id=org.id,code="FY26",
                start_date=datetime(2026,1,1,tzinfo=timezone.utc),
                end_date=datetime(2026,12,31,tzinfo=timezone.utc),status="open",created_by=creator.id)
            db.add_all([membership,expense,period]);db.flush()
            budget=AccountingBudget(organization_id=org.id,fiscal_period_id=period.id,name="Payroll",
                status="approved",created_by=creator.id,approved_by=creator.id,
                approved_at=datetime(2026,1,1,tzinfo=timezone.utc))
            db.add(budget);db.flush()
            db.add(AccountingBudgetLine(organization_id=org.id,budget_id=budget.id,
                account_id=expense.id,branch_id=None,amount=Decimal("1000.00")))
            posted=AccountingJournal(organization_id=org.id,journal_number="POSTED-001",
                status="posted",entry_date=datetime(2026,2,1,tzinfo=timezone.utc),created_by=creator.id)
            draft=AccountingJournal(organization_id=org.id,journal_number="DRAFT-001",
                status="draft",entry_date=datetime(2026,2,2,tzinfo=timezone.utc),created_by=creator.id)
            db.add_all([posted,draft]);db.flush()
            db.add_all([
                AccountingJournalLine(organization_id=org.id,journal_id=posted.id,account_id=expense.id,
                    debit=Decimal("600.00"),credit=Decimal("0.00")),
                AccountingJournalLine(organization_id=org.id,journal_id=draft.id,account_id=expense.id,
                    debit=Decimal("400.00"),credit=Decimal("0.00")),
            ])
            db.commit()
            result=accounting_routes.accounting_budget_performance(budget.id,membership,db)
            assert result["lines"][0]["budget"]=="1000.00"
            assert result["lines"][0]["actual"]=="600.00"
            assert result["lines"][0]["variance"]=="400.00"
    finally:
        engine.dispose()


def test_budget_input_rejects_duplicate_account_branch_lines():
    from app.core.schemas import AccountingBudgetIn
    with pytest.raises(ValidationError):
        AccountingBudgetIn(fiscal_period_id=1,name="FY26 budget",lines=[
            {"account_id":10,"branch_id":None,"amount":"100.00"},
            {"account_id":10,"branch_id":None,"amount":"200.00"},
        ])


def test_journal_approval_rejects_branch_deactivated_after_submission(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(accounting_routes, "_accounting_assert_period_open", lambda *args, **kwargs: None)
    try:
        with Session(engine) as db:
            org = Organization(name="Branch Approval", slug="branch-approval", currency="KES")
            maker = User(email="branch-maker@example.test", full_name="Maker", password_hash="unused")
            reviewer = User(email="branch-reviewer@example.test", full_name="Reviewer", password_hash="unused")
            db.add_all([org, maker, reviewer]); db.flush()
            branch = Branch(id="approval-branch", organization_id=org.id, code="AP", name="Approval Branch", is_active=True)
            maker_membership = Membership(user_id=maker.id, organization_id=org.id, role="org_admin", is_active=True, branch_scope="*")
            reviewer_membership = Membership(user_id=reviewer.id, organization_id=org.id, role="org_admin", is_active=True, branch_scope="*")
            cash = AccountingAccount(organization_id=org.id, code="1000", name="Cash", account_type="asset", created_by=maker.id, is_active=True)
            income = AccountingAccount(organization_id=org.id, code="4000", name="Income", account_type="income", created_by=maker.id, is_active=True)
            db.add_all([branch, maker_membership, reviewer_membership, cash, income]); db.commit()

            submitted = accounting_routes.post_accounting_journal(
                AccountingJournalIn(
                    entry_date=date(2026, 11, 18),
                    lines=[
                        {"account_id": cash.id, "branch_id": branch.id, "debit": "75.00", "credit": "0.00"},
                        {"account_id": income.id, "branch_id": branch.id, "debit": "0.00", "credit": "75.00"},
                    ],
                ),
                maker_membership, maker, db,
            )
            assert submitted["status"] == "pending_approval"
            branch.is_active = False
            db.commit()
            with pytest.raises(HTTPException) as inactive_branch:
                accounting_routes.approve_accounting_journal(
                    submitted["id"], reviewer_membership, reviewer, db,
                )
            assert inactive_branch.value.status_code == 409
            db.refresh(db.query(AccountingJournal).filter_by(id=submitted["id"]).one())
            assert db.query(AccountingJournal).filter_by(id=submitted["id"]).one().status == "pending_approval"
    finally:
        engine.dispose()


def test_financial_statements_reconcile_posted_ledger_activity():
    from datetime import datetime, timezone
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org=Organization(name="Statements Tenant",slug="statements-tenant",currency="KES")
            user=User(email="statements@example.test",password_hash="unused")
            db.add_all([org,user]);db.flush()
            membership=Membership(user_id=user.id,organization_id=org.id,role="org_admin",
                is_active=True,branch_scope="*")
            cash=AccountingAccount(organization_id=org.id,code="1000",name="Cash",account_type="asset",created_by=user.id,is_active=True)
            payable=AccountingAccount(organization_id=org.id,code="2000",name="Payables",account_type="liability",created_by=user.id,is_active=True)
            revenue=AccountingAccount(organization_id=org.id,code="4000",name="Revenue",account_type="revenue",created_by=user.id,is_active=True)
            expense=AccountingAccount(organization_id=org.id,code="5000",name="Expense",account_type="expense",created_by=user.id,is_active=True)
            db.add_all([membership,cash,payable,revenue,expense]);db.flush()
            entry_date=datetime(2026,11,10,tzinfo=timezone.utc)
            for number, debit_account, credit_account, amount in [
                ("JRN-STAT-001",cash,revenue,Decimal("100.00")),
                ("JRN-STAT-002",expense,payable,Decimal("20.00")),
            ]:
                journal=AccountingJournal(organization_id=org.id,journal_number=number,reference=number,
                    memo="Statement test",status="posted",entry_date=entry_date,created_by=user.id,
                    posted_by=user.id,posted_at=entry_date)
                db.add(journal);db.flush()
                db.add_all([
                    AccountingJournalLine(organization_id=org.id,journal_id=journal.id,account_id=debit_account.id,
                        description="Debit",debit=amount,credit=Decimal("0.00")),
                    AccountingJournalLine(organization_id=org.id,journal_id=journal.id,account_id=credit_account.id,
                        description="Credit",debit=Decimal("0.00"),credit=amount),
                ])
            db.commit()
            report=accounting_routes.accounting_financial_statements(
                start_date=date(2026,11,1),end_date=date(2026,11,30),membership=membership,db=db)
            assert Decimal(report["profit_and_loss"]["revenue"])==Decimal("100.00")
            assert Decimal(report["profit_and_loss"]["expenses"])==Decimal("20.00")
            assert Decimal(report["profit_and_loss"]["net_income"])==Decimal("80.00")
            assert Decimal(report["balance_sheet"]["total_assets"])==Decimal("100.00")
            assert Decimal(report["balance_sheet"]["total_liabilities_and_equity"])==Decimal("100.00")
            assert report["balance_sheet"]["balanced"] is True
    finally:
        engine.dispose()


def test_chart_of_accounts_update_schema_rejects_invalid_balance_and_parent():
    valid = AccountingAccountUpdateIn(parent_account_id=12, normal_balance="credit", allow_posting=False)
    assert valid.parent_account_id == 12 and valid.allow_posting is False
    with pytest.raises(ValidationError):
        AccountingAccountUpdateIn(normal_balance="sideways")
    with pytest.raises(ValidationError):
        AccountingAccountUpdateIn(parent_account_id=0)


def test_journal_post_rejects_forged_selected_branch_outside_membership_scope(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(accounting_routes, "_accounting_assert_period_open", lambda *args, **kwargs: None)

    try:
        with Session(engine) as db:
            org = Organization(name="Scoped Finance", slug="scoped-finance", currency="KES")
            user = User(email="scoped-finance@example.test", full_name="Scoped Finance", password_hash="unused")
            db.add_all([org, user])
            db.flush()
            branch_a = Branch(id="branch-a", organization_id=org.id, code="A", name="Branch A", is_active=True)
            branch_b = Branch(id="branch-b", organization_id=org.id, code="B", name="Branch B", is_active=True)
            cash = AccountingAccount(organization_id=org.id, code="1000", name="Cash", account_type="asset", created_by=user.id, is_active=True)
            income = AccountingAccount(organization_id=org.id, code="4000", name="Income", account_type="income", created_by=user.id, is_active=True)
            membership = Membership(
                user_id=user.id, organization_id=org.id, role="org_admin",
                is_active=True, branch_scope="branch-a",
            )
            membership._active_branch_id = "branch-b"
            db.add_all([branch_a, branch_b, cash, income, membership])
            db.commit()

            payload = AccountingJournalIn(
                entry_date=date(2026, 11, 23),
                branch_id="branch-b",
                lines=[
                    {"account_id": cash.id, "branch_id": "branch-b", "debit": "40.00", "credit": "0.00"},
                    {"account_id": income.id, "branch_id": "branch-b", "debit": "0.00", "credit": "40.00"},
                ],
            )
            with pytest.raises(HTTPException) as denied:
                accounting_routes.post_accounting_journal(payload, membership, user, db)
            assert denied.value.status_code == 403
            assert db.query(AccountingJournal).filter_by(organization_id=org.id).count() == 0
    finally:
        engine.dispose()
