from types import SimpleNamespace

from app.services.payroll_scope import payslip_employee_branch_ids


def test_selected_branch_limits_employee_payslips_even_for_org_wide_payroll_runs():
    membership = SimpleNamespace(branch_scope="*", _active_branch_id=7)
    assert payslip_employee_branch_ids(membership) == [7]


def test_branch_admin_scope_limits_employee_payslips_to_allowed_branches():
    membership = SimpleNamespace(branch_scope="3,5,8", _active_branch_id=None)
    assert payslip_employee_branch_ids(membership) == [3, 5, 8]


def test_unrestricted_org_admin_can_export_all_branches():
    membership = SimpleNamespace(branch_scope="*", _active_branch_id=None)
    assert payslip_employee_branch_ids(membership) is None


def test_empty_or_invalid_branch_scope_fails_closed():
    empty = SimpleNamespace(branch_scope="", _active_branch_id=None)
    invalid = SimpleNamespace(branch_scope="not-a-branch", _active_branch_id=None)
    assert payslip_employee_branch_ids(empty) == []
    assert payslip_employee_branch_ids(invalid) == []
