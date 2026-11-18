from datetime import date
from decimal import Decimal
from types import SimpleNamespace
import asyncio

import pytest
from fastapi import HTTPException

from app.api import hr_workforce
from app.core.hr_payroll_models import PayrollPayslip, PayrollRun
from app.core.models import Organization


class _Query:
    def __init__(self, value):
        self.value = value
        self.filters = None

    def filter_by(self, **kwargs):
        self.filters = kwargs
        return self

    def first(self):
        if self.value is None:
            return None
        for key, expected in (self.filters or {}).items():
            if getattr(self.value, key, None) != expected:
                return None
        return self.value


class _DB:
    def __init__(self, slip, run, organization):
        self.values = {PayrollPayslip: slip, PayrollRun: run, Organization: organization}

    def query(self, model):
        return _Query(self.values[model])


def _fixture(status="approved"):
    employee = SimpleNamespace(id=11, branch_id="branch-a")
    slip = SimpleNamespace(
        id=71, organization_id=5, employee_id=11, payroll_run_id=19,
        employee_number="EMP-011", employee_name="Amina Employee", currency="KES",
        gross_pay=Decimal("100000.00"), taxable_pay=Decimal("95000.00"),
        paye=Decimal("15000.00"), nssf_employee=Decimal("6000.00"),
        shif_employee=Decimal("2750.00"), housing_levy_employee=Decimal("1500.00"),
        pension_employee=Decimal("0.00"), total_deductions=Decimal("25250.00"),
        net_pay=Decimal("74750.00"), nssf_employer=Decimal("6000.00"),
        housing_levy_employer=Decimal("1500.00"),
    )
    run = SimpleNamespace(
        id=19, organization_id=5, branch_id="branch-a", status=status,
        period_start=date(2026, 10, 1), period_end=date(2026, 10, 31),
    )
    organization = SimpleNamespace(id=5, name="Example Organisation")
    membership = SimpleNamespace(organization_id=5, _active_branch_id="branch-a")
    user = SimpleNamespace(id=22)
    return employee, slip, run, organization, membership, user


def test_employee_can_download_only_their_approved_payslip_pdf(monkeypatch):
    employee, slip, run, organization, membership, user = _fixture()
    db = _DB(slip, run, organization)
    monkeypatch.setattr(hr_workforce, "require_permission", lambda *_args: None)
    monkeypatch.setattr(hr_workforce, "_employee_for_user", lambda *_args: employee)
    monkeypatch.setattr(hr_workforce, "can_access_branch", lambda *_args: True)

    response = hr_workforce.download_self_service_payslip_pdf(71, membership, user, db)
    assert response.media_type == "application/pdf"
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "onecore-payslip-71.pdf" in response.headers["content-disposition"]

    async def read_body():
        return b"".join([chunk async for chunk in response.body_iterator])

    pdf = asyncio.run(read_body())
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1000


def test_employee_cannot_download_another_employees_payslip(monkeypatch):
    employee, slip, run, organization, membership, user = _fixture()
    slip.employee_id = 999
    db = _DB(slip, run, organization)
    monkeypatch.setattr(hr_workforce, "require_permission", lambda *_args: None)
    monkeypatch.setattr(hr_workforce, "_employee_for_user", lambda *_args: employee)
    with pytest.raises(HTTPException) as error:
        hr_workforce.download_self_service_payslip_pdf(71, membership, user, db)
    assert error.value.status_code == 404


def test_employee_cannot_download_unapproved_payslip(monkeypatch):
    employee, slip, run, organization, membership, user = _fixture(status="draft")
    db = _DB(slip, run, organization)
    monkeypatch.setattr(hr_workforce, "require_permission", lambda *_args: None)
    monkeypatch.setattr(hr_workforce, "_employee_for_user", lambda *_args: employee)
    monkeypatch.setattr(hr_workforce, "can_access_branch", lambda *_args: True)
    with pytest.raises(HTTPException) as error:
        hr_workforce.download_self_service_payslip_pdf(71, membership, user, db)
    assert error.value.status_code == 409


def test_employee_cannot_download_payslip_from_unassigned_historical_branch(monkeypatch):
    employee, slip, run, organization, membership, user = _fixture()
    db = _DB(slip, run, organization)
    monkeypatch.setattr(hr_workforce, "require_permission", lambda *_args: None)
    monkeypatch.setattr(hr_workforce, "_employee_for_user", lambda *_args: employee)
    monkeypatch.setattr(hr_workforce, "can_access_branch", lambda _membership, branch_id: branch_id == "branch-b")
    with pytest.raises(HTTPException) as error:
        hr_workforce.download_self_service_payslip_pdf(71, membership, user, db)
    assert error.value.status_code == 404


def test_employee_payslip_list_excludes_unapproved_payroll_runs(monkeypatch):
    from datetime import datetime, timezone

    employee, slip, _run, _organization, membership, user = _fixture()
    slip.created_at = datetime.now(timezone.utc)

    class ListQuery:
        def __init__(self):
            self.join_args = None
            self.criteria = ()
        def join(self, *args):
            self.join_args = args
            return self
        def filter(self, *criteria):
            self.criteria = criteria
            return self
        def order_by(self, *_args):
            return self
        def limit(self, *_args):
            return self
        def all(self):
            return [slip]

    query = ListQuery()
    class ListDB:
        def query(self, model):
            assert model is PayrollPayslip
            return query

    monkeypatch.setattr(hr_workforce, "require_permission", lambda *_args: None)
    monkeypatch.setattr(hr_workforce, "_employee_for_user", lambda *_args: employee)
    result = hr_workforce.self_service_payslips(membership, user, ListDB())

    assert result[0]["id"] == slip.id
    assert query.join_args[0] is PayrollRun
    rendered_criteria = " ".join(str(item) for item in query.criteria)
    assert "payroll_runs.status IN" in rendered_criteria
    assert "approved" in rendered_criteria and "paid" in rendered_criteria
