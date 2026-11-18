from datetime import datetime, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import pytest
from fastapi import HTTPException

from app.core.database import Base, get_db
from app.core.models import Organization, User, AccountingAccount, AccountingJournal, AccountingJournalLine, AccountingBankStatement, AccountingBankStatementLine
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.main import app


def test_fx_posting_and_revaluation_create_balanced_tenant_journals():
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine,autoflush=False,autocommit=False,expire_on_commit=False)
    db=Session()
    org=Organization(name="FX Test",slug="fx-test",currency="KES")
    user=User(email="fx@example.test",full_name="FX Operator",password_hash="x")
    db.add_all([org,user]);db.flush()
    accounts=[
        AccountingAccount(organization_id=org.id,code="1000",name="USD receivable",account_type="asset",created_by=user.id),
        AccountingAccount(organization_id=org.id,code="2000",name="USD payable",account_type="liability",created_by=user.id),
        AccountingAccount(organization_id=org.id,code="4000",name="FX gain",account_type="revenue",created_by=user.id),
        AccountingAccount(organization_id=org.id,code="5000",name="FX loss",account_type="expense",created_by=user.id),
        AccountingAccount(organization_id=org.id,code="1010",name="Bank",account_type="asset",created_by=user.id),
        AccountingAccount(organization_id=org.id,code="9999",name="Inactive account",account_type="asset",is_active=False,created_by=user.id),
    ]
    db.add_all(accounts);db.commit()
    org_id=org.id;user_id=user.id;account_ids=[x.id for x in accounts]
    db.close()
    actor={"user":user}
    def override_db():
        session=Session()
        try: yield session
        finally: session.close()
    def override_user(): return actor["user"]
    def override_membership():
        return type("MembershipContext",(),{"organization_id":org_id,"role":"org_admin","branch_scope":"*"})()
    app.dependency_overrides[get_db]=override_db
    app.dependency_overrides[current_user]=override_user
    app.dependency_overrides[active_membership]=override_membership
    try:
        with TestClient(app) as client:
            rate=client.post("/api/v1/accounting/fx/rates",json={
                "currency":"USD","rate_date":"2026-11-01","units_per_base":"0.0076923077",
                "source":"approved-finance-rate","reference":"RATE-001"})
            assert rate.status_code==201,rate.text
            rate_id=rate.json()["id"]
            posting=client.post("/api/v1/accounting/fx/postings",json={
                "rate_id":rate_id,"entry_date":"2026-11-09","foreign_amount":"100.00",
                "debit_account_id":account_ids[0],"credit_account_id":account_ids[4],
                "reference":"USD-INV-001","idempotency_key":"fx-posting-0001"})
            assert posting.status_code==201,posting.text
            assert posting.json()["base_amount"]=="13000.00"
            inactive_posting=client.post("/api/v1/accounting/fx/postings",json={
                "rate_id":rate_id,"entry_date":"2026-11-09","foreign_amount":"10.00",
                "debit_account_id":account_ids[5],"credit_account_id":account_ids[4],
                "reference":"INACTIVE-ACCOUNT","idempotency_key":"fx-inactive-0001"})
            assert inactive_posting.status_code==404
            replay=client.post("/api/v1/accounting/fx/postings",json={
                "rate_id":rate_id,"entry_date":"2026-11-09","foreign_amount":"100.00",
                "debit_account_id":account_ids[0],"credit_account_id":account_ids[4],
                "reference":"USD-INV-001","idempotency_key":"fx-posting-0001"})
            assert replay.status_code==201 and replay.json()["replayed"] is True
            conflicting_replay=client.post("/api/v1/accounting/fx/postings",json={
                "rate_id":rate_id,"entry_date":"2026-11-09","foreign_amount":"101.00",
                "debit_account_id":account_ids[0],"credit_account_id":account_ids[4],
                "reference":"USD-INV-001","idempotency_key":"fx-posting-0001"})
            assert conflicting_replay.status_code==409

            revaluation=client.post("/api/v1/accounting/fx/revaluations",json={
                "currency":"USD","valuation_date":"2026-11-09","closing_rate":"0.008","closing_rate_source":"Central Bank of Kenya","closing_rate_reference":"CBK-2026-11-09",
                "fx_gain_account_id":account_ids[2],"fx_loss_account_id":account_ids[3],
                "positions":[
                    {"account_id":account_ids[0],"position_type":"asset","foreign_balance":"100.00","carrying_base_amount":"12000.00"},
                    {"account_id":account_ids[1],"position_type":"liability","foreign_balance":"100.00","carrying_base_amount":"13000.00"}
                ],"idempotency_key":"fx-reval-0001"})
            assert revaluation.status_code==201,revaluation.text
            assert revaluation.json()["total_gain"]=="1000.00"
            assert revaluation.json()["total_loss"]=="0.00"
            check=override_db()
            session=next(check)
            try:
                journal=session.query(AccountingJournal).filter_by(id=revaluation.json()["journal_id"]).one()
                lines=session.query(AccountingJournalLine).filter_by(journal_id=journal.id).all()
                assert sum((Decimal(x.debit) for x in lines),Decimal("0"))==sum((Decimal(x.credit) for x in lines),Decimal("0"))
                # Liability reduction is a debit to the liability and a credit to FX gain.
                liability_line=next(x for x in lines if x.account_id==account_ids[1])
                assert Decimal(liability_line.debit)==Decimal("500.00")
                assert Decimal(liability_line.credit)==Decimal("0.00")
            finally:
                session.close()
            asset_settlement=client.post("/api/v1/accounting/fx/settlements",json={
                "currency":"USD","settlement_date":"2026-11-09","position_type":"asset",
                "foreign_amount":"100.00","carrying_base_amount":"12000.00","settlement_rate":"0.008","settlement_rate_source":"CBK","settlement_rate_reference":"CBK-2026-11-09",
                "position_account_id":account_ids[0],"bank_account_id":account_ids[4],
                "fx_gain_account_id":account_ids[2],"fx_loss_account_id":account_ids[3],
                "reference":"USD-RECEIPT-001","idempotency_key":"fx-settle-asset-001"})
            assert asset_settlement.status_code==201,asset_settlement.text
            assert asset_settlement.json()["realized_gain"]=="500.00"
            assert asset_settlement.json()["realized_loss"]=="0.00"
            asset_replay=client.post("/api/v1/accounting/fx/settlements",json={
                "currency":"USD","settlement_date":"2026-11-09","position_type":"asset",
                "foreign_amount":"100.00","carrying_base_amount":"12000.00","settlement_rate":"0.008","settlement_rate_source":"CBK","settlement_rate_reference":"CBK-2026-11-09",
                "position_account_id":account_ids[0],"bank_account_id":account_ids[4],
                "fx_gain_account_id":account_ids[2],"fx_loss_account_id":account_ids[3],
                "reference":"USD-RECEIPT-001","idempotency_key":"fx-settle-asset-001"})
            assert asset_replay.status_code==201 and asset_replay.json()["replayed"] is True
            changed_settlement=client.post("/api/v1/accounting/fx/settlements",json={
                "currency":"USD","settlement_date":"2026-11-09","position_type":"asset",
                "foreign_amount":"101.00","carrying_base_amount":"12000.00","settlement_rate":"0.008","settlement_rate_source":"CBK","settlement_rate_reference":"CBK-2026-11-09",
                "position_account_id":account_ids[0],"bank_account_id":account_ids[4],
                "fx_gain_account_id":account_ids[2],"fx_loss_account_id":account_ids[3],
                "reference":"USD-RECEIPT-001","idempotency_key":"fx-settle-asset-001"})
            assert changed_settlement.status_code==409
            liability_settlement=client.post("/api/v1/accounting/fx/settlements",json={
                "currency":"USD","settlement_date":"2026-11-09","position_type":"liability",
                "foreign_amount":"100.00","carrying_base_amount":"13000.00","settlement_rate":"0.007","settlement_rate_source":"CBK","settlement_rate_reference":"CBK-2026-11-09",
                "position_account_id":account_ids[1],"bank_account_id":account_ids[4],
                "fx_gain_account_id":account_ids[2],"fx_loss_account_id":account_ids[3],
                "reference":"USD-PAYMENT-001","idempotency_key":"fx-settle-liability-001"})
            assert liability_settlement.status_code==201,liability_settlement.text
            assert liability_settlement.json()["realized_gain"]=="0.00"
            assert liability_settlement.json()["realized_loss"]=="1285.71"
            check=override_db()
            session=next(check)
            try:
                for settlement in (asset_settlement,liability_settlement):
                    lines=session.query(AccountingJournalLine).filter_by(journal_id=settlement.json()["journal_id"]).all()
                    assert sum((Decimal(x.debit) for x in lines),Decimal("0"))==sum((Decimal(x.credit) for x in lines),Decimal("0"))
            finally:
                session.close()
    finally:
        app.dependency_overrides.pop(get_db,None)
        app.dependency_overrides.pop(current_user,None)
        app.dependency_overrides.pop(active_membership,None)
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_bank_statement_matching_candidates_are_scoped_to_statement_bank_and_period():
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine,autoflush=False,autocommit=False,expire_on_commit=False)
    db=Session()
    org=Organization(name="Bank Match Test",slug="bank-match-test",currency="KES")
    user=User(email="bank-match@example.test",full_name="Bank Matcher",password_hash="x")
    db.add_all([org,user]);db.flush()
    bank=AccountingAccount(organization_id=org.id,code="1000",name="Bank",account_type="asset",created_by=user.id)
    db.add(bank);db.flush()
    journal=AccountingJournal(organization_id=org.id,journal_number="JRN-BANK-001",
        reference="BANK-REF-001",memo="Bank receipt",status="posted",
        entry_date=datetime(2026,11,10,tzinfo=timezone.utc),created_by=user.id,
        posted_by=user.id,posted_at=datetime(2026,11,10,tzinfo=timezone.utc))
    db.add(journal);db.flush()
    ledger_line=AccountingJournalLine(organization_id=org.id,journal_id=journal.id,
        account_id=bank.id,description="Customer receipt",debit=Decimal("1250.00"),credit=Decimal("0.00"))
    db.add(ledger_line);db.flush()
    statement=AccountingBankStatement(organization_id=org.id,bank_account_id=bank.id,
        statement_reference="STMT-001",start_date=datetime(2026,11,1,tzinfo=timezone.utc),
        end_date=datetime(2026,11,30,tzinfo=timezone.utc),opening_balance=Decimal("0.00"),
        closing_balance=Decimal("1250.00"),status="draft",created_by=user.id)
    db.add(statement);db.flush()
    db.add(AccountingBankStatementLine(organization_id=org.id,statement_id=statement.id,
        line_number=1,transaction_date=datetime(2026,11,10,tzinfo=timezone.utc),
        description="Customer receipt",reference="BANK-REF-001",amount=Decimal("1250.00")))
    db.commit()
    org_id=org.id;user_id=user.id;statement_id=statement.id
    db.close()
    actor={"user":user}
    def override_db():
        session=Session()
        try: yield session
        finally: session.close()
    def override_user(): return actor["user"]
    def override_membership():
        return type("MembershipContext",(),{"organization_id":org_id,"role":"org_admin","branch_scope":"*"})()
    app.dependency_overrides[get_db]=override_db
    app.dependency_overrides[current_user]=override_user
    app.dependency_overrides[active_membership]=override_membership
    try:
        with TestClient(app) as client:
            response=client.get(f"/api/v1/accounting/bank-statements/{statement_id}/candidates")
            assert response.status_code==200,response.text
            candidates=response.json()
            assert len(candidates)==1
            assert candidates[0]["reference"]=="BANK-REF-001"
            assert candidates[0]["amount"]=="1250.00"
            assert candidates[0]["id"]==ledger_line.id
    finally:
        app.dependency_overrides.clear()
        db=Session()
        db.close()
        engine.dispose()


def test_statutory_remittance_requires_exact_bank_statement_evidence():
    from types import SimpleNamespace
    from app.core.models import Membership, AccountingFiscalPeriod
    from app.core.hr_payroll_models import PayrollRuleSet, PayrollRun, PayrollAccountingLink
    from app.core.finance_ops_models import PayrollStatutoryBatch
    from app.api.finance_payroll_ops import (
        StatutoryPaymentIn, StatutoryPaymentReconcileIn,
        record_statutory_payment, reconcile_statutory_payment,
    )
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine,autoflush=False,autocommit=False,expire_on_commit=False)
    try:
        with Session() as db:
            org=Organization(name="Statutory Evidence",slug="statutory-evidence",currency="KES")
            maker=User(email="statutory-maker@example.test",password_hash="x")
            submitter=User(email="statutory-submitter@example.test",password_hash="x")
            approver=User(email="statutory-approver@example.test",password_hash="x")
            poster=User(email="statutory-poster@example.test",password_hash="x")
            instruction_user=User(email="statutory-instruction@example.test",password_hash="x")
            reviewer=User(email="statutory-reviewer@example.test",password_hash="x")
            db.add_all([org,maker,submitter,approver,poster,instruction_user,reviewer]);db.flush()
            rule=PayrollRuleSet(organization_id=org.id,version=1,
                effective_from=datetime(2026,1,1,tzinfo=timezone.utc),currency="KES",
                rules={},source_evidence=[],status="approved",created_by=maker.id,approved_by=approver.id)
            db.add(rule);db.flush()
            run=PayrollRun(organization_id=org.id,rule_set_id=rule.id,
                period_start=datetime(2026,11,1,tzinfo=timezone.utc),
                period_end=datetime(2026,11,30,23,59,tzinfo=timezone.utc),
                status="approved",currency="KES",employee_count=1,
                gross_total=Decimal("1000"),deductions_total=Decimal("600"),
                net_total=Decimal("400"),employer_cost_total=Decimal("100"),
                idempotency_key="statutory-evidence-run-001",calculation_snapshot={"items":[]},
                created_by=maker.id,submitted_by=submitter.id,approved_by=approver.id,
                approved_at=datetime.now(timezone.utc))
            db.add(run);db.flush()
            accrual=AccountingJournal(organization_id=org.id,journal_number="STAT-ACCRUAL-001",
                status="posted",entry_date=datetime(2026,11,30,tzinfo=timezone.utc),created_by=poster.id,
                posted_by=poster.id,posted_at=datetime.now(timezone.utc))
            db.add(accrual);db.flush()
            db.add(PayrollAccountingLink(organization_id=org.id,payroll_run_id=run.id,
                journal_id=accrual.id,mapping_snapshot={},created_by=poster.id))
            bank=AccountingAccount(organization_id=org.id,code="1000",name="Bank",account_type="asset",created_by=maker.id)
            liabilities=[
                AccountingAccount(organization_id=org.id,code=str(2000+i),name="Statutory liability "+str(i),
                    account_type="liability",created_by=maker.id) for i in range(5)
            ]
            period=AccountingFiscalPeriod(organization_id=org.id,code="FY26",
                start_date=datetime(2026,1,1,tzinfo=timezone.utc),
                end_date=datetime(2026,12,31,23,59,tzinfo=timezone.utc),status="open",created_by=maker.id)
            db.add_all([bank,*liabilities,period]);db.flush()
            totals={"PAYE":"100.00","NSSF_EMPLOYEE":"100.00","NSSF_EMPLOYER":"100.00",
                "SHIF":"100.00","HOUSING_LEVY_EMPLOYEE":"50.00",
                "HOUSING_LEVY_EMPLOYER":"50.00","PENSION":"100.00"}
            batch=PayrollStatutoryBatch(organization_id=org.id,
                period_start=datetime(2026,11,1,tzinfo=timezone.utc),
                period_end=datetime(2026,11,30,23,59,tzinfo=timezone.utc),currency="KES",
                status="approved",totals=totals,employee_lines=[],source_run_ids=[run.id],
                idempotency_key="statutory-batch-evidence-001",payload_hash="a"*64,
                created_by=maker.id,submitted_by=submitter.id,approved_by=approver.id)
            db.add(batch);db.flush()
            statement=AccountingBankStatement(organization_id=org.id,bank_account_id=bank.id,
                statement_reference="BANK-STATEMENT-001",start_date=datetime(2026,11,1,tzinfo=timezone.utc),
                end_date=datetime(2026,11,30,23,59,tzinfo=timezone.utc),opening_balance=Decimal("10000"),
                closing_balance=Decimal("9400"),status="draft",created_by=maker.id)
            db.add(statement);db.flush()
            statement_line=AccountingBankStatementLine(organization_id=org.id,statement_id=statement.id,
                line_number=1,transaction_date=datetime(2026,11,30,tzinfo=timezone.utc),
                description="Statutory payment",reference="KRA-STAT-REF-001",
                amount=Decimal("-600.00"))
            db.add(statement_line);db.commit()
            instruction_membership=SimpleNamespace(organization_id=org.id,role="payroll_payment",branch_scope="*")
            payload=StatutoryPaymentIn(payment_reference="KRA-STAT-REF-001",
                payment_date=__import__("datetime").date(2026,11,30),paid_amount=Decimal("600.00"),
                bank_account_id=bank.id,paye_payable_account_id=liabilities[0].id,
                nssf_payable_account_id=liabilities[1].id,shif_payable_account_id=liabilities[2].id,
                housing_levy_payable_account_id=liabilities[3].id,pension_payable_account_id=liabilities[4].id)
            instruction=record_statutory_payment(batch.id,payload,instruction_membership,instruction_user,db)
            assert instruction["status"]=="payment_pending"
            assert instruction["payment_journal_id"] is None
            assert db.query(AccountingJournal).filter_by(organization_id=org.id).count()==1

            reviewer_membership=SimpleNamespace(organization_id=org.id,role="payroll_payment",branch_scope="*")
            with pytest.raises(HTTPException) as wrong_actor:
                reconcile_statutory_payment(batch.id,
                    StatutoryPaymentReconcileIn(bank_statement_line_id=statement_line.id,
                        review_note="Verified bank export reference and amount"),
                    reviewer_membership,instruction_user,db)
            assert wrong_actor.value.status_code==409
            with pytest.raises(HTTPException) as approver_actor:
                reconcile_statutory_payment(batch.id,
                    StatutoryPaymentReconcileIn(bank_statement_line_id=statement_line.id,
                        review_note="Verified bank export reference and amount"),
                    reviewer_membership,approver,db)
            assert approver_actor.value.status_code==409
            result=reconcile_statutory_payment(batch.id,
                StatutoryPaymentReconcileIn(bank_statement_line_id=statement_line.id,
                    review_note="Verified bank export reference and amount"),
                reviewer_membership,reviewer,db)
            assert result["status"]=="remitted"
            assert result["payment_journal_id"] is not None
            assert result["bank_statement_line_id"]==statement_line.id
            db.refresh(statement_line)
            assert statement_line.matched_journal_line_id is not None
            journal=db.query(AccountingJournal).filter_by(id=result["payment_journal_id"]).one()
            journal_lines=db.query(AccountingJournalLine).filter_by(journal_id=journal.id).all()
            assert sum((Decimal(x.debit) for x in journal_lines),Decimal("0.00"))==Decimal("600.00")
            assert sum((Decimal(x.credit) for x in journal_lines),Decimal("0.00"))==Decimal("600.00")
    finally:
        engine.dispose()
