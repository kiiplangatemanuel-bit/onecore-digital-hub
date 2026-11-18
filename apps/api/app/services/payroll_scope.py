"""Branch-scope filtering helpers for confidential payroll exports."""
from app.core.authorization import branch_scope_ids


def payslip_employee_branch_ids(membership) -> list[int] | None:
    """Return branch IDs to apply to employee-level payslip rows.

    An organisation-wide payroll run (branch_id=None) is visible in a
    selected-branch workspace, but its payslips must still be restricted to
    employees in that selected branch. None means genuinely unrestricted.
    """
    allowed = branch_scope_ids(membership)
    if allowed is None:
        return None
    result = []
    for value in allowed:
        try:
            result.append(int(value))
        except (TypeError, ValueError):
            continue
    return result
