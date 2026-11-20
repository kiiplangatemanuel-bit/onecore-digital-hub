"""Read-only, tenant-scoped OneCore AI module query tools.

The adapters inspect only registered SQLAlchemy tables with an organization_id
column, use a strict per-module table-prefix allow-list, apply tenant and branch
filters in SQL, redact sensitive columns, and never write business records.
"""
from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import MetaData, Table, and_, select
from sqlalchemy.orm import Session

from app.core.database import Base, get_db
from app.core.models import AuditEvent, User
from app.core.security import current_user
from app.core.tenancy import active_membership, _has_active_module_entitlement, can_access_branch
from app.core.authorization import has_effective_permission
from app.services.ai_usage_policy import enforce_ai_access

router = APIRouter(prefix="/api/v1/ai-platform", tags=["onecore-ai-module-tools"])

# Prefixes are intentionally narrow. A table must also have organization_id.
MODULE_TABLE_PREFIXES = {
    "finance": ("accounting_", "finance_", "journal_", "budget_", "bank_", "fx_", "invoice_", "payment_", "supplier_"),
    "hr": ("hr_", "payroll_"),
    "inventory": ("inventory_", "stock_"),
    "school": ("school_", "learner_", "student_", "fee_"),
    "sacco": ("sacco_", "member_", "loan_"),
    "procurement": ("procurement_", "supplier_"),
}
MODULE_ALIASES = {
    "finance": ("finance", "accounting", "journal", "supplier invoice", "unpaid invoice", "reconcile", "payment"),
    "hr": ("payroll", "salary", "payslip", "employee", "staff"),
    "inventory": ("inventory", "stock", "low stock", "reorder", "item"),
    "school": ("school", "student", "learner", "school fee", "fee arrears", "tuition"),
    "sacco": ("sacco", "member savings", "loan", "contribution", "shares"),
    "procurement": ("procurement", "supplier", "purchase order", "requisition", "goods received"),
}
BLOCKED_COLUMNS = (
    "password", "secret", "token", "credential", "email", "phone", "mobile",
    "national_id", "identity", "dob", "birth", "patient", "medical", "diagnosis",
    "account_number", "account_id", "card", "bank_account", "tax_pin", "kra_pin",
    "employee", "staff", "member", "student", "learner", "patient", "contact", "person",
)
SEARCHABLE_TYPES = {"str", "int", "float", "bool"}


class ModuleQueryIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    module: str | None = Field(default=None, pattern=r"^(finance|hr|inventory|school|sacco|procurement)$")
    branch_id: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=25, ge=1, le=50)


SENSITIVE_EXECUTION_PATTERNS = (
    r"\\b(generate|run|process|approve|finali[sz]e)\\s+(the\\s+)?payroll\\b",
    r"\\b(pay|send money|transfer funds|disburse)\\b",
    r"\\b(post|reverse)\\s+(a\\s+)?journal\\b",
    r"\\b(approve|issue|create)\\s+(a\\s+)?(purchase order|requisition)\\b",
    r"\\b(disburse|approve)\\s+(a\\s+)?loan\\b",
    r"\\b(change|update|delete)\\s+(employee|student|member|stock)\\b",
)


def is_sensitive_execution_request(question: str) -> bool:
    value = (question or "").lower()
    return any(re.search(pattern, value) for pattern in SENSITIVE_EXECUTION_PATTERNS)


def route_module(question: str, explicit: str | None = None) -> str:
    if explicit:
        return explicit
    value = (question or "").lower()
    matches = []
    for module, terms in MODULE_ALIASES.items():
        score = sum(1 for term in terms if term in value)
        if score:
            matches.append((score, module))
    if not matches:
        raise HTTPException(422, "I could not identify a supported OneCore module. Specify finance, hr, inventory, school, sacco or procurement.")
    matches.sort(reverse=True)
    if len(matches) > 1 and matches[0][0] == matches[1][0]:
        raise HTTPException(422, "Your question spans multiple modules. Ask about one module at a time or specify the module.")
    return matches[0][1]


def _safe_columns(table: Table) -> list[str]:
    result = []
    for column in table.columns:
        name = column.name.lower()
        if any(term in name for term in BLOCKED_COLUMNS):
            continue
        if name in {"id", "organization_id", "branch_id", "created_by", "updated_by"}:
            continue
        try:
            python_type = column.type.python_type
        except (AttributeError, NotImplementedError):
            continue
        if python_type in (str, int, float, bool):
            result.append(column.name)
    return result[:20]


def _module_tables(metadata: MetaData, module: str) -> list[Table]:
    prefixes = MODULE_TABLE_PREFIXES[module]
    return sorted(
        [table for table in metadata.tables.values()
         if table.name.startswith(prefixes) and "organization_id" in table.c],
        key=lambda table: table.name,
    )


def query_module_records(db: Session, organization_id: int, module: str,
                         question: str, branch_id: str | None = None,
                         limit: int = 25) -> dict[str, Any]:
    """Return bounded, redacted read-only rows from tenant-keyed module tables."""
    metadata = Base.metadata
    tables = _module_tables(metadata, module)
    results = []
    stop_words = {"show", "me", "the", "which", "what", "are", "is", "for", "this",
                  "that", "please", "all", "list", "get", "find", "my", "our",
                  "items", "item", "inventory", "stock", "payroll", "salary",
                  "employee", "school", "student", "learner", "sacco", "member",
                  "finance", "accounting", "procurement", "supplier", "invoice",
                  "invoices", "purchase", "orders", "order", "reconcile", "report"}
    terms = {term for term in re.findall(r"[a-z0-9]{3,}", question.lower())
             if term not in stop_words}
    for table in tables[:30]:
        if len(results) >= limit:
            break
        predicates = [table.c.organization_id == organization_id]
        if branch_id:
            if "branch_id" not in table.c:
                # Never widen a branch-scoped request to an organization-wide table.
                continue
            predicates.append(table.c.branch_id == branch_id)
        columns = _safe_columns(table)
        if not columns:
            continue
        statement = select(table).where(and_(*predicates)).limit(min(100, limit * 2))
        rows = db.execute(statement).mappings().all()
        for row in rows:
            safe = {key: (row[key].isoformat() if hasattr(row[key], "isoformat") else str(row[key]) if not isinstance(row[key], (str, int, float, bool)) else row[key]) for key in columns if row[key] is not None}
            searchable = " ".join(str(value).lower() for value in safe.values())
            if terms and not any(term in searchable for term in terms):
                continue
            results.append({"table": table.name, "record": safe})
            if len(results) >= limit:
                break
    return {"module": module, "organization_id": organization_id,
            "branch_id": branch_id, "count": len(results), "records": results,
            "read_only": True}


@router.post("/module-tools/query")
def query_onecore_module(payload: ModuleQueryIn,
                         membership=Depends(active_membership),
                         user: User = Depends(current_user),
                         db: Session = Depends(get_db)):
    enforce_ai_access(db, membership.organization_id)
    if is_sensitive_execution_request(payload.question):
        raise HTTPException(409, "This tool is read-only. Sensitive operations must use an authorized OneCore workflow with maker-checker approval.")
    module = route_module(payload.question, payload.module)
    if not _has_active_module_entitlement(db, membership.organization_id, module):
        raise HTTPException(403, f"The {module} module is not enabled for this organization")
    if not has_effective_permission(db, membership, module, "read"):
        raise HTTPException(403, f"You do not have read permission for the {module} module")
    branch_id = payload.branch_id or getattr(membership, "_active_branch_id", None)
    if branch_id and not can_access_branch(membership, branch_id):
        raise HTTPException(403, "Your membership is not authorized for this branch")
    result = query_module_records(db, membership.organization_id, module,
                                  payload.question, branch_id, payload.limit)
    db.add(AuditEvent(
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        action="onecore_ai.module_read",
        resource_type="onecore_ai_module",
        resource_id=module,
        detail=f"read_only_query; branch={branch_id or 'membership_scope'}; rows={result['count']}",
    ))
    db.commit()
    return result
