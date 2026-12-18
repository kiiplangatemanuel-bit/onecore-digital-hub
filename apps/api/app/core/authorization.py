"""Central tenant-role, RLS tenant isolation, and branch-scope authorization helpers.

Membership.branch_scope is either "*" (all branches) or a comma-separated
list of branch identifiers. Empty scopes intentionally grant no branch access.
"""
import re

from fastapi import HTTPException
from app.core.module_registry import TENANT_MODULE_KEYS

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
    "school_student": {"read"},
    # Higher-education roles reuse the existing Education Management entitlement.
    "student": {"read"},
    "department_head": {"read", "update", "manage"},
    "hod": {"read", "update", "manage"},
    "dean": {"read", "update", "manage"},
    "faculty_dean": {"read", "update", "manage"},
    "lecturer": {"read", "create", "update"},
    "registrar": {"read", "create", "update", "manage"},
    "education_finance": {"read", "create", "update"},
    "education_finance_approver": {"read", "update"},
    "university_admin": {"read", "create", "update", "delete", "manage"},
    "hr_admin": {"read", "create", "update"},
    "hr_manager": {"read", "update"},
    "payroll_manager": {"read", "update"},
    "payroll_approver": {"read", "update"},
    "payroll_payment": {"read", "update"},
    "payroll_accounting": {"read"},
    "developer": {"read", "create", "update", "delete", "manage"},
    "sacco_manager": {"read", "create", "update"},
    "sacco_officer": {"read", "create"},
    "sacco_kyc_approver": {"read", "update"},
    "sacco_treasurer": {"read", "create", "update"},
    "sacco_auditor": {"read"},
    "sacco_credit_officer": {"read", "create", "update"},
    "sacco_credit_approver": {"read", "update"},
    "sacco_guarantor_verifier": {"read", "update"},
    # Healthcare roles: clinical, dispensing and laboratory duties are separated.
    "hospital_clinician": {"read", "create", "update"},
    "hospital_nurse": {"read", "create", "update"},
    "hospital_receptionist": {"read", "create"},
    "pharmacist": {"read", "create", "update"},
    "laboratory_technician": {"read", "create", "update"},
    # Hospitality and property roles are separated from finance approval.
    "hotel_receptionist": {"read", "create", "update"},
    "hotel_manager": {"read", "create", "update"},
    "property_officer": {"read", "create", "update"},
    "property_manager": {"read", "create", "update"},
    # Finance approvers can approve/update but cannot create the item they approve.
    "finance_controller": {"read", "create", "update"},
    "finance_approver": {"read", "update"},
}

def require_permission(membership, action: str) -> None:
    """Raise 403 unless the membership role explicitly grants action."""
    dynamic = getattr(membership, "_effective_permissions", None)
    allowed = dynamic if dynamic is not None else ROLE_PERMISSIONS.get((membership.role or "").lower(), set())
    if action not in allowed:
        raise HTTPException(status_code=403, detail="Insufficient organization permissions")

def branch_scope_ids(membership, include_selected: bool = True):
    """Return membership-authorized branches, optionally narrowed to the selection.

    The selected branch is context, not an authorization grant. Always intersect
    it with the membership's verified branch scope so a stale or forged active
    branch cannot expand access.
    """
    raw = (membership.branch_scope or "").strip()
    allowed = None if raw == "*" else [item.strip() for item in raw.split(",") if item.strip()]
    selected = getattr(membership, "_active_branch_id", None)
    if include_selected and selected:
        selected = str(selected)
        if allowed is not None and selected not in allowed:
            return []
        return [selected]
    return allowed


def can_access_branch(membership, branch_id) -> bool:
    selected = getattr(membership, "_active_branch_id", None)
    allowed = branch_scope_ids(membership)
    if selected:
        # A selected branch must itself be authorized before even
        # organization-wide records can be exposed in that context.
        if not allowed or str(selected) not in allowed:
            return False
        # Null branch IDs represent organization-wide records, not another branch.
        return branch_id is None or str(branch_id) == str(selected)
    if allowed is None:
        return True
    return branch_id is not None and str(branch_id) in allowed


# Role-to-module grants are a second boundary after subscription entitlements.
ALL_TENANT_MODULES = set(TENANT_MODULE_KEYS)
ROLE_MODULES = {
    "org_admin": ALL_TENANT_MODULES | {"customer-admin"},
    "branch_admin": ALL_TENANT_MODULES - {"customer-admin"},
    "manager": {"crm", "billing", "inventory", "procurement", "pos", "reports", "workflows", "documents"},
    "accountant": {"billing", "finance", "reports", "documents", "workflows"},
    "staff": {"crm", "inventory", "pos", "documents", "workflows"},
    "viewer": {"reports", "documents"},
    "teacher": {"school", "documents", "workflows"},
    "guardian": {"school"},
    "school_admin": {"school", "billing", "reports", "documents", "workflows"},
    "school_student": {"school"},
    "student": {"school", "documents", "workflows"},
    "department_head": {"school", "documents", "workflows"},
    "hod": {"school", "documents", "workflows"},
    "dean": {"school", "documents", "workflows"},
    "faculty_dean": {"school", "documents", "workflows"},
    "lecturer": {"school", "documents", "workflows"},
    "registrar": {"school", "documents", "workflows", "reports"},
    "education_finance": {"school", "finance", "billing", "reports", "documents", "workflows"},
    "education_finance_approver": {"school", "finance", "billing", "reports", "workflows"},
    "university_admin": {"school", "finance", "billing", "reports", "documents", "workflows"},
    "hr_admin": {"hr", "reports", "documents", "workflows"},
    "hr_manager": {"hr", "reports", "documents", "workflows"},
    "payroll_manager": {"hr", "finance", "reports", "documents", "workflows"},
    "payroll_approver": {"hr", "finance", "reports", "workflows"},
    "payroll_payment": {"hr", "finance", "reports"},
    "payroll_accounting": {"hr", "finance", "reports"},
    "developer": {"developer", "documents", "workflows"},
    "sacco_manager": {"sacco"},
    "sacco_officer": {"sacco"},
    "sacco_kyc_approver": {"sacco"},
    "sacco_treasurer": {"sacco"},
    "sacco_auditor": {"sacco"},
    "sacco_credit_officer": {"sacco"},
    "sacco_credit_approver": {"sacco"},
    "sacco_guarantor_verifier": {"sacco"},
    "hospital_clinician": {"hospital"},
    "hospital_nurse": {"hospital"},
    "hospital_receptionist": {"hospital", "billing"},
    "pharmacist": {"pharmacy", "hospital"},
    "laboratory_technician": {"laboratory", "hospital"},
    "hotel_receptionist": {"hotel", "billing"},
    "hotel_manager": {"hotel", "inventory", "billing", "reports"},
    "property_officer": {"property"},
    "property_manager": {"property", "billing", "finance", "reports"},
    "finance_controller": {"finance", "billing", "reports"},
    "finance_approver": {"finance", "billing", "reports"},
}

# Ordered longest/specific prefixes first to avoid ambiguous route classification.
MODULE_PATH_PREFIXES = (
    ("/api/v1/integrations/mpesa/settlements", "finance"),
    ("/api/v1/integrations/mpesa", "billing"),
    ("/api/v1/pharmacy-lab/billing", "billing"),
    ("/api/v1/pharmacy-lab/claims", "billing"),
    ("/api/v1/pharmacy-lab", "pharmacy"),
    ("/api/v1/pharmacy", "pharmacy"),
    ("/api/v1/lab", "laboratory"),
    ("/api/v1/platform/programme", "customer-admin"),
    ("/api/v1/workspace/organization", "customer-admin"),
    ("/api/v1/workspace/modules", "customer-admin"),
    ("/api/v1/workspace/audit", "customer-admin"),
    ("/api/v1/workspace/communication/brand", "customer-admin"),
    ("/api/v1/workspace/documents", "documents"),
    ("/api/v1/domains", "customer-admin"),
    ("/api/v1/branches", "customer-admin"),
    ("/api/v1/members", "customer-admin"),
    ("/api/v1/invitations", "customer-admin"),
    ("/api/v1/branding", "customer-admin"),
    ("/api/v1/integrations", "developer"),
    ("/api/v1/tax", "finance"),
    ("/api/v1/accounting/invoices", "billing"),
    ("/api/v1/accounting/aging", "billing"),
    ("/api/v1/subscriptions", "billing"),
    ("/api/v1/services", "billing"),
    ("/api/v1/accounting", "finance"),
    ("/api/v1/education/finance/students", "school"),
    ("/api/v1/education/finance", "finance"),
    ("/api/v1/billing", "billing"),
    ("/api/v1/inventory", "inventory"),
    ("/api/v1/procurement", "procurement"),
    ("/api/v1/pos", "pos"),
    ("/api/v1/crm", "crm"),
    ("/api/v1/education", "school"),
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
    ("/api/v1/developer", "developer"),
    ("/api/v1/documents", "documents"),
    ("/api/v1/files", "documents"),
    ("/api/v1/bi", "reports"),
    ("/api/v1/reports", "reports"),
    ("/api/v1/operations/audit", "reports"),
)


def module_for_request_path(path: str) -> str | None:
    """Resolve known operational API paths to their entitlement module."""
    # The grouped module catalogue is membership-scoped metadata. It reports
    # each module's effective access flags and remains visible to authenticated
    # members, not only customer-admin users.
    if path.rstrip("/") == "/api/v1/workspace/modules/catalog":
        return None
    if path.startswith("/api/v1/records/"):
        parts = path.split("/")
        return parts[4] if len(parts) > 4 else None
    # Canonical module-key routes are automatically covered, so introducing a
    # new router under /api/v1/<module>/ cannot silently bypass entitlement
    # classification merely because its prefix was not added to the legacy map.
    parts = path.split("/")
    if len(parts) > 3 and parts[3] in ALL_TENANT_MODULES:
        return parts[3]
    for prefix, module in MODULE_PATH_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return module
    return None


def school_student_path_allowed(path: str, method: str) -> bool:
    """Keep K-12 student memberships on self-owned portal and published reports."""
    if method.upper() not in {"GET", "HEAD", "OPTIONS"}:
        return False
    return (
        path.rstrip("/") == "/api/v1/school/student/portal"
        or path.rstrip("/") == "/api/v1/workspace/access"
        or path.rstrip("/") == "/api/v1/workspace/modules/catalog"
        or re.fullmatch(r"/api/v1/school/report-cards/\d+/pdf", path) is not None
    )


def request_module_action(path: str, method: str) -> tuple[str, str] | None:
    """Resolve the module and coarse action required by an HTTP operation."""
    module = module_for_request_path(path)
    if not module:
        return None
    verb = method.upper()
    if verb in {"GET", "HEAD", "OPTIONS"}:
        action = "read"
    elif verb == "DELETE":
        action = "delete"
    elif verb in {"PUT", "PATCH"}:
        if path.rstrip("/") == "/api/v1/workflows/notifications/preferences":
            # A member may manage their own delivery preferences without
            # needing the tenant-wide update grant.
            action = "read"
        else:
            action = "manage" if path.startswith("/api/v1/workflows/definitions/") else "update"
    elif verb == "POST":
        tail = path.rstrip("/").rsplit("/", 1)[-1].lower()
        normalized_path = path.rstrip("/")
        if re.fullmatch(r"/api/v1/school/guardian/learners/\d+/payments", normalized_path):
            action = "read"  # Guardian payment routes enforce linked-learner permissions themselves.
        elif normalized_path in {"/api/v1/education/students/me/service-requests", "/api/v1/education/students/me/graduation-applications"}:
            action = "read"  # Self-owned student requests are route-guarded and do not grant tenant-wide create.
        elif path.rstrip("/") == "/api/v1/workspace/documents/bulk-export":
            action = "read"
        elif (path.startswith("/api/v1/workspace/documents/") and path.endswith("/assign")):
            action = "update"
        elif (path.startswith("/api/v1/workspace/documents/") and
              (path.endswith("/acknowledge") or path.endswith("/mark-viewed"))):
            action = "read"
        elif (path.rstrip("/") == "/api/v1/workspace/documents"
                or (path.startswith("/api/v1/workspace/documents/") and
                    (path.endswith("/versions") or path.endswith("/submit-review") or path.endswith("/signed-file") or path.endswith("/signed-file/upload")))):
            action = "update"
        elif path.startswith("/api/v1/workflows/") and tail == "migrate":
            action = "manage"
        elif path.rstrip("/") == "/api/v1/workflows/department-tasks":
            action = "update"  # Task assignment is a manager operation, not an employee create grant.
        elif path.startswith("/api/v1/hr/"):
            action = "update"  # HR route-level role guards authorize the specific operation.
        elif path.startswith("/api/v1/payroll/"):
            action = "read" if tail == "post-to-accounting" else "update"
        elif tail in {"settings", "mapping", "policy", "definitions", "templates", "config",
                    "configuration", "roles", "domains", "branches", "members", "invitations"}:
            action = "manage"
        else:
            action = "update" if tail in {
                "approve", "reject", "post", "submit", "submit-for-approval",
                "approval", "approval-decision", "decision", "mark-paid", "post-to-accounting",
                "reverse-accounting-journal", "employment-status", "dispense", "refill",
                "quarantine", "recall", "adjust", "return", "disposition", "convert",
                "award", "receive", "inspect", "start-processing", "validate", "deliver",
                "acknowledge", "rotate-key", "rotate-secret", "retry", "test", "activate", "deactivate", "revoke", "calibration", "moderation",
                "promotions", "allocate", "cancel", "close", "reconcile", "void",
                "refund", "reverse", "activate", "deactivate", "complete", "dispatch",
                "settle", "publish", "transition",
            } else "create"
    else:
        action = "read"
    return module, action


def has_effective_permission(db, membership, module: str, action: str) -> bool:
    """Resolve member override > organization role matrix > safe role default."""
    permission_key = f"{module}.{action}"
    cache = getattr(membership, "_effective_permission_cache", None)
    if cache is None:
        cache = {}
        membership._effective_permission_cache = cache
    if permission_key in cache:
        return cache[permission_key]
    from app.core.models import MembershipPermissionOverride, OrganizationRolePermission

    override = db.query(MembershipPermissionOverride).filter_by(
        organization_id=membership.organization_id,
        membership_id=membership.id,
        permission_key=permission_key,
    ).first()
    if override is not None:
        cache[permission_key] = bool(override.allowed)
        return cache[permission_key]

    configured = db.query(OrganizationRolePermission).filter_by(
        organization_id=membership.organization_id,
        role_code=(membership.role or "").lower(),
        permission_key=permission_key,
    ).first()
    if configured is not None:
        cache[permission_key] = bool(configured.allowed)
        return cache[permission_key]

    # Defaults preserve the existing least-privilege role matrix. An unknown
    # role has no implicit permissions; org_admin retains tenant governance.
    role = (membership.role or "").lower()
    cache[permission_key] = module in ROLE_MODULES.get(role, set()) and action in ROLE_PERMISSIONS.get(role, set())
    return cache[permission_key]
