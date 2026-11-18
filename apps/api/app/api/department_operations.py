"""Department operations: tenant-safe departments, assigned work and performance.

This module reuses the existing records table, membership identity, branch RLS,
workflow notification inbox and audit log. It deliberately does not invent
financial postings; tasks that affect money must use the accounting/payment APIs.
"""
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.authorization import branch_scope_ids, can_access_branch
from app.core.database import get_db
from app.core.models import AuditEvent, Branch, Membership, Record, User
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.api.workflow_engine import NOTIFICATION_TYPE, _is_notification_recipient, _queue_notification

router = APIRouter(prefix="/api/v1/workflows", tags=["department operations"])
DEPARTMENT = "department"
TASK = "department_task"
ADMIN_ROLES = {"org_admin", "hr_admin"}
OVERSIGHT_ROLES = ADMIN_ROLES | {"hr_manager"}
MANAGER_ROLES = {"org_admin", "hr_admin", "hr_manager", "manager", "branch_admin"}


class DepartmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=30, pattern=r"^[A-Za-z0-9_-]+$")
    description: str = Field(default="", max_length=1000)
    branch_id: str | None = None
    manager_user_ids: list[int] = Field(default_factory=list, max_length=50)


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    manager_user_ids: list[int] | None = Field(default=None, max_length=50)
    is_active: bool | None = None


class TaskIn(BaseModel):
    department_id: int = Field(gt=0)
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(default="", max_length=4000)
    assignee_user_id: int = Field(gt=0)
    due_at: datetime | None = None
    priority: str = Field(default="normal", pattern=r"^(low|normal|high|urgent)$")
    branch_id: str | None = None


class TaskSubmitIn(BaseModel):
    submission: str = Field(min_length=1, max_length=8000)
    evidence_urls: list[str] = Field(default_factory=list, max_length=20)


class TaskReviewIn(BaseModel):
    decision: str = Field(pattern=r"^(approved|rejected)$")
    comment: str = Field(default="", max_length=2000)


def _now():
    return datetime.now(timezone.utc)


def _audit(db: Session, user: User, org_id: int, action: str, kind: str, row_id: int, detail: str = ""):
    db.add(AuditEvent(actor_user_id=user.id, organization_id=org_id, action=action,
                      resource_type=kind, resource_id=str(row_id), detail=detail[:4000]))


def _validate_branch(db: Session, membership, branch_id: str | None) -> str | None:
    allowed = branch_scope_ids(membership)
    if branch_id is None:
        if allowed is not None:
            raise HTTPException(422, "A branch_id is required for branch-scoped organization members")
        return None
    value = str(branch_id).strip()
    if not value or not can_access_branch(membership, value):
        raise HTTPException(404, "Branch not found")
    branch = db.query(Branch.id).filter_by(
        id=value, organization_id=membership.organization_id, is_active=True
    ).first()
    if not branch:
        raise HTTPException(404, "Branch not found")
    return value


def _record_query(db: Session, membership, kind: str):
    query = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="hr", record_type=kind
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return query.filter(Record.id == -1)
        from sqlalchemy import or_
        query = query.filter(or_(Record.branch_id.is_(None), Record.branch_id.in_(allowed)))
    return query


def _department(db: Session, membership, department_id: int):
    row = _record_query(db, membership, DEPARTMENT).filter_by(id=department_id).first()
    if not row or not (row.data or {}).get("is_active", True):
        raise HTTPException(404, "Department not found")
    return row


def _is_department_manager(department: Record, user: User) -> bool:
    data = department.data or {}
    ids = data.get("manager_user_ids", [])
    return user.id in ids


def _require_department_manager(department: Record, membership, user: User):
    role = (membership.role or "").lower()
    if role not in OVERSIGHT_ROLES and not (role in MANAGER_ROLES and _is_department_manager(department, user)):
        raise HTTPException(403, "Department manager or organization HR administrator access required")


def _validate_members(db: Session, organization_id: int, user_ids: list[int]):
    ids = sorted(set(user_ids))
    if len(ids) != len(user_ids):
        raise HTTPException(422, "Duplicate employee assignments are not allowed")
    if not ids:
        return
    active = {row[0] for row in db.query(Membership.user_id).join(
        User, User.id == Membership.user_id
    ).filter(
        Membership.organization_id == organization_id,
        Membership.is_active.is_(True), User.is_active.is_(True), Membership.user_id.in_(ids),
    ).all()}
    if active != set(ids):
        raise HTTPException(422, "Every department manager and assignee must be an active organization member")


def _validate_department_managers(db: Session, organization_id: int, user_ids: list[int]):
    _validate_members(db, organization_id, user_ids)
    if not user_ids:
        return
    rows = db.query(Membership.user_id, Membership.role).join(
        User, User.id == Membership.user_id
    ).filter(
        Membership.organization_id == organization_id,
        Membership.is_active.is_(True), User.is_active.is_(True), Membership.user_id.in_(user_ids),
    ).all()
    invalid = [user_id for user_id, role in rows if (role or "").lower() not in MANAGER_ROLES | OVERSIGHT_ROLES]
    if invalid:
        raise HTTPException(422, "Department managers must hold an organization manager or HR management role")


def _view(row: Record) -> dict[str, Any]:
    return {**(row.data or {}), "id": row.id, "branch_id": row.branch_id,
            "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat()}




def _parse_instant(value: str | None):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


@router.get("/my-dashboard")
def employee_dashboard(membership=Depends(active_membership), user: User = Depends(current_user),
                       db: Session = Depends(get_db)):
    tasks = _record_query(db, membership, TASK).order_by(Record.id.desc()).limit(1000).all()
    mine = [row for row in tasks if (row.data or {}).get("assignee_user_id") == user.id]
    now = _now()
    statuses = {status: sum(1 for row in mine if (row.data or {}).get("status") == status)
                for status in ("assigned", "in_progress", "submitted", "approved", "rejected")}
    overdue = 0
    on_time_approved = 0
    for row in mine:
        data = row.data or {}
        due = _parse_instant(data.get("due_at"))
        if due and due < now and data.get("status") not in {"approved", "rejected"}:
            overdue += 1
        reviewed = _parse_instant(data.get("reviewed_at"))
        if data.get("status") == "approved" and due and reviewed and reviewed <= due:
            on_time_approved += 1
    notification_query = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="workflow_engine",
        record_type=NOTIFICATION_TYPE,
    ).order_by(Record.id.desc()).limit(500)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        from sqlalchemy import or_
        notification_query = notification_query.filter(
            or_(Record.branch_id.is_(None), Record.branch_id.in_(allowed))
        )
    notifications = notification_query.all()
    unread = sum(1 for row in notifications
                 if _is_notification_recipient(row.data or {}, user, membership)
                 and user.id not in (row.data or {}).get("read_by_user_ids", []))
    total = len(mine)
    approved = statuses["approved"]
    return {
        "employee_user_id": user.id,
        "summary": {
            "assigned_tasks": total,
            "awaiting_submission": statuses["assigned"] + statuses["in_progress"] + statuses["rejected"],
            "awaiting_review": statuses["submitted"],
            "approved_tasks": approved,
            "overdue_tasks": overdue,
            "completion_rate": round(approved / total * 100, 2) if total else 0.0,
            "on_time_approved_tasks": on_time_approved,
            "unread_notifications": unread,
        },
        "status_counts": statuses,
        "recent_tasks": [_view(row) for row in mine[:10]],
    }


@router.get("/departments")
def list_departments(include_inactive: bool = False, membership=Depends(active_membership),
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = _record_query(db, membership, DEPARTMENT).order_by(Record.id.desc()).limit(500).all()
    role = (membership.role or "").lower()
    if role not in ADMIN_ROLES and role != "hr_manager":
        rows = [row for row in rows if user.id in (row.data or {}).get("manager_user_ids", [])]
    if include_inactive and role not in ADMIN_ROLES:
        raise HTTPException(403, "Only organization HR administrators can view inactive departments")
    return [_view(row) for row in rows if include_inactive or (row.data or {}).get("is_active", True)]


@router.post("/departments", status_code=201)
def create_department(payload: DepartmentIn, membership=Depends(active_membership),
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    if (membership.role or "").lower() not in ADMIN_ROLES:
        raise HTTPException(403, "Organization HR administrator access required to create departments")
    branch_id = _validate_branch(db, membership, payload.branch_id)
    if not payload.manager_user_ids:
        raise HTTPException(422, "Assign at least one department manager before activating the department")
    _validate_department_managers(db, membership.organization_id, payload.manager_user_ids)
    if branch_id:
        manager_rows = db.query(Membership.user_id, Membership.branch_scope).filter(
            Membership.organization_id == membership.organization_id,
            Membership.is_active.is_(True), Membership.user_id.in_(payload.manager_user_ids),
        ).all()
        for manager_id, scope in manager_rows:
            if scope != "*" and branch_id not in {part.strip() for part in (scope or "").split(",") if part.strip()}:
                raise HTTPException(422, f"Department manager {manager_id} is not authorized for this branch")
    rows = _record_query(db, membership, DEPARTMENT).all()
    if any((row.data or {}).get("code", "").lower() == payload.code.lower() for row in rows):
        raise HTTPException(409, "Department code already exists in this organization")
    data = {"name": payload.name.strip(), "code": payload.code.strip().upper(),
            "description": payload.description.strip(), "manager_user_ids": sorted(set(payload.manager_user_ids)),
            "is_active": True, "created_by_user_id": user.id}
    row = Record(organization_id=membership.organization_id, module_key="hr",
                 record_type=DEPARTMENT, data=data, branch_id=branch_id, created_by=user.id)
    db.add(row)
    db.flush()
    _audit(db, user, membership.organization_id, "hr.department.created", DEPARTMENT, row.id, data["code"])
    db.commit()
    db.refresh(row)
    return _view(row)


@router.patch("/departments/{department_id}")
def update_department(department_id: int, payload: DepartmentUpdate,
                      membership=Depends(active_membership), user: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    row = _department(db, membership, department_id)
    _require_department_manager(row, membership, user)
    data = dict(row.data or {})
    changes = payload.model_dump(exclude_unset=True)
    if "manager_user_ids" in changes and changes["manager_user_ids"] is not None:
        if (membership.role or "").lower() not in ADMIN_ROLES:
            raise HTTPException(403, "Only HR administrators can change department managers")
        _validate_department_managers(db, membership.organization_id, changes["manager_user_ids"])
        if row.branch_id:
            manager_rows = db.query(Membership.user_id, Membership.branch_scope).filter(
                Membership.organization_id == membership.organization_id,
                Membership.is_active.is_(True), Membership.user_id.in_(changes["manager_user_ids"]),
            ).all()
            for manager_id, scope in manager_rows:
                if scope != "*" and row.branch_id not in {part.strip() for part in (scope or "").split(",") if part.strip()}:
                    raise HTTPException(422, f"Department manager {manager_id} is not authorized for this branch")
        data["manager_user_ids"] = sorted(set(changes["manager_user_ids"]))
    for key in ("name", "description", "is_active"):
        if key in changes and changes[key] is not None:
            data[key] = changes[key].strip() if isinstance(changes[key], str) else changes[key]
    row.data = data
    _audit(db, user, membership.organization_id, "hr.department.updated", DEPARTMENT, row.id,
           ",".join(sorted(changes)))
    db.commit()
    db.refresh(row)
    return _view(row)


@router.post("/departments/{department_id}/restore")
def restore_department(department_id: int, membership=Depends(active_membership),
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Restore a soft-deactivated department inside the caller's authorized tenant/branch scope."""
    if (membership.role or "").lower() not in ADMIN_ROLES:
        raise HTTPException(403, "Organization HR administrator access required to restore departments")
    row = _record_query(db, membership, DEPARTMENT).filter_by(id=department_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Department not found")
    if row.branch_id and not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Department not found")
    if row.branch_id and not db.query(Branch.id).filter_by(
        id=row.branch_id, organization_id=membership.organization_id, is_active=True
    ).first():
        raise HTTPException(409, "Reactivate the department's branch before restoring this department")
    data = dict(row.data or {})
    if data.get("is_active", True):
        return _view(row)
    data["is_active"] = True
    row.data = data
    _audit(db, user, membership.organization_id, "hr.department.restored", DEPARTMENT, row.id,
           "Restored by authorized organization HR administrator")
    db.commit()
    db.refresh(row)
    return _view(row)


@router.get("/department-tasks")
def list_department_tasks(status: str | None = None, department_id: int | None = None,
                          assigned_to_me: bool = False, membership=Depends(active_membership),
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = _record_query(db, membership, TASK).order_by(Record.id.desc()).limit(1000).all()
    role = (membership.role or "").lower()
    result = []
    for row in rows:
        data = row.data or {}
        if status and data.get("status") != status:
            continue
        if department_id and data.get("department_id") != department_id:
            continue
        department = _department(db, membership, data.get("department_id", 0))
        if assigned_to_me:
            if data.get("assignee_user_id") != user.id:
                continue
        elif role not in OVERSIGHT_ROLES and not _is_department_manager(department, user) and data.get("assignee_user_id") != user.id and data.get("created_by_user_id") != user.id:
            continue
        result.append(_view(row))
    return result


@router.get("/departments/{department_id}/members")
def list_department_members(department_id: int, membership=Depends(active_membership),
                            user: User = Depends(current_user), db: Session = Depends(get_db)):
    department = _department(db, membership, department_id)
    _require_department_manager(department, membership, user)
    rows = db.query(Membership, User).join(User, User.id == Membership.user_id).filter(
        Membership.organization_id == membership.organization_id,
        Membership.is_active.is_(True), User.is_active.is_(True),
    ).order_by(User.full_name, User.email).all()
    result = []
    manager_branches = branch_scope_ids(membership)
    for member, employee in rows:
        employee_branches = {value.strip() for value in (member.branch_scope or "").split(",") if value.strip()}
        if member.branch_scope != "*":
            if department.branch_id and department.branch_id not in employee_branches:
                continue
            if department.branch_id is None and manager_branches is not None and not manager_branches.intersection(employee_branches):
                continue
        result.append({"user_id": employee.id, "full_name": employee.full_name,
                       "email": employee.email, "role": member.role,
                       "branch_scope": member.branch_scope})
    return result


@router.post("/department-tasks", status_code=201)
def create_department_task(payload: TaskIn, membership=Depends(active_membership),
                           user: User = Depends(current_user), db: Session = Depends(get_db)):
    department = _department(db, membership, payload.department_id)
    _require_department_manager(department, membership, user)
    branch_id = _validate_branch(db, membership, payload.branch_id or department.branch_id)
    if department.branch_id and branch_id != department.branch_id:
        raise HTTPException(422, "Tasks for a branch department must remain in that department branch")
    _validate_members(db, membership.organization_id, [payload.assignee_user_id])
    assignee_membership = db.query(Membership).filter_by(
        user_id=payload.assignee_user_id, organization_id=membership.organization_id, is_active=True
    ).first()
    if branch_id is None and assignee_membership.branch_scope != "*":
        raise HTTPException(422, "Organization-wide tasks can only be assigned to unrestricted organization members")
    if branch_id and assignee_membership.branch_scope != "*":
        permitted = {x.strip() for x in (assignee_membership.branch_scope or "").split(",") if x.strip()}
        if branch_id not in permitted:
            raise HTTPException(422, "The assignee is not authorized for the task branch")
    due_at = payload.due_at
    if due_at and due_at.tzinfo is None:
        raise HTTPException(422, "due_at must include a timezone")
    if due_at and due_at <= _now():
        raise HTTPException(422, "due_at must be in the future")
    data = {"department_id": department.id, "title": payload.title.strip(),
            "description": payload.description.strip(), "assignee_user_id": payload.assignee_user_id,
            "assigned_by_user_id": user.id, "created_by_user_id": user.id,
            "due_at": due_at.isoformat() if due_at else None, "priority": payload.priority,
            "status": "assigned", "submissions": [], "review_history": [],
            "created_at": _now().isoformat()}
    row = Record(organization_id=membership.organization_id, module_key="hr",
                 record_type=TASK, data=data, branch_id=branch_id, created_by=user.id)
    db.add(row)
    db.flush()
    _queue_notification(db, organization_id=membership.organization_id, branch_id=branch_id,
        created_by=user.id, notification_type="department_task_assigned",
        title=f"New task assigned: {data['title']}", message=data["description"] or "A new department task is awaiting your attention.",
        recipient_user_ids=[payload.assignee_user_id], instance_id=row.id, module_key="hr")
    _audit(db, user, membership.organization_id, "hr.department_task.assigned", TASK, row.id,
           f"assignee={payload.assignee_user_id};department={department.id}")
    db.commit()
    db.refresh(row)
    return _view(row)


@router.post("/department-tasks/{task_id}/submission")
def submit_department_task(task_id: int, payload: TaskSubmitIn, membership=Depends(active_membership),
                           user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = _record_query(db, membership, TASK).filter_by(id=task_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Task not found")
    data = dict(row.data or {})
    if data.get("assignee_user_id") != user.id:
        raise HTTPException(403, "Only the assigned employee can submit this task")
    if data.get("status") not in {"assigned", "in_progress", "rejected"}:
        raise HTTPException(409, "Task is not accepting a submission")
    evidence = []
    for url in payload.evidence_urls:
        if len(url) > 2048 or not url.startswith("https://"):
            raise HTTPException(422, "Evidence links must be HTTPS URLs")
        evidence.append(url)
    now = _now()
    data.setdefault("submissions", []).append({"submitted_by_user_id": user.id,
        "submission": payload.submission.strip(), "evidence_urls": evidence, "submitted_at": now.isoformat()})
    data["status"] = "submitted"
    row.data = data
    _audit(db, user, membership.organization_id, "hr.department_task.submitted", TASK, row.id)
    department = _department(db, membership, data["department_id"])
    _queue_notification(db, organization_id=membership.organization_id, branch_id=row.branch_id,
        created_by=user.id, notification_type="department_task_submitted",
        title=f"Task submitted: {data['title']}", message="An employee has submitted work for review.",
        recipient_user_ids=department.data.get("manager_user_ids", []), instance_id=row.id, module_key="hr")
    db.commit()
    db.refresh(row)
    return _view(row)


@router.patch("/department-tasks/{task_id}/review")
def review_department_task(task_id: int, payload: TaskReviewIn, membership=Depends(active_membership),
                           user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = _record_query(db, membership, TASK).filter_by(id=task_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Task not found")
    data = dict(row.data or {})
    department = _department(db, membership, data.get("department_id", 0))
    _require_department_manager(department, membership, user)
    if user.id in {data.get("assignee_user_id"), data.get("created_by_user_id")}:
        raise HTTPException(403, "Maker-checker separation prohibits reviewing your own assigned or created task")
    if data.get("status") != "submitted":
        raise HTTPException(409, "Only submitted tasks can be reviewed")
    now = _now()
    data.setdefault("review_history", []).append({"decision": payload.decision,
        "reviewed_by_user_id": user.id, "comment": payload.comment.strip(), "reviewed_at": now.isoformat()})
    data["status"] = "approved" if payload.decision == "approved" else "rejected"
    data["reviewed_at"] = now.isoformat()
    data["reviewed_by_user_id"] = user.id
    row.data = data
    _audit(db, user, membership.organization_id, f"hr.department_task.{payload.decision}", TASK, row.id)
    _queue_notification(db, organization_id=membership.organization_id, branch_id=row.branch_id,
        created_by=user.id, notification_type=f"department_task_{payload.decision}",
        title=f"Task {payload.decision}: {data['title']}", message=payload.comment.strip() or f"Your task was {payload.decision}.",
        recipient_user_ids=[data["assignee_user_id"]], instance_id=row.id, module_key="hr")
    db.commit()
    db.refresh(row)
    return _view(row)


@router.get("/department-performance")
def department_performance(department_id: int | None = None, membership=Depends(active_membership),
                           user: User = Depends(current_user), db: Session = Depends(get_db)):
    departments = _record_query(db, membership, DEPARTMENT).all()
    role = (membership.role or "").lower()
    if role not in OVERSIGHT_ROLES:
        departments = [d for d in departments if _is_department_manager(d, user)]
    if department_id is not None:
        departments = [d for d in departments if d.id == department_id]
    task_rows = _record_query(db, membership, TASK).all()
    output = []
    for department in departments:
        tasks = [r for r in task_rows if (r.data or {}).get("department_id") == department.id]
        total = len(tasks)
        approved = sum(1 for r in tasks if (r.data or {}).get("status") == "approved")
        submitted = sum(1 for r in tasks if (r.data or {}).get("status") == "submitted")
        overdue = sum(1 for r in tasks if (r.data or {}).get("status") not in {"approved", "rejected"} and
                      (r.data or {}).get("due_at") and datetime.fromisoformat(r.data["due_at"]) < _now())
        employee_ids = sorted({(row.data or {}).get("assignee_user_id") for row in tasks
                               if isinstance((row.data or {}).get("assignee_user_id"), int)})
        employee_names = dict(db.query(User.id, User.full_name).filter(User.id.in_(employee_ids)).all()) if employee_ids else {}
        employee_performance = []
        for employee_id in employee_ids:
            employee_tasks = [row for row in tasks if (row.data or {}).get("assignee_user_id") == employee_id]
            employee_approved = sum(1 for row in employee_tasks if (row.data or {}).get("status") == "approved")
            employee_submitted = sum(1 for row in employee_tasks if (row.data or {}).get("status") == "submitted")
            employee_overdue = sum(1 for row in employee_tasks if
                (row.data or {}).get("status") not in {"approved", "rejected"} and
                _parse_instant((row.data or {}).get("due_at")) is not None and
                _parse_instant((row.data or {}).get("due_at")) <= _now())
            employee_performance.append({
                "employee_user_id": employee_id, "employee_name": employee_names.get(employee_id, "Employee"),
                "assigned_tasks": len(employee_tasks), "approved_tasks": employee_approved,
                "submitted_tasks": employee_submitted, "overdue_tasks": employee_overdue,
                "completion_rate": round(employee_approved / len(employee_tasks) * 100, 2) if employee_tasks else 0.0,
            })
        output.append({"department_id": department.id, "department": department.data.get("name"),
            "total_tasks": total, "approved_tasks": approved, "submitted_tasks": submitted,
            "overdue_tasks": overdue, "completion_rate": round(approved / total * 100, 2) if total else 0.0,
            "employee_performance": employee_performance})
    return output
