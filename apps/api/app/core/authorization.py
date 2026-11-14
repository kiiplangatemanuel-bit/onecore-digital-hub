"""Central tenant-role and branch-scope authorization helpers.

Membership.branch_scope is either "*" (all branches) or a comma-separated
list of branch identifiers. Empty scopes intentionally grant no branch access.
"""
from fastapi import HTTPException

ROLE_PERMISSIONS = {
    "org_admin": {"read", "create", "update", "delete", "manage"},
    "branch_admin": {"read", "create", "update", "delete"},
    "manager": {"read", "create", "update"},
    "accountant": {"read", "create", "update"},
    "staff": {"read", "create"},
    "viewer": {"read"},
    # School role grants are narrow; portal reads also require explicit learner links.
    "teacher": {"read", "create", "update"},
    "guardian": {"read"},
    "school_admin": {"read", "create", "update", "delete", "manage"},
    "hr_admin": {"read"},
    "hr_manager": {"read"},
    "payroll_manager": {"read"},
    "payroll_approver": {"read"},
    "payroll_payment": {"read"},
    "payroll_accounting": {"read"},
}

def require_permission(membership, action: str) -> None:
    """Raise 403 unless the membership role explicitly grants action."""
    allowed = ROLE_PERMISSIONS.get((membership.role or "").lower(), set())
    if action not in allowed:
        raise HTTPException(status_code=403, detail="Insufficient organization permissions")

def branch_scope_ids(membership, include_selected: bool = True):
    """Return allowed branch IDs, optionally narrowed to the selected branch."""
    selected = getattr(membership, "_active_branch_id", None)
    if include_selected and selected:
        return [str(selected)]
    raw = (membership.branch_scope or "").strip()
    if raw == "*":
        return None
    return [item.strip() for item in raw.split(",") if item.strip()]

def can_access_branch(membership, branch_id) -> bool:
    selected = getattr(membership, "_active_branch_id", None)
    if selected:
        # Null branch IDs represent organization-wide records, not another branch.
        return branch_id is None or str(branch_id) == str(selected)
    allowed = branch_scope_ids(membership)
    if allowed is None:
        return True
    return branch_id is not None and str(branch_id) in allowed


# Role-to-module grants are a second boundary after subscription entitlements.
ALL_TENANT_MODULES = {
    "crm", "billing", "finance", "hr", "inventory", "procurement", "pos",
    "school", "hospital", "pharmacy", "laboratory", "sacco", "property",
    "hotel", "restaurant", "industry", "documents", "developer", "reports",
    "workflows", "ai",
}
ROLE_MODULES = {
    "org_admin": ALL_TENANT_MODULES | {"customer-admin"},
    "branch_admin": ALL_TENANT_MODULES | {"customer-admin"},
    "manager": {"crm", "billing", "inventory", "procurement", "pos", "reports", "workflows", "documents"},
    "accountant": {"billing", "finance", "reports", "documents", "workflows"},
    "staff": {"crm", "inventory", "pos", "documents", "workflows"},
    "viewer": {"reports", "documents"},
    "teacher": {"school", "documents", "workflows"},
    "guardian": {"school"},
    "school_admin": {"school", "billing", "reports", "documents", "workflows"},
    "hr_admin": {"hr", "reports", "documents", "workflows"},
    "hr_manager": {"hr", "reports", "documents", "workflows"},
    "payroll_manager": {"hr", "finance", "reports", "documents", "workflows"},
    "payroll_approver": {"hr", "finance", "reports", "workflows"},
    "payroll_payment": {"hr", "finance", "reports"},
    "payroll_accounting": {"hr", "finance", "reports"},
}

# Ordered longest/specific prefixes first to avoid ambiguous route classification.
MODULE_PATH_PREFIXES = (
    ("/api/v1/accounting/invoices", "billing"),
    ("/api/v1/accounting/aging", "billing"),
    ("/api/v1/subscriptions", "billing"),
    ("/api/v1/accounting", "finance"),
    ("/api/v1/billing", "billing"),
    ("/api/v1/inventory", "inventory"),
    ("/api/v1/procurement", "procurement"),
    ("/api/v1/pos", "pos"),
    ("/api/v1/crm", "crm"),
    ("/api/v1/school", "school"),
    ("/api/v1/hospital", "hospital"),
    ("/api/v1/healthcare", "hospital"),
    ("/api/v1/pharmacy", "pharmacy"),
    ("/api/v1/laboratory", "laboratory"),
    ("/api/v1/sacco", "sacco"),
    ("/api/v1/property", "property"),
    ("/api/v1/hotel", "hotel"),
    ("/api/v1/restaurant", "restaurant"),
    ("/api/v1/industry", "industry"),
    ("/api/v1/hr", "hr"),
    ("/api/v1/payroll", "hr"),
    ("/api/v1/workflows", "workflows"),
    ("/api/v1/ai", "ai"),
    ("/api/v1/developer", "developer"),
    ("/api/v1/documents", "documents"),
    ("/api/v1/files", "documents"),
    ("/api/v1/reports", "reports"),
    ("/api/v1/operations/audit", "reports"),
)


def module_for_request_path(path: str) -> str | None:
    """Resolve known operational API paths to their entitlement module."""
    if path.startswith("/api/v1/records/"):
        parts = path.split("/")
        return parts[4] if len(parts) > 4 else None
    for prefix, module in MODULE_PATH_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return module
    return None
