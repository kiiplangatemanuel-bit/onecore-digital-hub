from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import (
    AccountingAccount, AccountingInvoice, AccountingJournal, AccountingJournalLine,
    Membership, Organization, User,
)
from app.core.hr_payroll_models import PayrollRuleSet, PayrollRun, PayrollPayslip, PayrollAccountingLink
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


def test_source_to_gl_report_reconciles_payroll_from_immutable_payslips():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            organization = Organization(name="Payroll tenant", slug="payroll-tenant", currency="KES")
            user = User(email="payroll-recon@example.test", password_hash="unused")
            db.add_all([organization, user])
            db.flush()
            membership = Membership(
                user_id=user.id, organization_id=organization.id, role="org_admin",
                is_active=True, branch_scope="*",
            )
            db.add(membership)
            expense_salary = AccountingAccount(organization_id=organization.id, code="5100", name="Salaries", account_type="expense", created_by=user.id, is_active=True)
            expense_employer = AccountingAccount(organization_id=organization.id, code="5110", name="Employer contributions", account_type="expense", created_by=user.id, is_active=True)
            liability_net = AccountingAccount(organization_id=organization.id, code="2100", name="Net payroll payable", account_type="liability", created_by=user.id, is_active=True)
            liability_paye = AccountingAccount(organization_id=organization.id, code="2110", name="PAYE payable", account_type="liability", created_by=user.id, is_active=True)
            liability_nssf = AccountingAccount(organization_id=organization.id, code="2120", name="NSSF payable", account_type="liability", created_by=user.id, is_active=True)
            liability_shif = AccountingAccount(organization_id=organization.id, code="2130", name="SHIF payable", account_type="liability", created_by=user.id, is_active=True)
            liability_housing = AccountingAccount(organization_id=organization.id, code="2140", name="Housing levy payable", account_type="liability", created_by=user.id, is_active=True)
            liability_pension = AccountingAccount(organization_id=organization.id, code="2150", name="Pension payable", account_type="liability", created_by=user.id, is_active=True)
            accounts = [expense_salary, expense_employer, liability_net, liability_paye, liability_nssf, liability_shif, liability_housing, liability_pension]
            db.add_all(accounts)
            db.flush()
            rules = PayrollRuleSet(
                organization_id=organization.id, version=1,
                effective_from=datetime(2026, 1, 1, tzinfo=timezone.utc),
                currency="KES", rules={}, source_evidence=[], status="approved", created_by=user.id,
                submitted_by=user.id, approved_by=user.id,
                approved_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
            )
            db.add(rules)
            db.flush()
            run = PayrollRun(
                organization_id=organization.id, branch_id=None, rule_set_id=rules.id,
                period_start=datetime(2026, 11, 1, tzinfo=timezone.utc),
                period_end=datetime(2026, 11, 30, tzinfo=timezone.utc),
                status="approved", currency="KES", employee_count=1,
                gross_total=Decimal("1000.00"), deductions_total=Decimal("200.00"),
                net_total=Decimal("800.00"), employer_cost_total=Decimal("50.00"),
                idempotency_key="payroll-run-recon-001", calculation_snapshot={},
                created_by=user.id, submitted_by=user.id, approved_by=user.id,
                approved_at=datetime(2026, 11, 30, tzinfo=timezone.utc),
            )
            db.add(run)
            db.flush()
            slip = PayrollPayslip(
                organization_id=organization.id, payroll_run_id=run.id, employee_id=1,
                employee_number="EMP-001", employee_name="Test Employee", currency="KES",
                gross_pay=Decimal("1000.00"), taxable_pay=Decimal("1000.00"),
                paye=Decimal("100.00"), nssf_employee=Decimal("50.00"),
                shif_employee=Decimal("20.00"), housing_levy_employee=Decimal("10.00"),
                pension_employee=Decimal("20.00"), total_deductions=Decimal("200.00"),
                net_pay=Decimal("800.00"), nssf_employer=Decimal("30.00"),
                housing_levy_employer=Decimal("20.00"), snapshot={"one_off_deductions": "0.00"},
            )
            db.add(slip)
            journal = AccountingJournal(
                organization_id=organization.id, branch_id=None, journal_number="PAY-001",
                reference=f"PAYROLL-RUN-{run.id}", memo="Payroll accrual", status="posted",
                entry_date=datetime(2026, 11, 30, tzinfo=timezone.utc),
                created_by=user.id, posted_by=user.id,
                posted_at=datetime(2026, 11, 30, tzinfo=timezone.utc),
            )
            db.add(journal)
            db.flush()
            mapping = {
                "salary_expense_account_id": expense_salary.id,
                "employer_contribution_expense_account_id": expense_employer.id,
                "net_payable_account_id": liability_net.id,
                "paye_payable_account_id": liability_paye.id,
                "nssf_payable_account_id": liability_nssf.id,
                "shif_payable_account_id": liability_shif.id,
                "housing_levy_payable_account_id": liability_housing.id,
                "pension_payable_account_id": liability_pension.id,
                "bank_account_id": None,
                "other_deductions_payable_account_id": None,
            }
            db.add(PayrollAccountingLink(
                organization_id=organization.id, payroll_run_id=run.id,
                journal_id=journal.id, mapping_snapshot=mapping, created_by=user.id,
            ))
            journal_amounts = [
                (expense_salary, "1000.00", "0.00"),
                (expense_employer, "50.00", "0.00"),
                (liability_net, "0.00", "800.00"),
                (liability_paye, "0.00", "100.00"),
                (liability_nssf, "0.00", "80.00"),
                (liability_shif, "0.00", "20.00"),
                (liability_housing, "0.00", "30.00"),
                (liability_pension, "0.00", "20.00"),
            ]
            for account, debit, credit in journal_amounts:
                db.add(AccountingJournalLine(
                    organization_id=organization.id, journal_id=journal.id,
                    account_id=account.id, branch_id=None, description=account.name,
                    debit=Decimal(debit), credit=Decimal(credit),
                ))
            db.commit()

            result = accounting_source_reconciliation(
                start_date=None, end_date=None, membership=membership, db=db,
            )
            payroll_rows = [row for row in result["results"] if row["source_type"] == "payroll_accrual"]
            assert len(payroll_rows) == 1
            assert payroll_rows[0]["status"] == "reconciled", payroll_rows[0]
            assert payroll_rows[0]["debits"] == "1050.00"
            assert payroll_rows[0]["credits"] == "1050.00"
            assert result["summary"]["ready"] is True

            # A one-cent change to the posted NSSF liability must be visible as a variance.
            db.query(AccountingJournalLine).filter_by(
                journal_id=journal.id, account_id=liability_nssf.id,
            ).one().credit = Decimal("79.99")
            db.commit()
            changed = accounting_source_reconciliation(
                start_date=None, end_date=None, membership=membership, db=db,
            )
            changed_payroll = next(row for row in changed["results"] if row["source_type"] == "payroll_accrual")
            assert changed_payroll["status"] == "variance"
            assert any(item.startswith("payroll_gl_account_movement_mismatch") for item in changed_payroll["exceptions"])
            assert changed["summary"]["ready"] is False
    finally:
        engine.dispose()


