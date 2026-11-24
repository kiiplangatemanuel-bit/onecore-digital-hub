from contextlib import asynccontextmanager

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.authorization import ROLE_PERMISSIONS
from app.core.database import Base, get_db
from app.core.models import Organization, User, Branch, AccountingAccount, AuditEvent
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.main import app


def test_employee_to_approved_paid_payroll_flow_is_tenant_and_role_scoped():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db = TestingSession()
    org = Organization(name="Payroll Test", slug="payroll-test", industry="general")
    users = [
        User(email="hr@example.test", full_name="HR Admin", password_hash="x"),
        User(email="approver@example.test", full_name="Payroll Approver", password_hash="x"),
        User(email="payment@example.test", full_name="Payment Officer", password_hash="x"),
        User(email="accounting@example.test", full_name="Payroll Accounting", password_hash="x"),
        User(email="finance-reviewer@example.test", full_name="Independent Finance Reviewer", password_hash="x"),
    ]
    db.add(org)
    db.flush()
    db.add_all(users)
    db.flush()
    branch = Branch(id="payroll-branch", organization_id=org.id, code="HQ", name="Head Office")
    other_branch = Branch(id="payroll-other-branch", organization_id=org.id, code="OTHER", name="Other Branch")
    db.add_all([branch, other_branch])
    accounts = [
        AccountingAccount(organization_id=org.id, code="5000", name="Salaries expense", account_type="expense", created_by=users[0].id),
        AccountingAccount(organization_id=org.id, code="5010", name="Employer statutory expense", account_type="expense", created_by=users[0].id),
        AccountingAccount(organization_id=org.id, code="2100", name="Net payroll payable", account_type="liability", created_by=users[0].id),
        AccountingAccount(organization_id=org.id, code="2110", name="PAYE payable", account_type="liability", created_by=users[0].id),
        AccountingAccount(organization_id=org.id, code="2120", name="NSSF payable", account_type="liability", created_by=users[0].id),
        AccountingAccount(organization_id=org.id, code="2130", name="SHIF payable", account_type="liability", created_by=users[0].id),
        AccountingAccount(organization_id=org.id, code="2140", name="Housing Levy payable", account_type="liability", created_by=users[0].id),
        AccountingAccount(organization_id=org.id, code="2150", name="Pension payable", account_type="liability", created_by=users[0].id),
        AccountingAccount(organization_id=org.id, code="1000", name="Operating bank", account_type="asset", created_by=users[0].id),
        AccountingAccount(organization_id=org.id, code="2160", name="Other deductions payable", account_type="liability", created_by=users[0].id),
    ]
    db.add_all(accounts)
    db.commit()
    account_ids = [x.id for x in accounts]
    org_id, branch_id, other_branch_id = org.id, branch.id, other_branch.id
    db.close()

    actor = {"user": users[0], "role": "hr_admin", "branch_scope": branch_id}

    def override_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    def override_user():
        return actor["user"]

    def override_membership():
        return type("MembershipContext", (), {
            "organization_id": org_id, "role": actor["role"], "branch_scope": actor["branch_scope"]
        })()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_user
    app.dependency_overrides[active_membership] = override_membership
    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def test_lifespan(_app):
        yield

    app.router.lifespan_context = test_lifespan

    try:
        with TestClient(app) as client:
            employee = client.post("/api/v1/hr/employees", json={
                "branch_id": branch_id, "employee_number": "PAY-001",
                "first_name": "Amina", "last_name": "Test",
                "hire_date": "2026-11-01", "base_salary": "20000.00",
                "currency": "KES", "pension_contribution": "1000.00",
                "scheduled_workdays_per_month": "26.00", "overtime_multiplier": "1.50",
                "recurring_allowances": {"transport": "1000.00"},
                "recurring_benefits": {"housing": "500.00"},
            })
            assert employee.status_code == 201, employee.text
            employee_id = employee.json()["id"]
            actor["user"], actor["role"] = users[1], "hr_manager"
            submitted_employee = client.post(f"/api/v1/hr/employees/{employee_id}/employment-status", json={
                "status": "pending_approval", "reason": "Employee master data submitted for independent review",
            })
            assert submitted_employee.status_code == 200, submitted_employee.text
            activated_employee = client.post(f"/api/v1/hr/employees/{employee_id}/employment-status", json={
                "status": "active", "reason": "Independent HR approver verified onboarding records",
            })
            assert activated_employee.status_code == 200, activated_employee.text
            actor["user"], actor["role"] = users[0], "hr_admin"

            attendance = client.post("/api/v1/hr/attendance", json={
                "employee_id": employee_id, "work_date": "2026-11-08",
                "clock_in": "2026-11-08T08:00:00+03:00",
                "clock_out": "2026-11-08T18:00:00+03:00",
                "break_minutes": 60, "scheduled_minutes": 480,
                "idempotency_key": "attendance-pay-001-20261108",
            })
            assert attendance.status_code == 201, attendance.text
            attendance_id = attendance.json()["id"]
            assert attendance.json()["worked_minutes"] == 540
            assert attendance.json()["overtime_minutes"] == 60
            duplicate_attendance = client.post("/api/v1/hr/attendance", json={
                "employee_id": employee_id, "work_date": "2026-11-08",
                "clock_in": "2026-11-08T08:00:00+03:00",
                "clock_out": "2026-11-08T18:00:00+03:00",
                "break_minutes": 60, "scheduled_minutes": 480,
                "idempotency_key": "attendance-pay-001-20261108",
            })
            assert duplicate_attendance.status_code == 201
            actor["user"], actor["role"] = users[1], "hr_manager"
            attendance_approved = client.post(
                f"/api/v1/hr/attendance/{attendance_id}/decision",
                json={"decision": "approved", "note": "Timesheet checked"},
            )
            assert attendance_approved.status_code == 200, attendance_approved.text
            assert attendance_approved.json()["status"] == "approved"
            actor["user"], actor["role"] = users[0], "hr_admin"
            self_approval = client.post(
                f"/api/v1/hr/attendance/{attendance_id}/decision",
                json={"decision": "approved"},
            )
            assert self_approval.status_code == 409

            earning = client.post(f"/api/v1/hr/employees/{employee_id}/payroll-adjustments", json={
                "adjustment_type": "earning", "amount": "1000.00",
                "effective_date": "2026-11-15", "description": "Approved performance bonus",
                "reason": "Monthly performance target achieved",
                "idempotency_key": "payroll-bonus-2026-11",
            })
            assert earning.status_code == 201, earning.text
            assert earning.json()["status"] == "pending"
            deduction = client.post(f"/api/v1/hr/employees/{employee_id}/payroll-adjustments", json={
                "adjustment_type": "deduction", "amount": "200.00",
                "effective_date": "2026-11-20", "description": "Staff loan recovery",
                "reason": "Employee-authorized loan repayment",
                "idempotency_key": "payroll-loan-2026-11",
            })
            assert deduction.status_code == 201, deduction.text
            self_approval = client.post(
                f"/api/v1/hr/payroll-adjustments/{earning.json()['id']}/decision",
                json={"decision": "approved"},
            )
            assert self_approval.status_code == 409
            actor["user"], actor["role"] = users[1], "hr_manager"
            approved_earning = client.post(
                f"/api/v1/hr/payroll-adjustments/{earning.json()['id']}/decision",
                json={"decision": "approved", "note": "Evidence reviewed"},
            )
            approved_deduction = client.post(
                f"/api/v1/hr/payroll-adjustments/{deduction.json()['id']}/decision",
                json={"decision": "approved", "note": "Authorization checked"},
            )
            assert approved_earning.status_code == 200, approved_earning.text
            assert approved_deduction.status_code == 200, approved_deduction.text
            actor["user"], actor["role"] = users[0], "payroll_manager"
            rule = client.post("/api/v1/payroll/rule-sets", json={
                "effective_from": "2026-02-01", "currency": "KES",
                "paye_bands": [
                    {"lower_bound": "0", "upper_bound": "24000", "rate": "0.10"},
                    {"lower_bound": "24000", "upper_bound": "32333", "rate": "0.25"},
                    {"lower_bound": "32333", "upper_bound": "500000", "rate": "0.30"},
                    {"lower_bound": "500000", "upper_bound": "800000", "rate": "0.325"},
                    {"lower_bound": "800000", "upper_bound": None, "rate": "0.35"},
                ],
                "personal_relief": "2400.00",
                "pension_tax_deductible_limit": "30000.00",
                "nssf_tiers": [
                    {"lower_bound": "0", "upper_bound": "9000", "employee_rate": "0.06", "employer_rate": "0.06"},
                    {"lower_bound": "9000", "upper_bound": "108000", "employee_rate": "0.06", "employer_rate": "0.06"},
                ],
                "shif_rate": "0.0275",
                "shif_minimum": "300.00",
                "insurance_relief_rate": "0.15",
                "insurance_relief_monthly_limit": "5000.00",
                "mortgage_interest_monthly_limit": "30000.00",
                "post_retirement_medical_monthly_limit": "15000.00",
                "housing_levy_employee_rate": "0.015",
                "housing_levy_employer_rate": "0.015",
                "source_evidence": [
                    {"authority": "KRA", "url": "https://www.kra.go.ke/individual/filing-paying/types-of-taxes/individual-income-tax", "title": "KRA individual PAYE bands, personal relief and tax reliefs", "effective_date": "2023-07-01", "checked_on": "2026-11-19"},
                    {"authority": "NSSF", "url": "https://www.nssf.or.ke/notice-to-employers-year-4-2026-nssf-contribution-rates/notice", "title": "NSSF Year 4 contribution limits effective February 2026", "effective_date": "2026-02-01", "checked_on": "2026-11-19"},
                    {"authority": "SHA", "url": "https://new.kenyalaw.org/akn/ke/act/ln/2024/49/eng%402024-09-20/source", "title": "Social Health Insurance Regulations 2024: 2.75 percent and KES 300 minimum", "effective_date": "2024-10-01", "checked_on": "2026-11-19"},
                ],
            })
            assert rule.status_code == 201, rule.text
            rule_id = rule.json()["id"]
            assert client.post(f"/api/v1/payroll/rule-sets/{rule_id}/submit").status_code == 200

            actor["user"], actor["role"] = users[1], "payroll_approver"
            approved_rule = client.post(f"/api/v1/payroll/rule-sets/{rule_id}/approve")
            assert approved_rule.status_code == 200, approved_rule.text
            assert approved_rule.json()["status"] == "active"

            # HR administrators are authorized payroll preparers; approval remains independent.
            actor["user"], actor["role"] = users[0], "hr_admin"
            run = client.post("/api/v1/payroll/runs", json={
                "branch_id": branch_id, "period_start": "2026-11-01",
                "period_end": "2026-11-30", "employee_ids": [employee_id],
                "idempotency_key": "payroll-2026-11-hq",
            })
            assert run.status_code == 201, run.text
            run_id = run.json()["id"]
            assert run.json()["gross_total"] == "22644.23"
            assert run.json()["employer_cost_total"] == "24317.88"
            assert client.post(f"/api/v1/payroll/runs/{run_id}/submit").status_code == 200

            actor["user"], actor["role"] = users[1], "payroll_approver"
            approved_run = client.post(f"/api/v1/payroll/runs/{run_id}/approve")
            assert approved_run.status_code == 200, approved_run.text
            assert approved_run.json()["status"] == "approved"

            slips = client.get(f"/api/v1/payroll/runs/{run_id}/payslips")
            assert slips.status_code == 200, slips.text
            assert len(slips.json()) == 1
            assert slips.json()[0]["employee_id"] == employee_id
            payroll_snapshot = slips.json()[0]["snapshot"]
            assert payroll_snapshot["housing_levy_base"] == "21000.00"
            assert payroll_snapshot["housing_levy_employee"] == "315.00"
            from decimal import Decimal
            assert Decimal(slips.json()[0]["net_pay"]) == (
                Decimal(payroll_snapshot["gross_pay"]) - Decimal(payroll_snapshot["total_deductions"])
            )
            assert slips.json()[0]["snapshot"]["overtime_minutes"] == 60
            assert slips.json()[0]["snapshot"]["overtime_earnings"] == "144.23"
            assert slips.json()[0]["snapshot"]["one_off_earnings"] == "1000.00"
            assert slips.json()[0]["snapshot"]["one_off_deductions"] == "200.00"
            assert len(slips.json()[0]["snapshot"]["one_off_adjustments"]) == 2
            pdf = client.get(f"/api/v1/payroll/runs/{run_id}/payslips.pdf")
            assert pdf.status_code == 200, pdf.text
            assert pdf.headers["content-type"].startswith("application/pdf")
            assert 'attachment; filename="onecore-payslips-run-' in pdf.headers["content-disposition"]
            assert pdf.content.startswith(b"%PDF-")
            # A payroll manager scoped to a different branch cannot export this run.
            actor["branch_scope"] = other_branch_id
            cross_branch_pdf = client.get(f"/api/v1/payroll/runs/{run_id}/payslips.pdf")
            assert cross_branch_pdf.status_code == 404
            actor["branch_scope"] = branch_id
            actor["user"], actor["role"] = users[2], "employee"
            forbidden_pdf = client.get(f"/api/v1/payroll/runs/{run_id}/payslips.pdf")
            assert forbidden_pdf.status_code == 403
            actor["user"], actor["role"] = users[0], "hr_admin"
            adjustments = client.get("/api/v1/hr/payroll-adjustments")
            assert adjustments.status_code == 200
            assert {x["status"] for x in adjustments.json()} == {"applied"}
            assert {x["payroll_run_id"] for x in adjustments.json()} == {run_id}

            actor["user"], actor["role"], actor["branch_scope"] = users[3], "payroll_accounting", branch_id
            mapping = client.put("/api/v1/payroll/accounting-mapping", json={
                "salary_expense_account_id": account_ids[0],
                "employer_contribution_expense_account_id": account_ids[1],
                "net_payable_account_id": account_ids[2],
                "paye_payable_account_id": account_ids[3],
                "nssf_payable_account_id": account_ids[4],
                "shif_payable_account_id": account_ids[5],
                "housing_levy_payable_account_id": account_ids[6],
                "pension_payable_account_id": account_ids[7],
                "bank_account_id": account_ids[8],
                "other_deductions_payable_account_id": account_ids[9],
            })
            assert mapping.status_code == 200, mapping.text
            posted = client.post(f"/api/v1/payroll/runs/{run_id}/post-to-accounting")
            assert posted.status_code == 201, posted.text
            assert posted.json()["status"] == "pending_approval"
            assert posted.json()["debits"] == "24317.88"
            assert posted.json()["credits"] == "24317.88"

            # General-ledger approval is independent from payroll preparation and accounting posting.
            actor["user"], actor["role"], actor["branch_scope"] = users[4], "org_admin", "*"
            journal_approval = client.post(f"/api/v1/accounting/journals/{posted.json()['journal_id']}/approve")
            assert journal_approval.status_code == 200, journal_approval.text
            assert journal_approval.json()["status"] == "posted"

            actor["user"], actor["role"] = users[2], "payroll_payment"
            paid_without_evidence = client.post(f"/api/v1/payroll/runs/{run_id}/mark-paid",
                               json={"payment_reference": "BANK-REF-2026-11"})
            assert paid_without_evidence.status_code == 409
            assert "bank statement" in paid_without_evidence.json()["detail"].lower()

            actor["user"], actor["role"] = users[0], "payroll_manager"
            batch = client.post("/api/v1/payroll/payment-batches", json={
                "payroll_run_ids": [run_id], "idempotency_key": "payroll-batch-2026-11-001"
            })
            assert batch.status_code == 201, batch.text
            batch_id = batch.json()["id"]
            assert client.post(f"/api/v1/payroll/payment-batches/{batch_id}/submit").status_code == 200
            actor["user"], actor["role"] = users[1], "payroll_approver"
            approved_batch = client.post(f"/api/v1/payroll/payment-batches/{batch_id}/approve")
            assert approved_batch.status_code == 200, approved_batch.text
            actor["user"], actor["role"] = users[2], "payroll_payment"
            instruction = client.post(f"/api/v1/payroll/payment-batches/{batch_id}/settlements", json={
                "items": [{"payroll_run_id": run_id, "payment_reference": "BANK-REF-2026-11"}]
            })
            assert instruction.status_code == 200, instruction.text
            assert instruction.json()["instructions"][0]["status"] == "submitted"
            assert instruction.json()["batch"]["status"] == "submitted"
            from app.core.hr_payroll_models import PayrollRun
            with TestingSession() as check_db:
                approved_run = check_db.query(PayrollRun).filter_by(id=run_id).one()
                assert approved_run.status == "approved"
                statement_amount = str(approved_run.net_total)
            # The accounting poster cannot confirm the same payroll settlement.
            actor["user"], actor["role"], actor["branch_scope"] = users[3], "payroll_accounting", "*"
            statement = client.post("/api/v1/payroll/bank-statements/import", json={
                "lines": [{"transaction_date": "2026-11-30", "reference": "BANK-REF-2026-11",
                           "amount": statement_amount, "currency": "KES"}]
            })
            assert statement.status_code == 201, statement.text
            assert statement.json()[0]["status"] == "exception"
            assert "accounting poster" in statement.json()[0]["match_note"].lower()
            from app.core.hr_payroll_models import PayrollPaymentBatchItem
            with TestingSession() as check_db:
                payment_item = check_db.query(PayrollPaymentBatchItem).filter_by(
                    batch_id=batch_id, payroll_run_id=run_id
                ).one()
                payment_item_id = payment_item.id
            actor["user"], actor["role"], actor["branch_scope"] = users[2], "payroll_accounting", "*"
            resolved = client.post(f"/api/v1/payroll/bank-statements/{statement.json()[0]['id']}/resolve", json={
                "batch_item_id": payment_item_id, "note": "Independent finance reviewer matched the bank statement"
            })
            assert resolved.status_code == 200, resolved.text
            assert resolved.json()["status"] == "matched"
            with TestingSession() as check_db:
                settled_run = check_db.query(PayrollRun).filter_by(id=run_id).one()
                assert settled_run.status == "paid"
                assert settled_run.paid_at is not None

            # The browser/API reconciliation must independently tie the
            # immutable payslip snapshot, mapped GL accrual and matched bank
            # statement/settlement journal back to the same payroll run.
            actor["user"], actor["role"], actor["branch_scope"] = users[3], "payroll_accounting", "*"
            source_reconciliation = client.get(
                f"/api/v1/payroll/runs/{run_id}/source-reconciliation"
            )
            assert source_reconciliation.status_code == 200, source_reconciliation.text
            source_checks = source_reconciliation.json()["checks"]
            assert source_checks["payslips"]["ready"] is True
            assert source_checks["payroll_accrual_journal"]["ready"] is True
            assert source_checks["bank_confirmed_payments"]["ready"] is True
            assert source_checks["statutory_provider_receipts"]["ready"] is False

            actor["user"], actor["role"], actor["branch_scope"] = users[0], "payroll_manager", branch_id
            december = client.post("/api/v1/payroll/runs", json={
                "branch_id": branch_id, "period_start": "2026-12-01",
                "period_end": "2026-12-31", "employee_ids": [employee_id],
                "idempotency_key": "payroll-2026-12-hq-original",
            })
            assert december.status_code == 201, december.text
            december_id = december.json()["id"]
            assert client.post(f"/api/v1/payroll/runs/{december_id}/submit").status_code == 200

            actor["user"], actor["role"] = users[1], "payroll_approver"
            assert client.post(f"/api/v1/payroll/runs/{december_id}/approve").status_code == 200

            actor["user"], actor["role"] = users[3], "payroll_accounting"
            december_post = client.post(f"/api/v1/payroll/runs/{december_id}/post-to-accounting")
            assert december_post.status_code == 201, december_post.text
            actor["user"], actor["role"], actor["branch_scope"] = users[4], "org_admin", "*"
            approved_december_journal = client.post(
                f"/api/v1/accounting/journals/{december_post.json()['journal_id']}/approve"
            )
            assert approved_december_journal.status_code == 200, approved_december_journal.text
            actor["user"], actor["role"], actor["branch_scope"] = users[3], "payroll_accounting", branch_id
            reversed_journal = client.post(
                f"/api/v1/payroll/runs/{december_id}/reverse-accounting-journal",
                json={"reason": "Correction required before payment"},
            )
            assert reversed_journal.status_code == 200, reversed_journal.text
            assert reversed_journal.json()["status"] == "reversed"
            from app.core.hr_payroll_models import PayrollRun
            with TestingSession() as check_db:
                cancelled_run = check_db.query(PayrollRun).filter_by(id=december_id).one()
                assert cancelled_run.status == "cancelled"
                active_period_run = check_db.query(PayrollRun).filter_by(
                    organization_id=org_id, branch_id=branch_id,
                    period_start=cancelled_run.period_start, period_end=cancelled_run.period_end,
                ).filter(PayrollRun.status != "cancelled").first()
                assert active_period_run is None

            actor["role"] = "payroll_manager"
            replacement = client.post("/api/v1/payroll/runs", json={
                "branch_id": branch_id, "period_start": "2026-12-01",
                "period_end": "2026-12-31", "employee_ids": [employee_id],
                "idempotency_key": "payroll-2026-12-hq-corrected",
            })
            assert replacement.status_code == 201, replacement.text
            assert replacement.json()["id"] != december_id

            actor["role"] = "staff"
            forbidden = client.get(f"/api/v1/payroll/runs/{run_id}/payslips")
            assert forbidden.status_code == 403
            forbidden_pdf = client.get(f"/api/v1/payroll/runs/{run_id}/payslips.pdf")
            assert forbidden_pdf.status_code == 403

            # Termination is audited and excludes the employee from later payroll.
            actor["user"], actor["role"], actor["branch_scope"] = users[0], "hr_admin", other_branch_id
            new_employee = client.post("/api/v1/hr/employees", json={
                "branch_id": other_branch_id, "employee_number": "EMP-TERMINATE",
                "first_name": "Grace", "last_name": "Exit", "hire_date": "2026-01-01",
                "base_salary": "18000.00", "currency": "KES",
            })
            assert new_employee.status_code == 201, new_employee.text
            employee_id = new_employee.json()["id"]
            actor["user"], actor["role"] = users[1], "hr_manager"
            submit_exit_employee = client.post(f"/api/v1/hr/employees/{employee_id}/employment-status", json={
                "status": "pending_approval", "reason": "Employee record submitted for independent activation",
            })
            assert submit_exit_employee.status_code == 200, submit_exit_employee.text
            activate_exit_employee = client.post(f"/api/v1/hr/employees/{employee_id}/employment-status", json={
                "status": "active", "reason": "Independent approver verified employment details",
            })
            assert activate_exit_employee.status_code == 200, activate_exit_employee.text
            actor["user"], actor["role"] = users[0], "hr_admin"

            actor["branch_scope"] = branch_id
            linked_email = client.patch(f"/api/v1/hr/employees/{employee.json()['id']}", json={
                "email": "amina@example.test",
            })
            assert linked_email.status_code == 200, linked_email.text
            actor["branch_scope"] = other_branch_id
            duplicate_email = client.patch(f"/api/v1/hr/employees/{employee_id}", json={
                "email": "AMINA@example.test",
            })
            assert duplicate_email.status_code == 409
            actor["role"] = "hr_manager"
            restricted_email_change = client.patch(f"/api/v1/hr/employees/{employee_id}", json={
                "email": "new-employee@example.test",
            })
            assert restricted_email_change.status_code == 403
            actor["role"] = "hr_admin"

            # Employee master-data updates are partial, audited and branch-scoped.
            updated_profile = client.patch(f"/api/v1/hr/employees/{employee_id}", json={
                "job_title": "Senior Finance Officer", "department": "Finance",
            })
            assert updated_profile.status_code == 200, updated_profile.text
            assert updated_profile.json()["job_title"] == "Senior Finance Officer"
            assert updated_profile.json()["department"] == "Finance"
            assert updated_profile.json()["base_salary"] == "18000.00"

            audit_db = TestingSession()
            try:
                profile_event = audit_db.query(AuditEvent).filter_by(
                    organization_id=org_id, action="hr.employee.profile_updated",
                    resource_id=str(employee_id),
                ).one()
                assert "job_title" in profile_event.detail
                assert "department" in profile_event.detail
                assert "base_salary" not in profile_event.detail
                assert "18000" not in profile_event.detail
            finally:
                audit_db.close()

            actor["role"] = "staff"
            unauthorized_edit = client.patch(f"/api/v1/hr/employees/{employee_id}", json={
                "job_title": "Unauthorized change",
            })
            assert unauthorized_edit.status_code == 403
            actor["role"] = "hr_admin"

            duplicate_number = client.patch(f"/api/v1/hr/employees/{employee_id}", json={
                "employee_number": "PAY-001",
            })
            assert duplicate_number.status_code == 409

            cross_branch_edit = client.patch(f"/api/v1/hr/employees/{employee_id}", json={
                "branch_id": branch_id,
            })
            assert cross_branch_edit.status_code == 404
            unscoped_branch_edit = client.patch(f"/api/v1/hr/employees/{employee_id}", json={
                "branch_id": None,
            })
            assert unscoped_branch_edit.status_code == 422

            empty_edit = client.patch(f"/api/v1/hr/employees/{employee_id}", json={})
            assert empty_edit.status_code == 422
            null_salary = client.patch(f"/api/v1/hr/employees/{employee_id}", json={"base_salary": None})
            assert null_salary.status_code == 422
            unapproved_salary_edit = client.patch(f"/api/v1/hr/employees/{employee_id}", json={
                "job_title": "Changed without contract", "base_salary": "30000.00",
            })
            assert unapproved_salary_edit.status_code == 422

            direct_termination = client.post(
                f"/api/v1/hr/employees/{new_employee.json()['id']}/employment-status",
                json={"status": "terminated", "termination_date": "2026-11-15",
                      "reason": "Employment contract ended"},
            )
            assert direct_termination.status_code == 422, direct_termination.text

            # Approved offboarding schedules final-pay proration but does not deactivate access yet.
            offboarding = client.post(f"/api/v1/hr/employees/{employee_id}/offboarding", json={
                "final_status": "terminated", "final_working_date": "2026-11-15",
                "reason": "Employment contract ended after approved notice",
                "assets_to_return": [],
            })
            assert offboarding.status_code == 201, offboarding.text
            offboarding_id = offboarding.json()["id"]
            actor["user"], actor["role"] = users[1], "hr_manager"
            offboarding_approved = client.post(f"/api/v1/hr/offboarding/{offboarding_id}/decision", json={
                "decision": "approved", "note": "Independent HR approver reviewed the exit request",
            })
            assert offboarding_approved.status_code == 200, offboarding_approved.text
            actor["user"], actor["role"] = users[0], "payroll_manager"
            final_run = client.post("/api/v1/payroll/runs", json={
                "branch_id": other_branch_id, "period_start": "2026-11-01",
                "period_end": "2026-11-30", "employee_ids": [employee_id],
                "idempotency_key": "payroll-final-employee-november-2026",
            })
            assert final_run.status_code == 201, final_run.text
            final_run_id = final_run.json()["id"]
            assert final_run.json()["gross_total"] == "9000.00"
            assert client.post(f"/api/v1/payroll/runs/{final_run_id}/submit").status_code == 200
            actor["user"], actor["role"] = users[1], "payroll_approver"
            final_approved = client.post(f"/api/v1/payroll/runs/{final_run_id}/approve")
            assert final_approved.status_code == 200, final_approved.text
            actor["user"], actor["role"] = users[3], "payroll_accounting"
            final_posted = client.post(f"/api/v1/payroll/runs/{final_run_id}/post-to-accounting")
            assert final_posted.status_code == 201, final_posted.text
            actor["user"], actor["role"] = users[0], "payroll_manager"
            final_batch = client.post("/api/v1/payroll/payment-batches", json={
                "payroll_run_ids": [final_run_id], "idempotency_key": "payroll-final-batch-2026-11"
            })
            assert final_batch.status_code == 201, final_batch.text
            final_batch_id = final_batch.json()["id"]
            assert client.post(f"/api/v1/payroll/payment-batches/{final_batch_id}/submit").status_code == 200
            actor["user"], actor["role"] = users[1], "payroll_approver"
            final_batch_approved = client.post(f"/api/v1/payroll/payment-batches/{final_batch_id}/approve")
            assert final_batch_approved.status_code == 200, final_batch_approved.text
            actor["user"], actor["role"] = users[2], "payroll_payment"
            final_instruction = client.post(f"/api/v1/payroll/payment-batches/{final_batch_id}/settlements", json={
                "items": [{"payroll_run_id": final_run_id, "payment_reference": "BANK-REF-FINAL-EMPLOYEE-2026-11"}]
            })
            assert final_instruction.status_code == 200, final_instruction.text
            with TestingSession() as check_db:
                final_run_row = check_db.query(PayrollRun).filter_by(id=final_run_id).one()
                final_statement_amount = str(final_run_row.net_total)
                final_batch_item = check_db.query(PayrollPaymentBatchItem).filter_by(
                    batch_id=final_batch_id, payroll_run_id=final_run_id
                ).one()
                final_batch_item_id = final_batch_item.id
            actor["user"], actor["role"] = users[3], "payroll_accounting"
            final_statement = client.post("/api/v1/payroll/bank-statements/import", json={
                "lines": [{"transaction_date": "2026-11-30",
                           "reference": "BANK-REF-FINAL-EMPLOYEE-2026-11",
                           "amount": final_statement_amount, "currency": "KES"}]
            })
            assert final_statement.status_code == 201, final_statement.text
            actor["user"], actor["role"] = users[2], "payroll_accounting"
            final_resolved = client.post(f"/api/v1/payroll/bank-statements/{final_statement.json()[0]['id']}/resolve", json={
                "batch_item_id": final_batch_item_id, "note": "Independent reviewer confirmed final payroll settlement"
            })
            assert final_resolved.status_code == 200, final_resolved.text
            actor["user"], actor["role"] = users[0], "hr_admin"
            offboarding_completed = client.post(f"/api/v1/hr/offboarding/{offboarding_id}/complete", json={
                "final_payroll_run_id": final_run_id, "leave_balance_reviewed": True,
                "leave_balance_note": "Outstanding leave balance reviewed and signed off",
                "assets_returned": False, "asset_return_note": "",
                "final_documents_reference": "private-file:final-employee-exit-pack",
            })
            assert offboarding_completed.status_code == 200, offboarding_completed.text
            assert offboarding_completed.json()["employment_status"] == "terminated"
            assert offboarding_completed.json()["termination_date"] == "2026-11-15T23:59:59.999999+00:00"
            immutable_terminated_profile = client.patch(f"/api/v1/hr/employees/{employee_id}", json={
                "job_title": "Archived role",
            })
            assert immutable_terminated_profile.status_code == 409

            actor["user"], actor["role"] = users[0], "payroll_manager"
            excluded = client.post("/api/v1/payroll/runs", json={
                "branch_id": other_branch_id, "period_start": "2026-12-01",
                "period_end": "2026-12-31", "employee_ids": [employee_id],
                "idempotency_key": "payroll-terminated-employee-december-2026",
            })
            assert excluded.status_code == 404
    finally:
        app.router.lifespan_context = original_lifespan
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()
