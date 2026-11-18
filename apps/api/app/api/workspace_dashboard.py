"""Role- and branch-aware workspace dashboard aggregations."""
from datetime import datetime, time, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.authorization import ALL_TENANT_MODULES, branch_scope_ids, has_effective_permission
from app.core.database import get_db
from app.core.hr_payroll_models import HREmployee, HRLeaveRequest
from app.core.models import (
    AccountingInvoice, AccountingJournal, CRMLead, InventoryProduct,
    NoticeDismissal, POSSale, Record, SchoolLearner, SystemNotice, User,
)
from app.core.security import current_user
from app.core.tenancy import active_membership, _has_active_module_entitlement
from app.api.workspace_access import _active_subscription

router = APIRouter(prefix="/api/v1/workspace", tags=["workspace dashboard"])


def _branch_filter(query, model, branch_ids):
    """Apply branch scope only to branch-owned models.

    Some catalog entities (for example inventory product definitions) are
    organization-wide and intentionally have no branch_id column. PostgreSQL
    tenant RLS still applies; branch stock and transactions are scoped in their
    own branch-owned ledgers.
    """
    if not hasattr(model, "branch_id") or branch_ids is None:
        return query
    if not branch_ids:
        return query.filter(False)
    return query.filter(or_(model.branch_id.is_(None), model.branch_id.in_(branch_ids)))


def _workflow_task_query(db, organization_id: int, branch_ids):
    """Build the workflow query with branch filtering before its row limit."""
    query = db.query(Record).filter_by(
        organization_id=organization_id, module_key="workflow_engine", record_type="workflow.instance",
    )
    query = _branch_filter(query, Record, branch_ids)
    return query.order_by(Record.id.desc()).limit(500)


def _notice_matches_branch_scope(audience: dict, branch_ids) -> bool:
    """Hide branch-targeted notices from memberships outside their branch scope."""
    if not isinstance(audience, dict):
        return False
    if "branch_ids" not in audience:
        return True
    targets = audience.get("branch_ids")
    if not isinstance(targets, list) or not targets:
        return False
    if branch_ids is None:  # Membership has an unrestricted branch assignment.
        return True
    allowed = {str(branch_id) for branch_id in branch_ids}
    return bool(allowed.intersection(str(branch_id) for branch_id in targets))


def _count(query) -> int:
    return int(query.scalar() or 0)


@router.get("/dashboard")
def workspace_dashboard(
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Return KPIs, assigned workflow tasks and live notices for this member."""
    organization_id = membership.organization_id
    role = (membership.role or "").lower()
    now = datetime.now(timezone.utc)
    branch_ids = branch_scope_ids(membership)
    subscription, plan = _active_subscription(db, organization_id)
    # Match the same effective entitlement calculation used by workspace access
    # and the API boundary. Tenant contract overrides must work even when no
    # subscription plan is attached (e.g. manually granted QA/customer access).
    entitled_modules = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, organization_id, module)
    }
    # Keep dashboard visibility in lockstep with /workspace/access: explicit
    # organization module activation narrows (but never expands) entitlements.
    activation = db.query(Record).filter_by(
        organization_id=organization_id, module_key="customer-admin",
        record_type="module_activation", branch_id=None,
    ).first()
    if activation is not None:
        configured = (activation.data or {}).get("enabled_modules", [])
        entitled_modules &= set(configured) if isinstance(configured, list) else set()
    modules = {
        module for module in entitled_modules
        if has_effective_permission(db, membership, module, "read")
    }
    kpis = []

    if "crm" in modules:
        query = db.query(func.count(CRMLead.id)).filter(CRMLead.organization_id == organization_id)
        query = _branch_filter(query, CRMLead, branch_ids)
        kpis.append({"key": "crm_leads", "module": "crm", "label": "Sales leads", "value": _count(query)})

    if "billing" in modules:
        query = db.query(func.count(AccountingInvoice.id)).filter(
            AccountingInvoice.organization_id == organization_id,
            AccountingInvoice.due_date < now,
            AccountingInvoice.total > AccountingInvoice.amount_paid,
            AccountingInvoice.status.notin_(("paid", "cancelled", "void")),
        )
        query = _branch_filter(query, AccountingInvoice, branch_ids)
        kpis.append({"key": "overdue_invoices", "module": "billing", "label": "Overdue invoices", "value": _count(query)})

    if "finance" in modules:
        query = db.query(func.count(AccountingJournal.id)).filter(
            AccountingJournal.organization_id == organization_id,
            AccountingJournal.status == "draft",
        )
        query = _branch_filter(query, AccountingJournal, branch_ids)
        kpis.append({"key": "draft_journals", "module": "finance", "label": "Draft journals", "value": _count(query)})

    if "inventory" in modules:
        value = _count(db.query(func.count(InventoryProduct.id)).filter(
            InventoryProduct.organization_id == organization_id,
            InventoryProduct.is_active.is_(True),
        ))
        kpis.append({"key": "active_products", "module": "inventory", "label": "Active products", "value": value})

    if "pos" in modules:
        start_of_day = datetime.combine(now.date(), time.min, tzinfo=timezone.utc)
        query = db.query(func.count(POSSale.id)).filter(
            POSSale.organization_id == organization_id, POSSale.created_at >= start_of_day,
        )
        query = _branch_filter(query, POSSale, branch_ids)
        kpis.append({"key": "today_pos_sales", "module": "pos", "label": "Today's POS sales", "value": _count(query)})

    if "hr" in modules:
        employees = db.query(func.count(HREmployee.id)).filter(
            HREmployee.organization_id == organization_id, HREmployee.employment_status == "active",
        )
        employees = _branch_filter(employees, HREmployee, branch_ids)
        kpis.append({"key": "active_employees", "module": "hr", "label": "Active employees", "value": _count(employees)})
        leave = db.query(func.count(HRLeaveRequest.id)).filter(
            HRLeaveRequest.organization_id == organization_id, HRLeaveRequest.status == "pending",
        )
        leave = _branch_filter(leave, HRLeaveRequest, branch_ids)
        kpis.append({"key": "pending_leave", "module": "hr", "label": "Leave requests awaiting review", "value": _count(leave)})

    if "school" in modules:
        learners = db.query(func.count(SchoolLearner.id)).filter(
            SchoolLearner.organization_id == organization_id,
        )
        learners = _branch_filter(learners, SchoolLearner, branch_ids)
        kpis.append({"key": "school_learners", "module": "school", "label": "Learner records", "value": _count(learners)})

    # Other industry modules use the shared record envelope where a dedicated
    # aggregate is not yet registered. This is a real persisted-record count,
    # not a fabricated KPI or placeholder.
    for module in sorted(modules - {"crm", "billing", "finance", "inventory", "pos", "hr", "school", "workflows", "reports", "developer", "documents", "customer-admin"}):
        query = db.query(func.count(Record.id)).filter(
            Record.organization_id == organization_id, Record.module_key == module,
        )
        query = _branch_filter(query, Record, branch_ids)
        kpis.append({"key": f"{module}_records", "module": module, "label": f"{module.replace('_', ' ').title()} records", "value": _count(query)})

    tasks = []
    overdue = []
    if "workflows" in modules:
        # Branch scope is applied before the row limit (SQLAlchemy requires this).
        task_query = _workflow_task_query(db, organization_id, branch_ids)
        for row in task_query.all():
            data = row.data or {}
            if data.get("status") != "pending":
                continue
            assigned = user.id in data.get("assignee_user_ids", []) or (
                data.get("assignee_role") and str(data.get("assignee_role")).lower() == role
            )
            if not assigned:
                continue
            due_at = data.get("due_at")
            try:
                is_overdue = bool(due_at and datetime.fromisoformat(due_at.replace("Z", "+00:00")) <= now)
            except (TypeError, ValueError):
                is_overdue = False
            task = {
                "id": row.id,
                "title": data.get("title") or data.get("name") or "Approval task",
                "module_key": data.get("module_key"),
                "status": data.get("status"),
                "due_at": due_at,
                "branch_id": row.branch_id,
                "overdue": is_overdue,
            }
            tasks.append(task)
            if is_overdue:
                overdue.append({
                    "key": f"overdue-workflow-{row.id}",
                    "severity": "warning",
                    "title": "Overdue approval",
                    "message": task["title"],
                    "created_at": due_at,
                    "task_id": row.id,
                })

    dismissed = {
        row.notice_id for row in db.query(NoticeDismissal).filter_by(user_id=user.id).all()
    }
    notice_query = db.query(SystemNotice).filter(
        SystemNotice.status == "published",
        SystemNotice.starts_at <= now,
        or_(SystemNotice.organization_id.is_(None), SystemNotice.organization_id == organization_id),
        or_(SystemNotice.expires_at.is_(None), SystemNotice.expires_at > now),
    ).order_by(SystemNotice.created_at.desc()).limit(100)
    alerts = []
    for notice in notice_query.all():
        if notice.id in dismissed:
            continue
        audience = notice.audience or {}
        if audience.get("user_ids") and user.id not in audience["user_ids"]:
            continue
        if audience.get("platform_roles") and user.platform_role not in audience["platform_roles"]:
            continue
        if not _notice_matches_branch_scope(audience, branch_ids):
            continue
        alerts.append({
            "key": f"notice-{notice.id}",
            "severity": notice.severity,
            "title": notice.title,
            "message": notice.message,
            "created_at": notice.created_at.isoformat() if notice.created_at else None,
        })
    alerts.extend(overdue)
    tasks.sort(key=lambda item: item["due_at"] or "9999")
    return {
        "organization_id": organization_id,
        "membership_id": membership.id,
        "role": role,
        "active_branch_id": getattr(membership, "_active_branch_id", None),
        "subscription_status": subscription.status if subscription else "no_active_subscription",
        "modules": sorted(modules),
        "kpis": kpis,
        "pending_task_count": len(tasks),
        "overdue_task_count": len(overdue),
        "tasks": tasks[:12],
        "alerts": alerts[:12],
        "generated_at": now.isoformat(),
    }
