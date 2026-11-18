from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.hr_payroll import _payslips_for_authorized_branch_scope
from app.core.hr_payroll_models import HREmployee, PayrollPayslip


def _employee(db, number, branch_id):
    row = HREmployee(
        organization_id=1, branch_id=branch_id, employee_number=number,
        first_name="Test", last_name=number, hire_date=datetime.now(timezone.utc),
        base_salary=Decimal("1000.00"), created_by=1,
    )
    db.add(row)
    db.flush()
    return row


def _payslip(db, employee):
    zero = Decimal("0.00")
    db.add(PayrollPayslip(
        organization_id=1, payroll_run_id=7, employee_id=employee.id,
        employee_number=employee.employee_number, employee_name=employee.first_name + " " + employee.last_name,
        currency="KES", gross_pay=Decimal("1000.00"), taxable_pay=Decimal("1000.00"),
        paye=zero, nssf_employee=zero, shif_employee=zero, housing_levy_employee=zero,
        pension_employee=zero, total_deductions=zero, net_pay=Decimal("1000.00"),
        nssf_employer=zero, housing_levy_employer=zero, snapshot={},
    ))


def test_organization_wide_payslip_pdf_is_filtered_to_selected_branch():
    engine = create_engine("sqlite:///:memory:")
    HREmployee.__table__.create(engine)
    PayrollPayslip.__table__.create(engine)
    with Session(engine) as db:
        branch_a = _employee(db, "A-001", "branch-a")
        branch_b = _employee(db, "B-001", "branch-b")
        unassigned = _employee(db, "ORG-001", None)
        for employee in (branch_a, branch_b, unassigned):
            _payslip(db, employee)
        db.commit()

        membership = SimpleNamespace(
            organization_id=1, branch_scope="*", _active_branch_id="branch-a",
        )
        run = SimpleNamespace(id=7, branch_id=None)
        visible = _payslips_for_authorized_branch_scope(db, membership, run).all()
        assert {slip.employee_number for slip in visible} == {"A-001", "ORG-001"}
    engine.dispose()


def test_branch_payroll_run_never_includes_another_branch_employee_payslip():
    engine = create_engine("sqlite:///:memory:")
    HREmployee.__table__.create(engine)
    PayrollPayslip.__table__.create(engine)
    with Session(engine) as db:
        branch_a = _employee(db, "A-001", "branch-a")
        branch_b = _employee(db, "B-001", "branch-b")
        unassigned = _employee(db, "ORG-001", None)
        for employee in (branch_a, branch_b, unassigned):
            _payslip(db, employee)
        db.commit()

        membership = SimpleNamespace(
            organization_id=1, branch_scope="*", _active_branch_id=None,
        )
        run = SimpleNamespace(id=7, branch_id="branch-a")
        visible = _payslips_for_authorized_branch_scope(db, membership, run).all()
        assert {slip.employee_number for slip in visible} == {"A-001", "ORG-001"}
    engine.dispose()


def test_branchless_payroll_bank_statements_require_organization_wide_scope():
    import pytest
    from fastapi import HTTPException
    from app.api.hr_payroll import require_payroll_reconciliation_branch_scope

    require_payroll_reconciliation_branch_scope(SimpleNamespace(
        branch_scope="*", _active_branch_id=None,
    ))
    for membership in (
        SimpleNamespace(branch_scope="branch-a", _active_branch_id=None),
        SimpleNamespace(branch_scope="*", _active_branch_id="branch-a"),
    ):
        with pytest.raises(HTTPException) as denied:
            require_payroll_reconciliation_branch_scope(membership)
        assert denied.value.status_code == 403
