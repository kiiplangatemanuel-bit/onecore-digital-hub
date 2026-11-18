from types import SimpleNamespace

from app.api.hr_payroll import _payslips_for_authorized_branch_scope
from app.core.hr_payroll_models import HREmployee, PayrollPayslip


class _Query:
    def __init__(self):
        self.joins = []
        self.filters = []
        self.ordering = []
    def join(self, *args):
        self.joins.append(args)
        return self
    def filter(self, *criteria):
        self.filters.extend(criteria)
        return self
    def order_by(self, *criteria):
        self.ordering.extend(criteria)
        return self


class _DB:
    def __init__(self):
        self.query_result = _Query()
        self.model = None
    def query(self, model):
        self.model = model
        return self.query_result


def _compiled(criteria):
    return " ".join(str(item.compile(compile_kwargs={"literal_binds": True})) for item in criteria)


def test_selected_branch_limits_employee_payslips_even_for_org_wide_payroll_runs():
    db = _DB()
    membership = SimpleNamespace(organization_id=12, branch_scope="*", _active_branch_id="branch-a")
    run = SimpleNamespace(id=99, branch_id=None)
    query = _payslips_for_authorized_branch_scope(db, membership, run)
    assert db.model is PayrollPayslip
    assert db.query_result.joins[0][0] is HREmployee
    sql = _compiled(db.query_result.filters)
    assert "branch-a" in sql
    assert "hr_employees.branch_id IS NULL" not in sql


def test_assigned_multi_branch_scope_limits_employee_payslips():
    db = _DB()
    membership = SimpleNamespace(organization_id=12, branch_scope="branch-a,branch-b", _active_branch_id=None)
    run = SimpleNamespace(id=99, branch_id=None)
    _payslips_for_authorized_branch_scope(db, membership, run)
    sql = _compiled(db.query_result.filters)
    assert "branch-a" in sql and "branch-b" in sql


def test_unrestricted_org_admin_can_export_all_branches_for_org_wide_run():
    db = _DB()
    membership = SimpleNamespace(organization_id=12, branch_scope="*", _active_branch_id=None)
    run = SimpleNamespace(id=99, branch_id=None)
    _payslips_for_authorized_branch_scope(db, membership, run)
    # Only the organization and payroll-run filters are applied.
    assert len(db.query_result.filters) == 2


def test_branch_specific_run_never_includes_another_branch_payslip():
    db = _DB()
    membership = SimpleNamespace(organization_id=12, branch_scope="branch-a,branch-b", _active_branch_id=None)
    run = SimpleNamespace(id=99, branch_id="branch-a")
    _payslips_for_authorized_branch_scope(db, membership, run)
    sql = _compiled(db.query_result.filters)
    assert "branch-a" in sql
    assert "branch-b" not in sql
    assert "hr_employees.branch_id IS NULL" not in sql


def test_empty_scope_fails_closed_for_organization_wide_run():
    db = _DB()
    membership = SimpleNamespace(organization_id=12, branch_scope="", _active_branch_id=None)
    run = SimpleNamespace(id=99, branch_id=None)
    _payslips_for_authorized_branch_scope(db, membership, run)
    sql = _compiled(db.query_result.filters)
    assert "1!=1" in sql.replace(" ", "").lower()
