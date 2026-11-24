from datetime import datetime, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.models import Organization, User, AccountingAccount, AccountingJournal, AccountingJournalLine, AccountingBankStatement, AccountingBankStatementLine
from app.core.hr_payroll_models import PayrollRuleSet, PayrollRun, PayrollPayslip, PayrollAccountingLink, HREmployee
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.main import app


def test_statutory_batch_approval_remittance_and_ledger_settlement():
    from contextlib import asynccontextmanager

    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine,autoflush=False,autocommit=False,expire_on_commit=False)
    db=Session()
    org=Organization(name="Statutory Test",slug="statutory-test",currency="KES")
    other_org=Organization(name="Other Statutory Tenant",slug="other-statutory-tenant",currency="KES")
    preparer=User(email="payroll-manager@example.test",full_name="Payroll Manager",password_hash="x")
    approver=User(email="payroll-approver@example.test",full_name="Payroll Approver",password_hash="x")
    payer=User(email="payroll-payer@example.test",full_name="Payroll Payer",password_hash="x")
    db.add_all([org,other_org,preparer,approver,payer]);db.flush()
    rules=PayrollRuleSet(organization_id=org.id,version=1,effective_from=datetime(2026,1,1,tzinfo=timezone.utc),currency="KES",rules={},source_evidence=[],created_by=preparer.id)
    db.add(rules);db.flush()
    employee=HREmployee(organization_id=org.id,employee_number="ST-001",first_name="Jane",last_name="Worker",hire_date=datetime(2026,1,1,tzinfo=timezone.utc),base_salary=Decimal("50000.00"),currency="KES",created_by=preparer.id)
    db.add(employee);db.flush()
    run=PayrollRun(organization_id=org.id,rule_set_id=rules.id,period_start=datetime(2026,10,1,tzinfo=timezone.utc),period_end=datetime(2026,10,31,tzinfo=timezone.utc),status="approved",currency="KES",employee_count=1,gross_total=Decimal("50000.00"),deductions_total=Decimal("2600.00"),net_total=Decimal("47400.00"),employer_cost_total=Decimal("50900.00"),idempotency_key="statutory-run-001",calculation_snapshot={},created_by=preparer.id)
    db.add(run);db.flush()
    accrual=AccountingJournal(organization_id=org.id,journal_number="STAT-ACCRUAL-1",status="posted",entry_date=datetime(2026,10,31,tzinfo=timezone.utc),created_by=preparer.id,posted_by=preparer.id,posted_at=datetime.now(timezone.utc))
    db.add(accrual);db.flush()
    link=PayrollAccountingLink(organization_id=org.id,payroll_run_id=run.id,journal_id=accrual.id,mapping_snapshot={},created_by=preparer.id)
    db.add(link)
    payslip=PayrollPayslip(organization_id=org.id,payroll_run_id=run.id,employee_id=employee.id,employee_number="ST-001",employee_name="Jane Worker",currency="KES",gross_pay=Decimal("50000.00"),taxable_pay=Decimal("50000.00"),paye=Decimal("1000.00"),nssf_employee=Decimal("600.00"),shif_employee=Decimal("500.00"),housing_levy_employee=Decimal("300.00"),pension_employee=Decimal("200.00"),total_deductions=Decimal("2600.00"),net_pay=Decimal("47400.00"),nssf_employer=Decimal("600.00"),housing_levy_employer=Decimal("300.00"),snapshot={})
    db.add(payslip)
    account_specs=[("1000","Bank","asset"),("2100","PAYE payable","liability"),("2110","NSSF payable","liability"),("2120","SHIF payable","liability"),("2130","Housing Levy payable","liability"),("2140","Pension payable","liability")]
    accounts=[AccountingAccount(organization_id=org.id,code=code,name=name,account_type=kind,created_by=preparer.id) for code,name,kind in account_specs]
    db.add_all(accounts);db.flush()
    statement=AccountingBankStatement(
        organization_id=org.id,bank_account_id=accounts[0].id,branch_id=None,
        statement_reference="STATEMENT-STAT-001",
        start_date=datetime(2026,11,1,tzinfo=timezone.utc),
        end_date=datetime(2026,11,30,tzinfo=timezone.utc),
        opening_balance=Decimal("10000.00"),closing_balance=Decimal("6500.00"),
        status="draft",created_by=preparer.id,
    )
    db.add(statement);db.flush()
    bank_line=AccountingBankStatementLine(
        organization_id=org.id,statement_id=statement.id,bank_account_id=accounts[0].id,
        line_number=1,transaction_date=datetime(2026,11,9,tzinfo=timezone.utc),
        description="Statutory remittance",reference="BANK-STAT-001",
        amount=Decimal("-3500.00"),created_at=datetime.now(timezone.utc),
    )
    db.add(bank_line);db.commit()
    bank_statement_line_id=bank_line.id
    org_id=org.id;other_org_id=other_org.id;run_id=run.id;user_map={"preparer":preparer,"approver":approver,"payer":payer};account_ids=[x.id for x in accounts];actor={"user":preparer,"role":"payroll_manager"}
    db.close()
    def override_db():
        session=Session()
        try: yield session
        finally: session.close()
    def override_user(): return actor["user"]
    def override_membership():
        return type("MembershipContext",(),{"organization_id":actor.get("organization_id",org_id),"role":actor["role"],"branch_scope":"*"})()
    app.dependency_overrides[get_db]=override_db
    app.dependency_overrides[current_user]=override_user
    app.dependency_overrides[active_membership]=override_membership
    original_lifespan=app.router.lifespan_context

    @asynccontextmanager
    async def test_lifespan(_app):
        yield

    app.router.lifespan_context=test_lifespan
    try:
        with TestClient(app) as client:
            created=client.post("/api/v1/payroll/statutory-batches",json={"payroll_run_ids":[run_id],"idempotency_key":"statutory-batch-001"})
            assert created.status_code==201,created.text
            batch_id=created.json()["id"]
            assert created.json()["totals"]["NSSF_EMPLOYEE"]=="600.00"
            assert created.json()["totals"]["HOUSING_LEVY_EMPLOYER"]=="300.00"
            # A second tenant must not read, export or mutate the first tenant's
            # statutory batch or use its payroll run as a source.
            actor["organization_id"]=other_org_id
            assert client.get(f"/api/v1/payroll/statutory-batches/{batch_id}/return").status_code==404
            assert client.get("/api/v1/payroll/statutory-batches").json()==[]
            cross_tenant_create=client.post("/api/v1/payroll/statutory-batches",json={
                "payroll_run_ids":[run_id],"idempotency_key":"other-tenant-key-001"})
            assert cross_tenant_create.status_code==409
            actor["organization_id"]=org_id
            replay=client.post("/api/v1/payroll/statutory-batches",json={"payroll_run_ids":[run_id],"idempotency_key":"statutory-batch-001"})
            assert replay.status_code==201 and replay.json()["replayed"] is True
            duplicate_batch=client.post("/api/v1/payroll/statutory-batches",json={"payroll_run_ids":[run_id],"idempotency_key":"statutory-batch-002"})
            assert duplicate_batch.status_code==409
            integrity=Session()
            try:
                source_link=integrity.query(PayrollAccountingLink).filter_by(payroll_run_id=run_id).one()
                source_link.reversal_journal_id=source_link.journal_id
                integrity.commit()
            finally:
                integrity.close()
            blocked_return=client.get(f"/api/v1/payroll/statutory-batches/{batch_id}/return")
            assert blocked_return.status_code==409
            integrity=Session()
            try:
                source_link=integrity.query(PayrollAccountingLink).filter_by(payroll_run_id=run_id).one()
                source_link.reversal_journal_id=None
                integrity.commit()
            finally:
                integrity.close()
            returned=client.get(f"/api/v1/payroll/statutory-batches/{batch_id}/return")
            assert returned.status_code==200 and returned.json()["employee_lines"][0]["employee_number"]=="ST-001"
            submitted=client.post(f"/api/v1/payroll/statutory-batches/{batch_id}/submit",json={})
            assert submitted.status_code==200 and submitted.json()["status"]=="pending_approval"
            actor.update(user=user_map["approver"],role="payroll_approver")
            approved=client.post(f"/api/v1/payroll/statutory-batches/{batch_id}/approve",json={})
            assert approved.status_code==200 and approved.json()["status"]=="approved"
            actor.update(user=user_map["payer"],role="payroll_payment")
            payment=client.post(f"/api/v1/payroll/statutory-batches/{batch_id}/record-payment",json={
                "payment_reference":"BANK-STAT-001","payment_date":"2026-11-09","paid_amount":"3500.00",
                "bank_account_id":account_ids[0],"bank_statement_line_id":bank_statement_line_id,"paye_payable_account_id":account_ids[1],
                "nssf_payable_account_id":account_ids[2],"shif_payable_account_id":account_ids[3],
                "housing_levy_payable_account_id":account_ids[4],"pension_payable_account_id":account_ids[5]})
            assert payment.status_code==200,payment.text
            assert payment.json()["status"]=="remitted"
            assert payment.json()["payment_journal_id"]
            check=Session()
            try:
                journal_id=payment.json()["payment_journal_id"]
                lines=check.query(AccountingJournalLine).filter_by(journal_id=journal_id).all()
                debits=sum((Decimal(x.debit) for x in lines),Decimal("0"))
                credits=sum((Decimal(x.credit) for x in lines),Decimal("0"))
                assert debits==credits==Decimal("3500.00")
                matched_line=check.query(AccountingBankStatementLine).filter_by(id=bank_statement_line_id).one()
                assert matched_line.matched_journal_line_id is not None
                assert matched_line.matched_by == user_map["payer"].id
            finally:
                check.close()
    finally:
        app.router.lifespan_context=original_lifespan
        app.dependency_overrides.pop(get_db,None)
        app.dependency_overrides.pop(current_user,None)
        app.dependency_overrides.pop(active_membership,None)
        Base.metadata.drop_all(engine)
        engine.dispose()
