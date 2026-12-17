from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from types import SimpleNamespace
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.hr_payroll import (
    _require_posted_payroll_accrual, _assert_complete_statutory_rules, LeaveIn, EmploymentChangeIn, EmployeeTaxProfileIn, EmployeeIn, EMPLOYMENT_TRANSITIONS, PayrollRunIn, RuleSetIn, PayrollPaymentBatchIn, PayrollBatchSettlementIn, PayrollStatementImportIn, _calculate, _progressive_tax, _tiered_contribution, require_payroll_action, assert_approval_actor,
)
from app.core.hr_payroll_models import HREmployee, HRLeaveRequest, PayrollRuleSet, PayrollRun, PayrollPayslip, PayrollAccountingMapping, PayrollAccountingLink, HRAttendanceRecord, PayrollPaymentBatch, PayrollPaymentBatchItem, PayrollBankStatementLine
from app.core.models import AccountingJournal, Organization, User
from app.main import app


def evidence(authority, url):
    return {"authority": authority, "url": url, "title": authority + " official rates",
            "effective_date": "2026-01-01", "checked_on": "2026-11-08"}


def valid_rules(**overrides):
    values = {
        "effective_from": date(2026, 1, 1),
        "paye_bands": [
            {"lower_bound": "0", "upper_bound": "10000", "rate": "0.1"},
            {"lower_bound": "10000", "upper_bound": None, "rate": "0.2"},
        ],
        "personal_relief": "1000",
        "pension_tax_deductible_limit": "3000",
        "nssf_tiers": [
            {"lower_bound": "0", "upper_bound": "1000", "employee_rate": "0.06", "employer_rate": "0.06"},
            {"lower_bound": "1000", "upper_bound": "2000", "employee_rate": "0.06", "employer_rate": "0.06"},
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
            evidence("KRA", "https://www.kra.go.ke/"),
            evidence("NSSF", "https://www.nssf.or.ke/"),
            evidence("SHA", "https://sha.go.ke/"),
        ],
    }
    values.update(overrides)
    return values


def test_hr_payroll_domain_models_are_tenant_scoped_and_snapshotted():
    assert HREmployee.__tablename__ == "hr_employees"
    assert HRLeaveRequest.__tablename__ == "hr_leave_requests"
    assert PayrollRuleSet.__tablename__ == "payroll_rule_sets"
    assert PayrollRun.__tablename__ == "payroll_runs"
    assert PayrollPayslip.__tablename__ == "payroll_payslips"
    assert PayrollAccountingMapping.__tablename__ == "payroll_accounting_mappings"
    assert PayrollAccountingLink.__tablename__ == "payroll_accounting_links"
    assert "uq_payroll_run_org_idempotency" in {x.name for x in PayrollRun.__table__.indexes}
    assert "uq_payroll_payslip_run_employee" in {x.name for x in PayrollPayslip.__table__.indexes}


def test_hr_payroll_routes_are_registered():
    paths = app.openapi()["paths"]
    expected = {
        "/api/v1/hr/employees", "/api/v1/hr/employees/{employee_id}/employment-status",
        "/api/v1/hr/employees/{employee_id}/leave",
        "/api/v1/hr/leave-requests", "/api/v1/hr/leave-requests/{request_id}/decision",
        "/api/v1/hr/attendance", "/api/v1/hr/attendance/{attendance_id}/decision",
        "/api/v1/payroll/rule-sets", "/api/v1/payroll/rule-sets/{rule_set_id}/submit",
        "/api/v1/payroll/rule-sets/{rule_set_id}/approve", "/api/v1/payroll/runs",
        "/api/v1/payroll/runs/{run_id}/submit", "/api/v1/payroll/runs/{run_id}/approve",
        "/api/v1/payroll/runs/{run_id}/mark-paid", "/api/v1/payroll/runs/{run_id}/payslips",
        "/api/v1/payroll/runs/{run_id}/payslips/send",
        "/api/v1/payroll/runs/{run_id}/payslips/email-status",
        "/api/v1/payroll/runs/{run_id}/payslips/retry-email",
        "/api/v1/payroll/accounting-mapping", "/api/v1/payroll/runs/{run_id}/post-to-accounting",
        "/api/v1/payroll/runs/{run_id}/reverse-accounting-journal",
    }
    assert expected.issubset(paths)


def test_leave_request_requires_valid_dates_and_positive_days():
    request = LeaveIn(leave_type="annual", start_date="2026-11-10",
                      end_date="2026-11-12", days="3", reason="Annual leave")
    assert request.days == Decimal("3")
    with pytest.raises(ValidationError):
        LeaveIn(leave_type="annual", start_date="2026-11-12",
                end_date="2026-11-10", days="3")
    with pytest.raises(ValidationError):
        LeaveIn(leave_type="unknown", start_date="2026-11-10",
                end_date="2026-11-12", days="0")


def test_statutory_rule_sets_require_official_evidence_and_valid_bands():
    payload = RuleSetIn(**valid_rules())
    assert len(payload.paye_bands) == 2
    with pytest.raises(ValidationError):
        RuleSetIn(**valid_rules(source_evidence=[
            evidence("KRA", "https://example.com/"),
            evidence("NSSF", "https://www.nssf.or.ke/"),
            evidence("SHA", "https://sha.go.ke/"),
        ]))
    with pytest.raises(ValidationError):
        RuleSetIn(**valid_rules(paye_bands=[{"lower_bound": "0", "upper_bound": "10000", "rate": "0.1"}]))
    with pytest.raises(ValidationError):
        RuleSetIn(**valid_rules(paye_bands=[
            {"lower_bound": "0", "upper_bound": "10000", "rate": "0.1"},
            {"lower_bound": "9000", "upper_bound": None, "rate": "0.2"},
        ]))
    with pytest.raises(ValidationError):
        RuleSetIn(**valid_rules(nssf_tiers=[
            {"lower_bound": "0", "upper_bound": "1000", "employee_rate": "0.06", "employer_rate": "0.06"},
            {"lower_bound": "900", "upper_bound": "2000", "employee_rate": "0.06", "employer_rate": "0.06"},
        ]))


def test_payroll_calculation_uses_versioned_configured_rates_and_cent_rounding():
    employee = HREmployee(
        id=7, organization_id=1, employee_number="EMP-007",
        first_name="Ada", last_name="Learner", hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc), base_salary=Decimal("20000.00"),
        recurring_allowances={"transport": "1000.00"}, recurring_benefits={"housing": "500.00"},
        pension_contribution=Decimal("1000.00"),
    )
    rules = {
        "paye_bands": [
            {"lower_bound": "0", "upper_bound": "10000", "rate": "0.1"},
            {"lower_bound": "10000", "upper_bound": None, "rate": "0.2"},
        ],
        "personal_relief": "1000",
        "pension_tax_deductible_limit": "3000",
        "nssf_tiers": [
            {"lower_bound": "0", "upper_bound": "1000", "employee_rate": "0.06", "employer_rate": "0.06"},
            {"lower_bound": "1000", "upper_bound": "2000", "employee_rate": "0.06", "employer_rate": "0.06"},
        ],
        "shif_rate": "0.0275",
        "housing_levy_employee_rate": "0.015",
        "housing_levy_employer_rate": "0.015",
    }
    result = _calculate(employee, rules, date(2026, 1, 1), date(2026, 1, 31))
    assert result["gross_pay"] == "21500.00"
    assert result["proration_days"] == 31
    assert result["period_days"] == 31
    employee.hire_date = datetime(2026, 1, 16, tzinfo=timezone.utc)
    prorated = _calculate(employee, rules, date(2026, 1, 1), date(2026, 1, 31))
    assert prorated["proration_days"] == 16
    assert prorated["gross_pay"] == "11096.77"
    assert result["taxable_pay"] == "19473.75"
    assert result["nssf_employee"] == "120.00"
    assert result["nssf_employer"] == "120.00"
    assert result["shif_employee"] == "591.25"
    assert result["housing_levy_base"] == "21000.00"
    assert result["housing_levy_employee"] == "315.00"
    assert result["housing_levy_employer"] == "315.00"
    assert result["net_pay"] == "17579.00"
    assert _progressive_tax(Decimal("15000"), rules["paye_bands"]) == Decimal("2000.00")
    assert _tiered_contribution(Decimal("1500"), rules["nssf_tiers"], "employee_rate") == Decimal("90.00")



def test_kenya_2026_payroll_deducts_statutory_items_before_paye_and_applies_shif_minimum():
    employee = HREmployee(
        id=70, organization_id=1, employee_number="KE-TEST-070",
        first_name="Test", last_name="Employee",
        hire_date=datetime(2026, 2, 1, tzinfo=timezone.utc),
        base_salary=Decimal("10000.00"),
    )
    rules = {
        "paye_bands": [
            {"lower_bound": "0", "upper_bound": "24000", "rate": "0.10"},
            {"lower_bound": "24000", "upper_bound": "32333", "rate": "0.25"},
            {"lower_bound": "32333", "upper_bound": "500000", "rate": "0.30"},
            {"lower_bound": "500000", "upper_bound": "800000", "rate": "0.325"},
            {"lower_bound": "800000", "upper_bound": None, "rate": "0.35"},
        ],
        "personal_relief": "2400",
        "pension_tax_deductible_limit": "30000",
        "nssf_tiers": [
            {"lower_bound": "0", "upper_bound": "9000", "employee_rate": "0.06", "employer_rate": "0.06"},
            {"lower_bound": "9000", "upper_bound": "108000", "employee_rate": "0.06", "employer_rate": "0.06"},
        ],
        "shif_rate": "0.0275",
        "shif_minimum": "300",
        "housing_levy_employee_rate": "0.015",
        "housing_levy_employer_rate": "0.015",
    }
    result = _calculate(employee, rules, date(2026, 11, 1), date(2026, 11, 30))
    assert result["nssf_employee"] == "600.00"
    assert result["nssf_employer"] == "600.00"
    assert result["shif_employee"] == "300.00"
    assert result["housing_levy_employee"] == "150.00"
    assert result["housing_levy_employer"] == "150.00"
    assert result["taxable_pay"] == "8950.00"
    assert result["paye"] == "0.00"
    assert result["net_pay"] == "8950.00"


def test_hr_payroll_authorization_supports_maker_checker_roles():
    from app.core.authorization import ROLE_PERMISSIONS
    assert "manage" in ROLE_PERMISSIONS["org_admin"]
    assert "manage" not in ROLE_PERMISSIONS["accountant"]
    assert "manage" not in ROLE_PERMISSIONS["payroll_manager"]
    assert "manage" not in ROLE_PERMISSIONS["payroll_approver"]
    assert "manage" not in ROLE_PERMISSIONS["payroll_payment"]
    assert "create" not in ROLE_PERMISSIONS["payroll_manager"]
    assert "create" not in ROLE_PERMISSIONS["hr_manager"]
    assert "create" not in ROLE_PERMISSIONS["payroll_approver"]
    assert ROLE_PERMISSIONS["payroll_accounting"] == {"read"}



def test_payroll_run_requires_full_calendar_month_and_unique_employee_ids():
    payload = PayrollRunIn(period_start="2026-02-01", period_end="2026-02-28",
                           employee_ids=[1, 2], idempotency_key="payroll-feb-2026")
    assert payload.period_end == date(2026, 2, 28)
    with pytest.raises(ValidationError):
        PayrollRunIn(period_start="2026-02-01", period_end="2026-02-27",
                     employee_ids=[1], idempotency_key="payroll-feb-2026")
    with pytest.raises(ValidationError):
        PayrollRunIn(period_start="2026-02-01", period_end="2026-02-28",
                     employee_ids=[1, 1], idempotency_key="payroll-feb-2026")


def test_maker_checker_prevents_self_approval_for_all_roles():
    from app.core.authorization import ROLE_PERMISSIONS

    admin = SimpleNamespace(role="org_admin", organization_id=12)
    assert "manage" in ROLE_PERMISSIONS["org_admin"]
    for resource in ("rule set", "payroll run", "payment batch"):
        with pytest.raises(HTTPException) as exc:
            assert_approval_actor(admin, 6, 6, 6, resource)
        assert exc.value.status_code == 409
    assert_approval_actor(admin, 6, 5, 5, "payroll run")

    specialist = SimpleNamespace(role="payroll_approver", organization_id=12)
    assert_approval_actor(specialist, 8, 6, 7, "payroll run")
    with pytest.raises(HTTPException) as exc:
        assert_approval_actor(specialist, 6, 6, 7, "payroll run")
    assert exc.value.status_code == 409


def test_payroll_actions_are_separated_by_role():
    require_payroll_action(SimpleNamespace(role="payroll_manager"), "prepare")
    require_payroll_action(SimpleNamespace(role="payroll_approver"), "approve")
    require_payroll_action(SimpleNamespace(role="payroll_payment"), "pay")
    with pytest.raises(HTTPException):
        require_payroll_action(SimpleNamespace(role="payroll_manager"), "approve")
    with pytest.raises(HTTPException):
        require_payroll_action(SimpleNamespace(role="payroll_approver"), "prepare")
    with pytest.raises(HTTPException):
        require_payroll_action(SimpleNamespace(role="payroll_payment"), "prepare")



def test_attendance_domain_model_and_overtime_duration_validation():
    assert HRAttendanceRecord.__tablename__ == "hr_attendance_records"
    assert "uq_hr_attendance_org_employee_date" in {x.name for x in HRAttendanceRecord.__table__.indexes}
    from app.api.hr_payroll import AttendanceIn
    payload = AttendanceIn(
        employee_id=1, work_date="2026-11-08",
        clock_in="2026-11-08T08:00:00+03:00",
        clock_out="2026-11-08T18:00:00+03:00",
        break_minutes=60, scheduled_minutes=480,
        idempotency_key="attendance-emp1-20261108",
    )
    worked = int((payload.clock_out - payload.clock_in).total_seconds() // 60) - payload.break_minutes
    assert worked == 540
    assert worked - payload.scheduled_minutes == 60
    with pytest.raises(ValidationError):
        AttendanceIn(
            employee_id=1, work_date="2026-11-08",
            clock_in="2026-11-08T08:00:00",
            clock_out="2026-11-08T18:00:00",
            idempotency_key="attendance-invalid",
        )
    with pytest.raises(ValidationError):
        AttendanceIn(
            employee_id=1, work_date="2026-11-08",
            clock_in="2026-11-08T18:00:00+03:00",
            clock_out="2026-11-08T08:00:00+03:00",
            idempotency_key="attendance-invalid2",
        )


def test_payroll_applies_approved_overtime_and_unpaid_leave_adjustments():
    employee = HREmployee(
        id=9, organization_id=1, employee_number="EMP-009",
        first_name="Grace", last_name="Worker",
        hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        base_salary=Decimal("20000.00"),
        recurring_allowances={"transport": "1000.00"},
        recurring_benefits={"housing": "500.00"},
        pension_contribution=Decimal("1000.00"),
        scheduled_workdays_per_month=Decimal("26.00"),
    )
    employee.overtime_multiplier = Decimal("1.50")
    employee.scheduled_minutes_per_day = 480
    rules = {
        "paye_bands": [{"lower_bound": "0", "upper_bound": None, "rate": "0.1"}],
        "personal_relief": "1000",
        "pension_tax_deductible_limit": "3000",
        "nssf_tiers": [{"lower_bound": "0", "upper_bound": "100000", "employee_rate": "0.06", "employer_rate": "0.06"}],
        "shif_rate": "0.0275",
        "housing_levy_employee_rate": "0.015",
        "housing_levy_employer_rate": "0.015",
    }
    result = _calculate(employee, rules, date(2026, 1, 1), date(2026, 1, 31),
                        overtime_minutes=60, unpaid_leave_days=Decimal("2"))
    assert result["overtime_minutes"] == 60
    assert result["overtime_earnings"] == "144.23"
    assert result["unpaid_leave_days"] == "2"
    assert result["unpaid_leave_deduction"] == "1290.32"
    assert result["gross_pay"] == "20353.91"
    assert result["housing_levy_base"] == "19709.68"
    assert result["housing_levy_employee"] == "295.65"


def test_overtime_requires_explicit_employee_policy():
    employee = HREmployee(
        id=10, organization_id=1, employee_number="EMP-010",
        first_name="Sam", last_name="Worker",
        hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        base_salary=Decimal("20000.00"),
    )
    employee.overtime_multiplier = None
    employee.scheduled_minutes_per_day = 480
    rules = {
        "paye_bands": [{"lower_bound": "0", "upper_bound": None, "rate": "0.1"}],
        "personal_relief": "0", "pension_tax_deductible_limit": "0",
        "nssf_tiers": [{"lower_bound": "0", "upper_bound": "100000", "employee_rate": "0", "employer_rate": "0"}],
        "shif_rate": "0", "housing_levy_employee_rate": "0", "housing_levy_employer_rate": "0",
    }
    with pytest.raises(HTTPException) as error:
        _calculate(employee, rules, date(2026, 1, 1), date(2026, 1, 31), overtime_minutes=30)
    assert error.value.status_code == 409



def test_payroll_payment_batch_and_statement_models_are_tenant_scoped():
    assert PayrollPaymentBatch.__tablename__ == "payroll_payment_batches"
    assert PayrollPaymentBatchItem.__tablename__ == "payroll_payment_batch_items"
    assert PayrollBankStatementLine.__tablename__ == "payroll_bank_statement_lines"
    assert "uq_payroll_payment_batch_org_idempotency" in {
        x.name for x in PayrollPaymentBatch.__table__.indexes
    }
    assert "uq_payroll_batch_item_org_reference" in {
        x.name for x in PayrollPaymentBatchItem.__table__.indexes
    }
    assert "uq_payroll_batch_item_active_run" in {
        x.name for x in PayrollPaymentBatchItem.__table__.indexes
    }
    assert "uq_payroll_bank_statement_fingerprint" in {
        x.name for x in PayrollBankStatementLine.__table__.indexes
    }


def test_payroll_payment_batch_routes_are_registered():
    paths = app.openapi()["paths"]
    expected = {
        "/api/v1/payroll/payment-batches",
        "/api/v1/payroll/payment-batches/{batch_id}/submit",
        "/api/v1/payroll/payment-batches/{batch_id}/cancel",
        "/api/v1/payroll/payment-batches/{batch_id}/approve",
        "/api/v1/payroll/payment-batches/{batch_id}/settlements",
        "/api/v1/payroll/bank-statements/import",
        "/api/v1/payroll/bank-statements",
        "/api/v1/payroll/bank-statements/{line_id}/resolve",
    }
    assert expected.issubset(paths)


def test_payment_batch_payloads_reject_duplicates_and_invalid_amounts():
    payload = PayrollPaymentBatchIn(
        payroll_run_ids=[11, 12], idempotency_key="batch-november-2026"
    )
    assert payload.payroll_run_ids == [11, 12]
    with pytest.raises(ValidationError):
        PayrollPaymentBatchIn(
            payroll_run_ids=[11, 11], idempotency_key="batch-november-2026"
        )
    with pytest.raises(ValidationError):
        PayrollBatchSettlementIn(items=[
            {"payroll_run_id": 11, "payment_reference": "BANK-001"},
            {"payroll_run_id": 11, "payment_reference": "BANK-002"},
        ])
    with pytest.raises(ValidationError):
        PayrollStatementImportIn(lines=[
            {"transaction_date": "2026-11-08", "reference": "BANK-001", "amount": "-1"}
        ])



def test_kenya_2026_statutory_configuration_matches_official_rate_publications():
    # Reference values are test inputs only; production payroll still requires an
    # independently reviewed, effective-dated RuleSetIn record.
    employee = HREmployee(
        id=2601, organization_id=26, employee_number="KE-2026-001",
        first_name="Kenya", last_name="Payroll",
        hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        base_salary=Decimal("150000.00"), pension_contribution=Decimal("0.00"),
    )
    rules = {
        "paye_bands": [
            {"lower_bound":"0","upper_bound":"24000","rate":"0.10"},
            {"lower_bound":"24000","upper_bound":"32333","rate":"0.25"},
            {"lower_bound":"32333","upper_bound":"500000","rate":"0.30"},
            {"lower_bound":"500000","upper_bound":"800000","rate":"0.325"},
            {"lower_bound":"800000","upper_bound":None,"rate":"0.35"},
        ],
        "personal_relief":"2400.00",
        "pension_tax_deductible_limit":"30000.00",
        "nssf_tiers":[
            {"lower_bound":"0","upper_bound":"9000","employee_rate":"0.06","employer_rate":"0.06"},
            {"lower_bound":"9000","upper_bound":"108000","employee_rate":"0.06","employer_rate":"0.06"},
        ],
        "shif_rate":"0.0275",
        "shif_minimum":"300.00",
        "housing_levy_employee_rate":"0.015",
        "housing_levy_employer_rate":"0.015",
    }
    result = _calculate(employee,rules,date(2026,11,1),date(2026,11,30))
    assert result["gross_pay"] == "150000.00"
    assert result["nssf_employee"] == "6480.00"
    assert result["nssf_employer"] == "6480.00"
    assert result["shif_employee"] == "4125.00"
    assert result["housing_levy_employee"] == "2250.00"
    assert result["housing_levy_employer"] == "2250.00"
    assert result["taxable_pay"] == "137145.00"
    assert result["paye"] == "33526.85"
    assert result["net_pay"] == "103618.15"


def test_kenya_2026_nssf_tier_cap_and_shif_minimum_boundaries():
    rules = {
        "paye_bands":[{"lower_bound":"0","upper_bound":None,"rate":"0"}],
        "personal_relief":"0","pension_tax_deductible_limit":"0",
        "nssf_tiers":[
            {"lower_bound":"0","upper_bound":"9000","employee_rate":"0.06","employer_rate":"0.06"},
            {"lower_bound":"9000","upper_bound":"108000","employee_rate":"0.06","employer_rate":"0.06"},
        ],
        "shif_rate":"0.0275","shif_minimum":"300.00",
        "housing_levy_employee_rate":"0.015","housing_levy_employer_rate":"0.015",
    }
    employee = HREmployee(id=2602,organization_id=26,employee_number="KE-2026-002",
        first_name="Low",last_name="Wage",hire_date=datetime(2026,1,1,tzinfo=timezone.utc),
        base_salary=Decimal("5000.00"))
    low = _calculate(employee,rules,date(2026,11,1),date(2026,11,30))
    assert low["nssf_employee"] == "300.00"
    assert low["shif_employee"] == "300.00"
    employee.base_salary=Decimal("200000.00")
    high = _calculate(employee,rules,date(2026,11,1),date(2026,11,30))
    assert high["nssf_employee"] == "6480.00"
    assert high["nssf_employer"] == "6480.00"


def test_payroll_bank_settlement_requires_posted_accrual_journal():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    engine=create_engine("sqlite://")
    from app.core.database import Base
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org=Organization(name="Payroll Gate",slug="payroll-gate",currency="KES")
            actor=User(email="payroll-gate@example.test",password_hash="unused")
            db.add_all([org,actor]);db.flush()
            journal=AccountingJournal(organization_id=org.id,journal_number="PAYROLL-PENDING",
                status="pending_approval",entry_date=datetime(2026,11,30,tzinfo=timezone.utc),
                created_by=actor.id)
            db.add(journal);db.flush()
            link=SimpleNamespace(journal_id=journal.id)
            with pytest.raises(HTTPException) as pending:
                _require_posted_payroll_accrual(db,org.id,link)
            assert pending.value.status_code==409
            journal.status="posted";db.flush()
            assert _require_posted_payroll_accrual(db,org.id,link).id==journal.id
    finally:
        engine.dispose()

def test_employee_lifecycle_statuses_require_final_dates_and_enforce_terminal_transitions():
    assert EmploymentChangeIn(status="on_probation", reason="Probation started").status == "on_probation"
    assert EmploymentChangeIn(status="on_leave", reason="Approved leave").status == "on_leave"
    assert EmploymentChangeIn(status="suspended", reason="Investigation pending").status == "suspended"
    for status in ("resigned", "terminated", "retired"):
        with pytest.raises(ValidationError):
            EmploymentChangeIn(status=status, reason="Employment ended")
        with pytest.raises(ValidationError):
            EmploymentChangeIn(status=status, termination_date="2026-11-19", reason="Employment ended")
    with pytest.raises(ValidationError):
        EmploymentChangeIn(status="active", termination_date="2026-11-19", reason="Invalid date")
    assert EMPLOYMENT_TRANSITIONS["active"] == {"on_probation", "on_leave", "suspended"}
    assert EMPLOYMENT_TRANSITIONS["terminated"] == {"archived"}
    assert EMPLOYMENT_TRANSITIONS["archived"] == set()

def test_employee_tax_profile_requires_evidence_for_statutory_claims():
    with pytest.raises(ValidationError):
        EmployeeTaxProfileIn(monthly_insurance_premiums="1000.00")
    with pytest.raises(ValidationError):
        EmployeeTaxProfileIn(monthly_mortgage_interest="10000.00")
    with pytest.raises(ValidationError):
        EmployeeTaxProfileIn(monthly_post_retirement_medical_fund="5000.00")
    profile = EmployeeTaxProfileIn(
        tax_residency="resident",
        monthly_insurance_premiums="2000.00",
        monthly_mortgage_interest="20000.00",
        monthly_post_retirement_medical_fund="10000.00",
        insurance_evidence_reference="private-file:insurance-proof-1",
        mortgage_evidence_reference="private-file:mortgage-proof-1",
        post_retirement_medical_evidence_reference="private-file:medical-proof-1",
    )
    assert profile.monthly_insurance_premiums == Decimal("2000.00")
    assert profile.tax_residency == "resident"


def test_payroll_applies_configured_kra_reliefs_and_nonresident_rules():
    employee = HREmployee(
        id=701, organization_id=1, employee_number="KE-TAX-701",
        first_name="Tax", last_name="Profile",
        hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        base_salary=Decimal("100000.00"),
        tax_profile={
            "tax_residency": "resident",
            "monthly_insurance_premiums": "2000.00",
            "monthly_mortgage_interest": "20000.00",
            "monthly_post_retirement_medical_fund": "10000.00",
        },
    )
    rules = {
        "paye_bands": [
            {"lower_bound": "0", "upper_bound": "24000", "rate": "0.10"},
            {"lower_bound": "24000", "upper_bound": "32333", "rate": "0.25"},
            {"lower_bound": "32333", "upper_bound": "500000", "rate": "0.30"},
            {"lower_bound": "500000", "upper_bound": "800000", "rate": "0.325"},
            {"lower_bound": "800000", "upper_bound": None, "rate": "0.35"},
        ],
        "personal_relief": "2400",
        "pension_tax_deductible_limit": "30000",
        "nssf_tiers": [
            {"lower_bound": "0", "upper_bound": "9000", "employee_rate": "0.06", "employer_rate": "0.06"},
            {"lower_bound": "9000", "upper_bound": "108000", "employee_rate": "0.06", "employer_rate": "0.06"},
        ],
        "shif_rate": "0.0275",
        "shif_minimum": "300",
        "housing_levy_employee_rate": "0.015",
        "housing_levy_employer_rate": "0.015",
        "insurance_relief_rate": "0.15",
        "insurance_relief_monthly_limit": "5000",
        "mortgage_interest_monthly_limit": "30000",
        "post_retirement_medical_monthly_limit": "15000",
    }
    resident = _calculate(employee, rules, date(2026, 11, 1), date(2026, 11, 30))
    assert resident["taxable_pay"] == "59750.00"
    assert resident["mortgage_interest_deduction"] == "20000.00"
    assert resident["post_retirement_medical_deduction"] == "10000.00"
    assert resident["personal_relief"] == "2400"
    assert resident["insurance_relief"] == "300.00"
    assert resident["paye"] == "10008.35"

    employee.tax_profile = {**employee.tax_profile, "tax_residency": "non_resident"}
    nonresident = _calculate(employee, rules, date(2026, 11, 1), date(2026, 11, 30))
    assert nonresident["personal_relief"] == "0.00"
    assert nonresident["insurance_relief"] == "0.00"
    assert nonresident["paye"] == "12708.35"

def test_statutory_rule_evidence_accepts_official_kenya_law_sha_regulation():
    evidence_items = [
        evidence("KRA", "https://www.kra.go.ke/news-center/public-notices/2307-guidance-on-employer-obligations-in-applying-tax-deductions-reliefs-and-exemptions"),
        evidence("NSSF", "https://www.nssf.or.ke/notice-to-employers-year-4-2026-nssf-contribution-rates"),
        evidence("SHA", "https://new.kenyalaw.org/akn/ke/act/ln/2024/49/eng%402024-09-20/source"),
    ]
    payload = RuleSetIn(**valid_rules(source_evidence=evidence_items))
    assert {item["authority"] for item in payload.source_evidence} == {"KRA", "NSSF", "SHA"}

def test_employee_creation_supports_draft_and_pending_approval_states():
    base = {
        "employee_number": "EMP-DRAFT-01", "first_name": "Draft", "last_name": "Employee",
        "hire_date": "2026-11-01", "base_salary": "50000.00",
    }
    draft = EmployeeIn(**base, employment_status="draft")
    pending = EmployeeIn(**{**base, "employee_number": "EMP-PENDING-01"}, employment_status="pending_approval")
    default_employee = EmployeeIn(**{**base, "employee_number": "EMP-DEFAULT-01"})
    assert draft.employment_status == "draft"
    assert pending.employment_status == "pending_approval"
    assert default_employee.employment_status == "draft"
    assigned_manager = EmployeeIn(**{**base, "employee_number": "EMP-MANAGED-01"}, manager_employee_id=22)
    assert assigned_manager.manager_employee_id == 22
    with pytest.raises(ValidationError):
        EmployeeIn(**{**base, "employee_number": "EMP-ACTIVE-01"}, employment_status="active")
    assert EMPLOYMENT_TRANSITIONS["draft"] == {"pending_approval"}
    assert EMPLOYMENT_TRANSITIONS["pending_approval"] == {"draft", "active"}

def test_overtime_uses_employee_contractual_workdays_not_a_hardcoded_26_day_month():
    employee = HREmployee(
        id=702, organization_id=1, employee_number="EMP-OT-702",
        first_name="Overtime", last_name="Employee",
        hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        base_salary=Decimal("20000.00"),
        scheduled_minutes_per_day=480,
        scheduled_workdays_per_month=Decimal("20.00"),
        overtime_multiplier=Decimal("1.50"),
    )
    result = _calculate(employee, valid_rules(), date(2026, 11, 1), date(2026, 11, 30), overtime_minutes=60)
    assert result["overtime_earnings"] == "187.50"
    employee.scheduled_workdays_per_month = None
    with pytest.raises(HTTPException) as error:
        _calculate(employee, valid_rules(), date(2026, 11, 1), date(2026, 11, 30), overtime_minutes=60)
    assert error.value.status_code == 409


def test_payroll_paye_exempt_components_require_evidence_and_reduce_only_paye_taxable_earnings():
    with pytest.raises(ValidationError):
        EmployeeTaxProfileIn(non_taxable_for_paye_components=["meal"])
    profile = EmployeeTaxProfileIn(
        non_taxable_for_paye_components=["meal"],
        paye_exemption_evidence_reference="private-file:approved-exemption-1",
    )
    assert profile.non_taxable_for_paye_components == ["meal"]
    employee = HREmployee(
        id=703, organization_id=1, employee_number="EMP-EXEMPT-703",
        first_name="Exempt", last_name="Component",
        hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        base_salary=Decimal("20000.00"),
        recurring_allowances={"transport": "1000.00", "meal": "500.00"},
        recurring_benefits={"housing": "500.00"},
        pension_contribution=Decimal("1000.00"),
        tax_profile={
            "tax_residency": "resident",
            "non_taxable_for_paye_components": ["meal"],
            "paye_exemption_evidence_reference": "private-file:approved-exemption-1",
        },
    )
    result = _calculate(employee, valid_rules(), date(2026, 1, 1), date(2026, 1, 31))
    assert result["gross_pay"] == "22000.00"
    assert result["non_taxable_earnings"] == "500.00"
    assert result["taxable_earnings"] == "21500.00"

def test_approved_planned_offboarding_date_prorates_final_pay_before_account_deactivation():
    employee = HREmployee(
        id=704, organization_id=1, employee_number="EMP-FINAL-704",
        first_name="Final", last_name="Pay",
        hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        base_salary=Decimal("30000.00"),
        employment_status="active",
        planned_termination_date=datetime(2026, 11, 15, 23, 59, tzinfo=timezone.utc),
        planned_termination_status="resigned",
    )
    result = _calculate(employee, valid_rules(), date(2026, 11, 1), date(2026, 11, 30))
    assert result["gross_pay"] == "15000.00"

def test_payroll_run_rejects_legacy_rule_sets_missing_current_statutory_relief_configuration():
    rules = valid_rules()
    evidence_items = rules.pop("source_evidence")
    _assert_complete_statutory_rules(rules, evidence_items)
    legacy = dict(rules)
    legacy.pop("insurance_relief_rate")
    with pytest.raises(HTTPException) as error:
        _assert_complete_statutory_rules(legacy, evidence_items)
    assert error.value.status_code == 409
    incomplete_evidence = [item for item in evidence_items if item["authority"] != "SHA"]
    with pytest.raises(HTTPException) as error:
        _assert_complete_statutory_rules(rules, incomplete_evidence)
    assert error.value.status_code == 409

def test_employee_reporting_manager_validation_enforces_tenant_branch_and_cycle_rules():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.hr_payroll import _validate_employee_manager

    engine = create_engine("sqlite://")
    HREmployee.__table__.create(engine)
    try:
        with Session(engine) as db:
            manager = HREmployee(
                id=1, organization_id=1, branch_id="branch-a",
                employee_number="MGR-001", first_name="Branch", last_name="Manager",
                employment_status="active",
                hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
                base_salary=Decimal("80000.00"), created_by=1,
            )
            employee = HREmployee(
                id=2, organization_id=1, branch_id="branch-a",
                employee_number="EMP-002", first_name="Branch", last_name="Employee",
                employment_status="active",
                hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
                base_salary=Decimal("50000.00"), created_by=1,
            )
            other_branch = HREmployee(
                id=3, organization_id=1, branch_id="branch-b",
                employee_number="MGR-003", first_name="Other", last_name="Branch",
                employment_status="active",
                hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
                base_salary=Decimal("80000.00"), created_by=1,
            )
            other_tenant = HREmployee(
                id=4, organization_id=2, branch_id="branch-a",
                employee_number="MGR-004", first_name="Other", last_name="Tenant",
                employment_status="active",
                hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
                base_salary=Decimal("80000.00"), created_by=1,
            )
            db.add_all([manager, employee, other_branch, other_tenant])
            db.commit()

            _validate_employee_manager(db, 1, "branch-a", manager.id, employee.id)
            with pytest.raises(HTTPException) as self_reference:
                _validate_employee_manager(db, 1, "branch-a", employee.id, employee.id)
            assert self_reference.value.status_code == 422

            with pytest.raises(HTTPException) as branch_mismatch:
                _validate_employee_manager(db, 1, "branch-a", other_branch.id, employee.id)
            assert branch_mismatch.value.status_code == 422

            with pytest.raises(HTTPException) as tenant_mismatch:
                _validate_employee_manager(db, 1, "branch-a", other_tenant.id, employee.id)
            assert tenant_mismatch.value.status_code == 422

            manager.manager_employee_id = employee.id
            db.commit()
            with pytest.raises(HTTPException) as cycle:
                _validate_employee_manager(db, 1, "branch-a", manager.id, employee.id)
            assert cycle.value.status_code == 409

            manager.manager_employee_id = None
            manager.employment_status = "terminated"
            db.commit()
            with pytest.raises(HTTPException) as inactive:
                _validate_employee_manager(db, 1, "branch-a", manager.id, employee.id)
            assert inactive.value.status_code == 422
    finally:
        engine.dispose()

def test_employee_directory_masks_salary_and_pension_fields_from_general_read_roles():
    from types import SimpleNamespace
    from app.api.hr_payroll import can_view_employee_compensation, employee_out

    employee = SimpleNamespace(
        id=12, termination_date=None, planned_termination_date=None,
        planned_termination_status=None, branch_id="branch-a", employee_number="EMP-012",
        first_name="Private", last_name="Employee", email="private@example.test",
        phone="+254700000000", department="Finance", job_title="Officer",
        department_record_id=None,
        manager_employee_id=3, employment_type="permanent", employment_status="active",
        hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc), base_salary=Decimal("125000.00"),
        currency="KES", recurring_allowances={"housing": "10000.00"},
        recurring_benefits={"medical": "5000.00"}, pension_contribution=Decimal("5000.00"),
        scheduled_minutes_per_day=480, scheduled_workdays_per_month=Decimal("26.00"),
        overtime_multiplier=Decimal("1.50"),
    )

    masked = employee_out(employee, include_compensation=can_view_employee_compensation(
        SimpleNamespace(role="manager")
    ))
    assert masked["employee_number"] == "EMP-012"
    assert "base_salary" not in masked
    assert "recurring_allowances" not in masked
    assert "recurring_benefits" not in masked
    assert "pension_contribution" not in masked
    assert "overtime_multiplier" not in masked

    assert can_view_employee_compensation(SimpleNamespace(role="hr_manager")) is True
    assert can_view_employee_compensation(SimpleNamespace(role="payroll_accounting")) is True
    assert can_view_employee_compensation(SimpleNamespace(role="org_admin")) is True
    assert can_view_employee_compensation(SimpleNamespace(role="accountant")) is False
    assert can_view_employee_compensation(SimpleNamespace(role="branch_admin")) is False

def test_employee_manager_selector_returns_only_active_employees_and_masks_salary(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    import app.api.hr_payroll as payroll

    engine = create_engine("sqlite://")
    HREmployee.__table__.create(engine)
    monkeypatch.setattr(payroll, "require_permission", lambda *args, **kwargs: None)
    monkeypatch.setattr(payroll, "require_hr_read", lambda *args, **kwargs: None)
    monkeypatch.setattr(payroll, "scoped", lambda query, *args, **kwargs: query)
    try:
        with Session(engine) as db:
            for index, status in enumerate(("active", "on_probation", "on_leave", "terminated"), start=1):
                db.add(HREmployee(
                    id=index, organization_id=1, branch_id="branch-a",
                    employee_number=f"EMP-{index:03d}", first_name="Employee",
                    last_name=str(index), employment_status=status,
                    hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
                    base_salary=Decimal("100000.00"), created_by=1,
                ))
            db.commit()
            membership = SimpleNamespace(organization_id=1, role="manager")
            rows = payroll.list_employees(membership, db, 100, True)
            assert [row["employment_status"] for row in rows] == ["active", "on_probation"]
            assert all("base_salary" not in row for row in rows)
            assert all("recurring_allowances" not in row for row in rows)
    finally:
        engine.dispose()

def test_branch_admin_cannot_create_employee_compensation_record(monkeypatch):
    from types import SimpleNamespace
    import app.api.hr_payroll as payroll

    monkeypatch.setattr(payroll, "require_hr_write", lambda *args, **kwargs: None)
    payload = payroll.EmployeeIn(
        employee_number="BRANCH-EMP-001", first_name="Branch", last_name="Admin",
        hire_date="2026-11-01", base_salary="50000.00", currency="KES",
    )
    membership = SimpleNamespace(role="branch_admin", organization_id=1)
    user = SimpleNamespace(id=1)
    with pytest.raises(HTTPException) as error:
        payroll.create_employee(payload, membership, user, object())
    assert error.value.status_code == 403

def test_employee_department_record_validation_enforces_tenant_branch_and_active_status():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.models import Record
    from app.api.hr_payroll import _validate_employee_department

    engine = create_engine("sqlite://")
    Record.__table__.create(engine)
    try:
        with Session(engine) as db:
            finance = Record(
                id=1, organization_id=1, module_key="hr", record_type="department",
                data={"name": "Finance", "is_active": True}, branch_id="branch-a", created_by=1,
            )
            inactive = Record(
                id=2, organization_id=1, module_key="hr", record_type="department",
                data={"name": "Closed", "is_active": False}, branch_id="branch-a", created_by=1,
            )
            other_branch = Record(
                id=3, organization_id=1, module_key="hr", record_type="department",
                data={"name": "Operations", "is_active": True}, branch_id="branch-b", created_by=1,
            )
            other_tenant = Record(
                id=4, organization_id=2, module_key="hr", record_type="department",
                data={"name": "Other tenant", "is_active": True}, branch_id="branch-a", created_by=1,
            )
            db.add_all([finance, inactive, other_branch, other_tenant])
            db.commit()

            assert _validate_employee_department(db, 1, "branch-a", 1).data["name"] == "Finance"
            with pytest.raises(HTTPException) as inactive_error:
                _validate_employee_department(db, 1, "branch-a", 2)
            assert inactive_error.value.status_code == 422
            with pytest.raises(HTTPException) as branch_error:
                _validate_employee_department(db, 1, "branch-a", 3)
            assert branch_error.value.status_code == 422
            with pytest.raises(HTTPException) as tenant_error:
                _validate_employee_department(db, 1, "branch-a", 4)
            assert tenant_error.value.status_code == 422
    finally:
        engine.dispose()



def test_hr_employee_leave_attendance_approval_and_payroll_routes_are_registered():
    paths = set(app.openapi()["paths"])
    expected = {
        "/api/v1/hr/employees",
        "/api/v1/hr/employees/{employee_id}",
        "/api/v1/hr/employees/{employee_id}/employment-status",
        "/api/v1/hr/employees/{employee_id}/leave",
        "/api/v1/hr/leave-requests",
        "/api/v1/hr/leave-requests/{request_id}/decision",
        "/api/v1/hr/attendance",
        "/api/v1/hr/attendance/{attendance_id}/decision",
        "/api/v1/payroll/runs",
        "/api/v1/payroll/runs/{run_id}/submit",
        "/api/v1/payroll/runs/{run_id}/approve",
        "/api/v1/payroll/runs/{run_id}/post-to-accounting",
    }
    assert expected <= paths


def test_hr_leave_and_attendance_decisions_enforce_independent_approvers_and_payroll_uses_approved_records():
    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / "app" / "api" / "hr_payroll.py"
    code = source.read_text(encoding="utf-8")
    leave = code.split('def decide_leave(', 1)[1].split('@router.get("/payroll/rule-sets")', 1)[0]
    attendance = code.split('def decide_attendance(', 1)[1].split('@router.get("/hr/payroll-adjustments")', 1)[0]
    assert "row.requested_by == user.id" in leave
    assert "row.submitted_by == user.id" in attendance
    assert 'status="approved"' in code
    assert "attendance_rows" in code
    assert "approved" in code


def test_payroll_run_supports_all_eligible_without_explicit_employee_ids():
    payload = PayrollRunIn(
        period_start="2026-02-01", period_end="2026-02-28",
        all_eligible=True, employee_ids=[], idempotency_key="payroll-feb-all",
    )
    assert payload.all_eligible is True
    with pytest.raises(ValidationError):
        PayrollRunIn(
            period_start="2026-02-01", period_end="2026-02-28",
            all_eligible=False, employee_ids=[], idempotency_key="payroll-feb-empty",
        )
    with pytest.raises(ValidationError):
        PayrollRunIn(
            period_start="2026-02-01", period_end="2026-02-28",
            all_eligible=True, employee_ids=[1], idempotency_key="payroll-feb-mixed",
        )


def test_payslip_email_send_and_retry_require_bank_confirmation_and_employee_opt_in():
    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / "app" / "api" / "hr_payroll.py"
    code = source.read_text(encoding="utf-8")
    send = code.split("def send_payroll_payslips(", 1)[1].split("@router.get(\"/payroll/runs/{run_id}/payslips/email-status\")", 1)[0]
    retry = code.split("def retry_payroll_payslip_email(", 1)[1].split("class PayrollAccountingMappingIn", 1)[0]
    confirmation = code.split("def _confirm_payroll_batch_item_from_statement(", 1)[1].split("@router.post(\"/payroll/payment-batches/{batch_id}/settlements\")", 1)[0]
    assert "_require_bank_confirmed_payroll_run(db, membership.organization_id, run)" in send
    assert "_employee_payslip_email_preference" in send
    assert "_require_bank_confirmed_payroll_run(db, membership.organization_id, run)" in retry
    assert "_employee_payslip_email_preference" in retry
    assert "queue_payroll_payslip_email(" in confirmation
    assert "payslip_email_enabled" in confirmation
    assert "statement.reference == item.payment_reference" in code
    assert "journal.status == \"posted\"" in code


def test_payroll_run_preparation_enforces_onboarding_readiness_when_workflow_exists():
    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / "app" / "api" / "hr_payroll.py"
    code = source.read_text(encoding="utf-8")
    helper = code.split("def _assert_employee_payroll_readiness(", 1)[1].split("def create_payroll_run(", 1)[0]
    create = code.split("def create_payroll_run(", 1)[1].split("@router.post(\"/payroll/runs/{run_id}/submit\")", 1)[0]
    assert "employee_profile_encrypted" in helper
    assert "bank_verification_status" in helper
    assert "HREmployeeOnboardingDocument" in helper
    assert "HROnboardingTask" in helper
    assert "_assert_employee_payroll_readiness(db, membership.organization_id, employee)" in create


def test_payroll_readiness_blocks_pending_bank_and_unapproved_documents():
    from datetime import datetime, timezone
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.hr_payroll import _assert_employee_payroll_readiness
    from app.core.database import Base
    from app.core.hr_workforce_models import HRWorkforceRecord, HROnboardingTask, HREmployeeOnboardingDocument
    from app.core.platform_commerce_models import ManagedFile

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            org = Organization(name="Readiness Tenant", slug="readiness-tenant")
            actor = User(email="readiness@example.test", password_hash="unused")
            db.add_all([org, actor])
            db.flush()
            employee = HREmployee(
                organization_id=org.id, branch_id="branch-readiness", employee_number="READY-001",
                first_name="Ready", last_name="Employee", email=actor.email,
                employment_status="active", hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
                base_salary=Decimal("50000.00"), created_by=actor.id,
            )
            db.add(employee)
            db.flush()
            onboarding = HRWorkforceRecord(
                organization_id=org.id, branch_id=employee.branch_id, employee_id=employee.id,
                record_type="onboarding", title="Employee onboarding", status="in_progress",
                payload={"employee_profile_encrypted": "encrypted-profile",
                         "bank_details_encrypted": "encrypted-bank",
                         "bank_verification_status": "pending_review"},
                created_by=actor.id, updated_by=actor.id,
            )
            db.add(onboarding)
            task = HROnboardingTask(
                organization_id=org.id, branch_id=employee.branch_id, employee_id=employee.id,
                task_code="identity_review", title="Identity review", required=True,
                status="completed", completed_by=actor.id, completed_at=datetime.now(timezone.utc),
                completion_note="Reviewed", created_by=actor.id,
            )
            db.add(task)
            for index, document_type in enumerate(("national_id", "kra_pin_certificate", "sha_certificate", "nssf_certificate")):
                managed = ManagedFile(
                    organization_id=org.id, parent_id=None, uploaded_by=actor.id,
                    name=document_type + ".pdf", object_key="readiness/" + document_type + ".pdf",
                    content_type="application/pdf", size_bytes=100, sha256=str(index) * 64,
                    classification="restricted", scan_status="clean", is_folder=False,
                )
                db.add(managed)
                db.flush()
                db.add(HREmployeeOnboardingDocument(
                    organization_id=org.id, branch_id=employee.branch_id, employee_id=employee.id,
                    file_id=managed.id, document_type=document_type, status="approved",
                    uploaded_by=actor.id, reviewed_by=actor.id,
                    reviewed_at=datetime.now(timezone.utc), review_note="Approved",
                ))
            db.commit()
            with pytest.raises(HTTPException) as pending_bank:
                _assert_employee_payroll_readiness(db, org.id, employee)
            assert pending_bank.value.status_code == 409
            onboarding.payload = {**onboarding.payload, "bank_verification_status": "verified"}
            db.flush()
            _assert_employee_payroll_readiness(db, org.id, employee)
            doc = db.query(HREmployeeOnboardingDocument).filter_by(
                organization_id=org.id, employee_id=employee.id, document_type="sha_certificate"
            ).first()
            doc.status = "rejected"
            db.flush()
            with pytest.raises(HTTPException) as rejected_doc:
                _assert_employee_payroll_readiness(db, org.id, employee)
            assert rejected_doc.value.status_code == 409
    finally:
        engine.dispose()


def test_post_payroll_runs_route_binds_authenticated_create_payroll_run():
    from fastapi.routing import APIRoute
    from fastapi.testclient import TestClient
    from app.api.hr_payroll import create_payroll_run
    from app.core.security import current_user
    from app.core.tenancy import active_membership

    def _iter_api_routes(routes):
        for item in routes:
            if isinstance(item, APIRoute):
                yield item
            elif hasattr(item, "routes"):
                yield from _iter_api_routes(item.routes)
            elif hasattr(item, "original_router") and hasattr(item.original_router, "routes"):
                yield from _iter_api_routes(item.original_router.routes)

    matching = [
        route for route in _iter_api_routes(app.routes)
        if route.path == "/api/v1/payroll/runs"
        and "POST" in route.methods
    ]
    assert len(matching) == 1
    route = matching[0]
    assert route.endpoint is create_payroll_run
    dep_calls = {dep.call for dep in route.dependant.dependencies}
    assert active_membership in dep_calls
    assert current_user in dep_calls

    client = TestClient(app)
    response = client.post(
        "/api/v1/payroll/runs",
        json={
            "period_start": "2026-02-01",
            "period_end": "2026-02-28",
            "all_eligible": True,
            "idempotency_key": "unauthenticated-payroll-run-check",
        },
    )
    assert response.status_code == 401

