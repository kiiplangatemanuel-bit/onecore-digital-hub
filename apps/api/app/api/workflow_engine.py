"""Tenant-safe configurable approval workflows backed by the existing records/audit tables.

This first-party engine intentionally reuses the shared database and tenant context:
no parallel database, identity store, or MFA flow is introduced.
"""
from datetime import datetime, timedelta, timezone
from typing import Any
import re

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.authorization import branch_scope_ids, can_access_branch, require_permission
from app.core.database import get_db
from app.core.identity_models import IdentityEmailDelivery
from app.core.models import AuditEvent, Branch, Membership, Record, User, WorkflowNotificationDelivery
from app.core.security import current_user, set_verified_user_context
from app.core.tenancy import active_membership
from app.services.workflow_notifications import _channel_ready, queue_workflow_notifications

router = APIRouter(prefix="/api/v1/workflows", tags=["workflow-engine"])
DEFINITION_TYPE = "workflow.definition"
INSTANCE_TYPE = "workflow.instance"
NOTIFICATION_TYPE = "workflow.notification"
TERMINAL = {"approved", "rejected", "cancelled"}


def validate_definition(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize and validate a sequential approval chain."""
    if not isinstance(payload, dict):
        raise HTTPException(422, "Workflow definition must be an object")
    raw_name = payload.get("name", "")
    if not isinstance(raw_name, str):
        raise HTTPException(422, "Workflow name must be a string")
    name = raw_name.strip()
    steps = payload.get("steps")
    if not name or len(name) > 120:
        raise HTTPException(422, "A workflow name (1-120 characters) is required")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 20:
        raise HTTPException(422, "A workflow must contain between 1 and 20 approval steps")
    normalized = []
    step_keys = set()
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise HTTPException(422, f"Step {index + 1} must be an object")
        raw_step_name = step.get("name", "")
        raw_step_key = step.get("key")
        raw_role = step.get("assignee_role", "")
        if raw_role is None:
            raw_role = ""
        if not isinstance(raw_step_name, str):
            raise HTTPException(422, f"Step {index + 1} name must be a string")
        if raw_step_key is not None and not isinstance(raw_step_key, str):
            raise HTTPException(422, f"Step {index + 1} key must be a string")
        if not isinstance(raw_role, str):
            raise HTTPException(422, f"Step {index + 1} assignee_role must be a string")
        step_name = raw_step_name.strip()
        step_key = (raw_step_key or f"step-{index + 1}").strip().lower()
        users = step.get("assignee_user_ids", [])
        role = raw_role.strip().lower()
        if not step_name or len(step_name) > 100:
            raise HTTPException(422, f"Step {index + 1} requires a name")
        if not step_key or len(step_key) > 64 or not all(ch.isalnum() or ch in "-_" for ch in step_key):
            raise HTTPException(422, f"Step {index + 1} has an invalid stable key")
        if step_key in step_keys:
            raise HTTPException(422, f"Duplicate workflow step key: {step_key}")
        step_keys.add(step_key)
        if not isinstance(users, list) or any(type(uid) is not int or uid <= 0 for uid in users):
            raise HTTPException(422, f"Step {index + 1} has invalid assignee_user_ids")
        if not users and not role:
            raise HTTPException(422, f"Step {index + 1} requires a user or role assignee")
        if len(users) != len(set(users)):
            raise HTTPException(422, f"Step {index + 1} contains duplicate assignees")
        raw_approval_mode = step.get("approval_mode", "any")
        if not isinstance(raw_approval_mode, str):
            raise HTTPException(422, f"Step {index + 1} approval_mode must be a string")
        approval_mode = raw_approval_mode.strip().lower()
        if approval_mode not in {"all", "any", "quorum"}:
            raise HTTPException(422, f"Step {index + 1} approval_mode must be all, any or quorum")
        supplied_quorum = step.get("quorum", step.get("required_approvals"))
        if approval_mode == "any":
            required_approvals = 1
        elif approval_mode == "all":
            if role or len(users) < 2:
                raise HTTPException(422, f"Step {index + 1} all-approval mode requires at least two explicit user assignees and no role assignee")
            required_approvals = len(users)
        else:
            if role or len(users) < 2:
                raise HTTPException(422, f"Step {index + 1} quorum mode requires at least two explicit user assignees and no role assignee")
            if type(supplied_quorum) is not int or not 2 <= supplied_quorum <= len(users):
                raise HTTPException(422, f"Step {index + 1} quorum must be between 2 and the number of assignees")
            required_approvals = supplied_quorum
        quorum = required_approvals
        sla_hours = step.get("sla_hours", 72)
        if type(sla_hours) is not int or not 1 <= sla_hours <= 8760:
            raise HTTPException(422, f"Step {index + 1} sla_hours must be between 1 and 8760")
        raw_escalation_role = step.get("escalation_role", "org_admin")
        if not isinstance(raw_escalation_role, str):
            raise HTTPException(422, f"Step {index + 1} escalation_role must be a string")
        escalation_role = raw_escalation_role.strip().lower()
        if not escalation_role or len(escalation_role) > 64:
            raise HTTPException(422, f"Step {index + 1} has an invalid escalation_role")
        normalized.append({
            "key": step_key, "name": step_name, "assignee_user_ids": users,
            "assignee_role": role or None, "escalation_role": escalation_role,
            "sla_hours": sla_hours, "approval_mode": approval_mode,
            "quorum": quorum, "required_approvals": required_approvals,
        })
    modules = payload.get("module_keys", [])
    if not isinstance(modules, list) or any(not isinstance(x, str) or not x.strip() for x in modules):
        raise HTTPException(422, "module_keys must be a list of non-empty module keys")
    maker_checker = payload.get("maker_checker", True)
    if type(maker_checker) is not bool:
        raise HTTPException(422, "maker_checker must be a boolean")
    description = payload.get("description", "")
    if description is None:
        description = ""
    if not isinstance(description, str):
        raise HTTPException(422, "Workflow description must be a string")
    return {
        "name": name, "description": description[:1000],
        "module_keys": sorted(set(x.strip() for x in modules)),
        "maker_checker": maker_checker,
        "steps": normalized, "version": 1, "versions": [], "status": "active",
    }


def _apply_step_decision(data: dict[str, Any], step_index: int, user_id: int,
                         decision: str, comment: str, now: datetime) -> bool:
    """Record one approval and return whether the workflow advanced or terminated."""
    steps = data.get("steps") or []
    if not isinstance(step_index, int) or not 0 <= step_index < len(steps):
        raise HTTPException(409, "Workflow has no active approval step")
    step = steps[step_index]
    history = data.setdefault("history", [])
    entry = {"step": step_index, "step_name": step["name"], "decision": decision,
             "actor_user_id": user_id, "comment": comment, "at": now.isoformat()}
    if decision == "reject":
        history.append(entry)
        data["status"] = "rejected"
        data["completed_at"] = now.isoformat()
        return True
    mode = step.get("approval_mode", "any")
    if mode == "any":
        history.append(entry)
    else:
        approval_map = data.setdefault("step_approvals", {})
        approvals = list(approval_map.get(str(step_index), []))
        if user_id in approvals:
            raise HTTPException(409, "You have already approved this step")
        approvals.append(user_id)
        approval_map[str(step_index)] = approvals
        threshold = int(step.get("required_approvals") or len(step.get("assignee_user_ids") or []))
        entry["approval_count"] = len(approvals)
        entry["required_approvals"] = threshold
        history.append(entry)
        if len(approvals) < threshold:
            return False
    if step_index + 1 == len(steps):
        data["status"] = "approved"
        data["completed_at"] = now.isoformat()
    else:
        next_index = step_index + 1
        next_step = steps[next_index]
        data.update({
            "current_step": next_index, "assignee_user_ids": next_step["assignee_user_ids"],
            "assignee_role": next_step["assignee_role"],
            "due_at": (now + timedelta(hours=next_step["sla_hours"])).isoformat(),
            "escalation_sent_at": None, "escalation_count": 0,
            "escalation_notification_id": None,
        })
    return True



def _audit(db: Session, user: User, org_id: int, action: str, resource_id: int, detail: str = ""):
    db.add(AuditEvent(actor_user_id=user.id, organization_id=org_id, action=action,
                      resource_type="workflow", resource_id=str(resource_id), detail=detail[:1000]))


def _visible_query(db: Session, membership, record_type: str, include_org_wide: bool = False):
    query = db.query(Record).filter_by(
        organization_id=membership.organization_id,
        module_key="workflow_engine", record_type=record_type,
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return query.filter(Record.id == -1)
        if include_org_wide:
            from sqlalchemy import or_
            query = query.filter(or_(Record.branch_id.is_(None), Record.branch_id.in_(allowed)))
        else:
            query = query.filter(Record.branch_id.in_(allowed))
    return query


def _validated_branch_id(db: Session, membership, branch_id: Any, *, required_for_scoped: bool = True):
    allowed = branch_scope_ids(membership)
    if branch_id is None:
        if required_for_scoped and allowed is not None:
            raise HTTPException(422, "A branch_id is required for branch-scoped workflows")
        return None
    branch_id = str(branch_id).strip()
    if not branch_id or not can_access_branch(membership, branch_id):
        raise HTTPException(404, "Branch not found")
    exists = db.query(Branch.id).filter(
        Branch.id == branch_id, Branch.organization_id == membership.organization_id
    ).first()
    if not exists:
        raise HTTPException(404, "Branch not found")
    return branch_id



def _queue_notification(db: Session, *, organization_id: int, branch_id: str | None,
                        created_by: int, notification_type: str, title: str, message: str,
                        recipient_user_ids: list[int] | None = None,
                        recipient_role: str | None = None, instance_id: int | None = None,
                        module_key: str = "workflow_engine"):
    data = {
        "notification_type": notification_type,
        "instance_id": instance_id,
        "title": title[:200],
        "message": message[:1000],
        "module_key": module_key,
        "recipient_user_ids": sorted(set(recipient_user_ids or [])),
        "recipient_role": recipient_role.lower() if recipient_role else None,
        "read_by_user_ids": [],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    db.add(Record(
        organization_id=organization_id, module_key="workflow_engine",
        record_type=NOTIFICATION_TYPE, data=data,
        branch_id=branch_id, created_by=created_by,
    ))


def _is_notification_recipient(data: dict[str, Any], user: User, membership) -> bool:
    return user.id in data.get("recipient_user_ids", []) or (
        data.get("recipient_role") and membership.role.lower() == data["recipient_role"]
    )


def _view(row: Record):
    return {**(row.data or {}), "id": row.id, "branch_id": row.branch_id,
            "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat()}


def _assignee(step: dict[str, Any], user: User, membership) -> bool:
    eligible = step.get("eligible_user_ids")
    if isinstance(eligible, list):
        return user.id in eligible
    return user.id in step.get("assignee_user_ids", []) or (
        step.get("assignee_role") and membership.role.lower() == step["assignee_role"]
    )


def _resolve_step_assignees(db: Session, organization_id: int, branch_id: str | None,
                            step: dict[str, Any]) -> dict[str, Any]:
    """Freeze the active, branch-authorized approver set when an instance starts."""
    explicit_ids = set(step.get("assignee_user_ids", []))
    # Membership activity alone is insufficient: a disabled user must not
    # remain eligible to approve merely because an administrator forgot to
    # deactivate the corresponding membership row.
    query = db.query(Membership).join(User, User.id == Membership.user_id).filter(
        Membership.organization_id == organization_id,
        Membership.is_active.is_(True),
        User.is_active.is_(True),
    )
    if explicit_ids:
        explicit_rows = query.filter(Membership.user_id.in_(sorted(explicit_ids))).all()
        valid_explicit = set()
        for member in explicit_rows:
            allowed = branch_scope_ids(member)
            if allowed is None or (branch_id is not None and branch_id in allowed):
                valid_explicit.add(member.user_id)
        if valid_explicit != explicit_ids:
            raise HTTPException(422, "Every explicit approver must be active and authorized for this workflow branch")
    eligible_ids = set(explicit_ids)
    role = step.get("assignee_role")
    if role:
        role_rows = query.filter(Membership.role == role).all()
        for member in role_rows:
            allowed = branch_scope_ids(member)
            if allowed is None or (branch_id is not None and branch_id in allowed):
                eligible_ids.add(member.user_id)
    if not eligible_ids:
        raise HTTPException(422, f"No active branch-authorized approvers are available for step {step.get('name', 'Approval')}")
    mode = step.get("approval_mode", "any")
    quorum = int(step.get("required_approvals", step.get("quorum", 1)))
    if mode == "quorum" and quorum > len(eligible_ids):
        raise HTTPException(422, f"Step {step.get('name', 'Approval')} quorum exceeds its eligible approver count")
    return {
        **step,
        "eligible_user_ids": sorted(eligible_ids),
        "decisions": {},
    }


def _record_parallel_decision(step: dict[str, Any], user_id: int, decision: str) -> str:
    """Record one approver's decision and return pending/approved/rejected.

    Treat the persisted workflow step as untrusted state: old or manually
    corrupted JSON must never turn an unassigned user into an approver or
    silently weaken an all/quorum threshold.
    """
    if decision not in {"approve", "reject"}:
        raise HTTPException(422, "decision must be approve or reject")
    eligible = step.get("eligible_user_ids")
    if eligible is None:
        eligible = step.get("assignee_user_ids", [])
    if (
        not isinstance(eligible, list)
        or not eligible
        or any(type(uid) is not int or uid <= 0 for uid in eligible)
        or len(eligible) != len(set(eligible))
    ):
        raise HTTPException(409, "Workflow approval step has an invalid approver set")
    if user_id not in eligible:
        raise HTTPException(403, "You are not assigned to this approval step")

    mode = step.get("approval_mode", "any")
    if mode not in {"all", "any", "quorum"}:
        raise HTTPException(409, "Workflow approval step has an invalid approval mode")
    total = len(eligible)
    if mode == "all":
        required = total
    elif mode == "any":
        required = 1
    else:
        required = step.get("required_approvals", step.get("quorum"))
        if type(required) is not int or not 1 <= required <= total:
            raise HTTPException(409, "Workflow approval step has an invalid quorum threshold")

    raw_decisions = step.get("decisions") or {}
    if not isinstance(raw_decisions, dict):
        raise HTTPException(409, "Workflow approval step has invalid decision state")
    decisions = dict(raw_decisions)
    eligible_keys = {str(uid) for uid in eligible}
    if any(key not in eligible_keys or value not in {"approve", "reject"} for key, value in decisions.items()):
        raise HTTPException(409, "Workflow approval step contains an invalid prior decision")
    key = str(user_id)
    if key in decisions:
        raise HTTPException(409, "You have already submitted a decision for this approval step")
    decisions[key] = decision
    step["decisions"] = decisions

    approved = sum(value == "approve" for value in decisions.values())
    rejected = sum(value == "reject" for value in decisions.values())
    remaining = total - approved - rejected
    if approved >= required:
        return "approved"
    if mode == "all" and rejected:
        return "rejected"
    if mode == "any" and remaining == 0:
        return "rejected"
    if mode == "quorum" and approved + remaining < required:
        return "rejected"
    return "pending"


def _definition_snapshot(data: dict[str, Any]) -> dict[str, Any]:
    return {
        key: data.get(key)
        for key in ("version", "name", "description", "module_keys", "maker_checker", "steps", "status")
    }


def _workflow_approver_options(rows, branch_id: str | None):
    """Expose only active same-tenant members eligible for the selected workflow branch."""
    options = []
    for member, user in rows:
        if not member.is_active or not user.is_active:
            continue
        allowed = branch_scope_ids(member)
        if allowed is None or (branch_id is not None and branch_id in allowed):
            options.append({
                "user_id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "role": member.role,
            })
    return options


@router.get("/approvers")
def list_workflow_approvers(
    branch_id: str | None = Query(default=None, min_length=1, max_length=36),
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """List active approvers visible to this workflow manager for one authorized branch."""
    require_permission(membership, "manage")
    validated_branch_id = _validated_branch_id(db, membership, branch_id)
    rows = db.query(Membership, User).join(
        User, User.id == Membership.user_id
    ).filter(
        Membership.organization_id == membership.organization_id,
        Membership.is_active.is_(True),
        User.is_active.is_(True),
    ).order_by(User.full_name, User.email).all()
    return _workflow_approver_options(rows, validated_branch_id)


@router.get("/definitions")
def list_definitions(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    rows = _visible_query(db, membership, DEFINITION_TYPE, include_org_wide=True).order_by(Record.id.desc()).limit(200).all()
    return [_view(row) for row in rows]


@router.post("/definitions", status_code=201)
def create_definition(payload: dict[str, Any] = Body(...),
                      membership=Depends(active_membership), user: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    data = validate_definition(payload)
    assigned_ids = sorted({uid for step in data["steps"] for uid in step["assignee_user_ids"]})
    if assigned_ids:
        active_ids = {
            row[0] for row in db.query(Membership.user_id).filter(
                Membership.organization_id == membership.organization_id,
                Membership.is_active.is_(True), Membership.user_id.in_(assigned_ids),
            ).all()
        }
        if active_ids != set(assigned_ids):
            raise HTTPException(422, "Every workflow assignee must be an active member of this organization")
    # Branch-scoped administrators must not create organization-wide definitions.
    # Only an unrestricted membership may omit branch_id.
    branch_id = _validated_branch_id(db, membership, payload.get("branch_id"))
    row = Record(organization_id=membership.organization_id, module_key="workflow_engine",
                 record_type=DEFINITION_TYPE, data=data,
                 branch_id=branch_id, created_by=user.id)
    db.add(row)
    db.flush()
    _audit(db, user, membership.organization_id, "workflow.definition.created", row.id, data["name"])
    db.commit()
    db.refresh(row)
    return _view(row)


@router.put("/definitions/{definition_id}")
def update_definition(
    definition_id: int, payload: dict[str, Any] = Body(...),
    membership=Depends(active_membership), user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_permission(membership, "manage")
    row = _visible_query(db, membership, DEFINITION_TYPE, include_org_wide=True).filter_by(
        id=definition_id
    ).with_for_update().first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Workflow definition not found")
    existing = dict(row.data or {})
    updated = validate_definition(payload)
    assigned_ids = sorted({uid for step in updated["steps"] for uid in step["assignee_user_ids"]})
    if assigned_ids:
        active_ids = {
            result[0] for result in db.query(Membership.user_id).filter(
                Membership.organization_id == membership.organization_id,
                Membership.is_active.is_(True), Membership.user_id.in_(assigned_ids),
            ).all()
        }
        if active_ids != set(assigned_ids):
            raise HTTPException(422, "Every workflow assignee must be an active member of this organization")
    updated["version"] = int(existing.get("version", 1)) + 1
    updated["versions"] = list(existing.get("versions") or []) + [_definition_snapshot(existing)]
    updated["status"] = str(payload.get("status", existing.get("status", "active"))).lower()
    if updated["status"] not in {"active", "inactive"}:
        raise HTTPException(422, "Workflow definition status must be active or inactive")
    row.data = updated
    _audit(db, user, membership.organization_id, "workflow.definition.version_created", row.id,
           f"from={existing.get('version', 1)};to={updated['version']}")
    db.commit()
    db.refresh(row)
    return _view(row)


@router.post("/instances/{instance_id}/migrate")
def migrate_workflow_instance(
    instance_id: int, payload: dict[str, Any] = Body(...),
    membership=Depends(active_membership), user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_permission(membership, "manage")
    row = _visible_query(db, membership, INSTANCE_TYPE).filter_by(
        id=instance_id
    ).with_for_update().first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Workflow instance not found")
    data = dict(row.data or {})
    if data.get("status") != "pending":
        raise HTTPException(409, "Only pending workflow instances can be migrated")
    definition = _visible_query(db, membership, DEFINITION_TYPE, include_org_wide=True).filter_by(
        id=data.get("definition_id")
    ).first()
    if not definition or (definition.branch_id is not None and definition.branch_id != row.branch_id):
        raise HTTPException(404, "Workflow definition not found")
    target = dict(definition.data or {})
    if target.get("module_keys") and data.get("module_key") not in target["module_keys"]:
        raise HTTPException(409, "The target workflow version is not enabled for this module")
    target_version = payload.get("target_version", target.get("version"))
    if target_version != target.get("version"):
        raise HTTPException(422, "Only the current published workflow definition version can be a migration target")
    source_version = int(data.get("definition_version", 1))
    if source_version >= int(target.get("version", 1)):
        raise HTTPException(409, "Workflow instance is already on the current definition version")
    step_mapping = payload.get("step_mapping")
    if not isinstance(step_mapping, dict):
        raise HTTPException(422, "step_mapping must explicitly map the active source step key to a target step key")
    old_steps = data.get("steps") or []
    old_index = data.get("current_step", 0)
    if not isinstance(old_index, int) or not 0 <= old_index < len(old_steps):
        raise HTTPException(409, "Workflow instance has no valid active step")
    old_key = str(old_steps[old_index].get("key") or f"step-{old_index + 1}")
    target_key = step_mapping.get(old_key)
    new_steps = target.get("steps") or []
    new_index = next((i for i, step in enumerate(new_steps) if step.get("key") == target_key), None)
    if new_index is None:
        raise HTTPException(422, "The active source step must map to an existing target-version step key")
    resolved_steps = []
    for index, step in enumerate(new_steps):
        if index < new_index:
            # Completed steps remain as historical definition structure; they
            # do not need currently active assignees to migrate a pending task.
            resolved_steps.append({**step, "eligible_user_ids": [], "decisions": {}})
        else:
            resolved_steps.append(
                _resolve_step_assignees(db, membership.organization_id, row.branch_id, step)
            )
    now = datetime.now(timezone.utc)
    active_step = resolved_steps[new_index]
    data.setdefault("history", []).append({
        "event": "version_migrated", "from_version": source_version,
        "to_version": target["version"], "from_step_key": old_key,
        "to_step_key": target_key, "actor_user_id": user.id, "at": now.isoformat(),
    })
    data.update({
        "definition_version": target["version"], "steps": resolved_steps,
        "current_step": new_index, "maker_checker": target.get("maker_checker", True),
        "eligible_user_ids": active_step["eligible_user_ids"],
        "assignee_user_ids": active_step["eligible_user_ids"],
        "assignee_role": None, "due_at": (now + timedelta(hours=active_step["sla_hours"])).isoformat(),
        "escalation_sent_at": None, "escalation_notification_id": None,
        "escalation_count": 0,
    })
    row.data = data
    _audit(db, user, membership.organization_id, "workflow.instance.version_migrated", row.id,
           f"from={source_version};to={target['version']};step={old_key}->{target_key}")
    _queue_notification(
        db, organization_id=membership.organization_id, branch_id=row.branch_id,
        created_by=user.id, notification_type="workflow_assignment",
        title=f"Approval reassigned: {data['title']}",
        message=f"This pending approval was migrated to workflow version {target['version']}.",
        recipient_user_ids=active_step["eligible_user_ids"], instance_id=row.id,
        module_key=data.get("module_key", "workflow_engine"),
    )
    queue_workflow_notifications(db, organization_id=membership.organization_id,
                                 workflow_row=row, kind="workflow_assignment")
    set_verified_user_context(db, user.id)
    db.commit()
    db.refresh(row)
    return _view(row)


@router.post("/instances", status_code=201)
def start_workflow(payload: dict[str, Any] = Body(...),
                   membership=Depends(active_membership), user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    module_key = str(payload.get("module_key", "")).strip()
    if module_key == "document_center" and (membership.role or "").lower() in {"hr_admin", "hr_manager"}:
        require_permission(membership, "update")
    else:
        require_permission(membership, "create")
    definition_id = payload.get("definition_id")
    if not isinstance(definition_id, int) or definition_id <= 0:
        raise HTTPException(422, "definition_id is required")
    definition = _visible_query(db, membership, DEFINITION_TYPE, include_org_wide=True).filter_by(id=definition_id).first()
    if not definition or definition.data.get("status") != "active":
        raise HTTPException(404, "Workflow definition not found")
    if definition.data.get("module_keys") and module_key not in definition.data["module_keys"]:
        raise HTTPException(403, "Workflow is not enabled for this module")
    branch_id = _validated_branch_id(db, membership, payload.get("branch_id"))
    if definition.branch_id is not None and definition.branch_id != branch_id:
        raise HTTPException(404, "Workflow definition not found for this branch")
    title = str(payload.get("title", "")).strip()
    if not title or len(title) > 180:
        raise HTTPException(422, "A title (1-180 characters) is required")
    now = datetime.now(timezone.utc)
    resolved_steps = [
        _resolve_step_assignees(db, membership.organization_id, branch_id, step)
        for step in definition.data["steps"]
    ]
    first_step = resolved_steps[0]
    data = {
        "definition_id": definition.id, "definition_version": definition.data["version"],
        "module_key": module_key, "resource_type": str(payload.get("resource_type", ""))[:100],
        "resource_id": str(payload.get("resource_id", ""))[:100], "title": title,
        "description": str(payload.get("description", ""))[:2000],
        "maker_user_id": user.id, "status": "pending", "current_step": 0,
        "steps": resolved_steps, "maker_checker": definition.data["maker_checker"],
        "history": [], "created_at": now.isoformat(),
        "due_at": (now + timedelta(hours=first_step["sla_hours"])).isoformat(),
        "assignee_user_ids": first_step["eligible_user_ids"],
        "eligible_user_ids": first_step["eligible_user_ids"], "assignee_role": None,
        "escalation_sent_at": None, "escalation_count": 0,
    }
    row = Record(organization_id=membership.organization_id, module_key="workflow_engine",
                 record_type=INSTANCE_TYPE, data=data,
                 branch_id=branch_id, created_by=user.id)
    db.add(row)
    db.flush()
    _audit(db, user, membership.organization_id, "workflow.instance.started", row.id, title)
    _queue_notification(
        db, organization_id=membership.organization_id, branch_id=branch_id,
        created_by=user.id, notification_type="workflow_assignment",
        title=f"Approval assigned: {title}",
        message=f"A new approval request is awaiting your review: {title}",
        recipient_user_ids=first_step["assignee_user_ids"],
        recipient_role=first_step["assignee_role"], instance_id=row.id, module_key=module_key,
    )
    queue_workflow_notifications(
        db,
        organization_id=membership.organization_id,
        workflow_row=row,
        kind="workflow_assignment",
    )
    set_verified_user_context(db, user.id)
    db.commit()
    db.refresh(row)
    return _view(row)


@router.get("/tasks")
def list_my_tasks(status: str = Query(default="pending", max_length=30),
                  membership=Depends(active_membership), user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    require_permission(membership, "read")
    rows = _visible_query(db, membership, INSTANCE_TYPE).order_by(Record.id.desc()).limit(500).all()
    result = []
    for row in rows:
        data = row.data or {}
        if data.get("status") != status:
            continue
        eligible_ids = data.get("eligible_user_ids", data.get("assignee_user_ids", []))
        if user.id in eligible_ids or (
            not data.get("eligible_user_ids")
            and data.get("assignee_role") and membership.role.lower() == data["assignee_role"]
        ):
            result.append(_view(row))
    return result


@router.get("/instances/{instance_id}")
def get_workflow(instance_id: int, membership=Depends(active_membership),
                 db: Session = Depends(get_db)):
    require_permission(membership, "read")
    row = _visible_query(db, membership, INSTANCE_TYPE).filter_by(id=instance_id).first()
    if not row:
        raise HTTPException(404, "Workflow instance not found")
    return _view(row)



def _assert_maker_checker_separation(data: dict[str, Any], actor_user_id: int) -> None:
    """Reject a workflow decision by its maker when independent approval is required."""
    if data.get("maker_checker") and data.get("maker_user_id") == actor_user_id:
        raise HTTPException(403, "Maker/checker policy prohibits approving your own submission")


@router.post("/instances/{instance_id}/decision")
def decide_workflow(instance_id: int, payload: dict[str, Any] = Body(...),
                    membership=Depends(active_membership), user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    require_permission(membership, "update")
    row = _visible_query(db, membership, INSTANCE_TYPE).filter_by(id=instance_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Workflow instance not found")
    data = dict(row.data or {})
    if data.get("status") != "pending":
        raise HTTPException(409, "Workflow is no longer awaiting a decision")
    step_index = data.get("current_step", 0)
    steps = data.get("steps", [])
    if step_index >= len(steps):
        raise HTTPException(409, "Workflow has no active approval step")
    step = steps[step_index]
    if not _assignee(step, user, membership):
        raise HTTPException(403, "You are not assigned to this approval step")
    _assert_maker_checker_separation(data, user.id)
    decision = str(payload.get("decision", "")).lower()
    if decision not in {"approve", "reject"}:
        raise HTTPException(422, "decision must be approve or reject")
    comment = str(payload.get("comment", ""))[:1000]
    now = datetime.now(timezone.utc)
    outcome = _record_parallel_decision(step, user.id, decision)
    data.setdefault("history", []).append({
        "step": step_index, "step_key": step.get("key", f"step-{step_index + 1}"),
        "step_name": step["name"], "decision": decision,
        "actor_user_id": user.id, "comment": comment, "at": now.isoformat(),
        "approval_mode": step.get("approval_mode", "all"),
    })
    step_satisfied = outcome == "approved"
    step_rejected = outcome == "rejected"
    if step_rejected:
        data["status"] = "rejected"
        data["completed_at"] = now.isoformat()
    elif step_satisfied and step_index + 1 == len(steps):
        data["status"] = "approved"
        data["completed_at"] = now.isoformat()
    elif step_satisfied:
        next_index = step_index + 1
        next_step = steps[next_index]
        data.update({
            "current_step": next_index,
            "assignee_user_ids": next_step["eligible_user_ids"],
            "eligible_user_ids": next_step["eligible_user_ids"],
            "assignee_role": None,
            "due_at": (now + timedelta(hours=next_step["sla_hours"])).isoformat(),
            "escalation_sent_at": None, "escalation_count": 0,
            "escalation_notification_id": None,
        })
    row.data = data
    _audit(db, user, membership.organization_id, f"workflow.{decision}", row.id,
           f"step={step_index}; actor={user.id}")
    if data["status"] == "pending" and step_satisfied:
        next_step = steps[data["current_step"]]
        _queue_notification(
            db, organization_id=membership.organization_id, branch_id=row.branch_id,
            created_by=user.id, notification_type="workflow_assignment",
            title=f"Approval assigned: {data['title']}",
            message=f"The request is ready for the next approval step: {next_step['name']}",
            recipient_user_ids=next_step["eligible_user_ids"],
            instance_id=row.id, module_key=data.get("module_key", "workflow_engine"),
        )
    elif data["status"] == "pending":
        # The remaining parallel approvers are still being consulted; no duplicate
        # assignment fan-out is created for every individual vote.
        pass
    else:
        _queue_notification(
            db, organization_id=membership.organization_id, branch_id=row.branch_id,
            created_by=user.id, notification_type=f"workflow_{decision}",
            title=f"Approval {data['status']}: {data['title']}",
            message=f"Your approval request has been {data['status']}.",
            recipient_user_ids=[data["maker_user_id"]], instance_id=row.id,
            module_key=data.get("module_key", "workflow_engine"),
        )
    if data["status"] == "pending" and step_satisfied and data.get("current_step") != step_index:
        queue_workflow_notifications(
            db,
            organization_id=membership.organization_id,
            workflow_row=row,
            kind="workflow_assignment",
        )
        set_verified_user_context(db, user.id)
    db.commit()
    db.refresh(row)
    return _view(row)


@router.get("/escalations/due")
def due_escalations(membership=Depends(active_membership), db: Session = Depends(get_db)):
    """Return overdue pending tasks for an authorized manager to triage."""
    require_permission(membership, "manage")
    now = datetime.now(timezone.utc)
    rows = _visible_query(db, membership, INSTANCE_TYPE).filter(
        Record.data["status"].as_string() == "pending"
    ).order_by(Record.id.asc()).limit(500).all()
    due = []
    for row in rows:
        try:
            due_at = datetime.fromisoformat(row.data["due_at"])
        except (KeyError, TypeError, ValueError):
            continue
        if due_at <= now:
            due.append(_view(row))
    return due



@router.get("/notifications/dead-letter")
def list_dead_letter_deliveries(
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """List sanitized dead-letter metadata within the active tenant/branch scope."""
    require_permission(membership, "manage")
    query = db.query(WorkflowNotificationDelivery).filter_by(
        organization_id=membership.organization_id, status="dead_letter",
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return []
        query = query.filter(WorkflowNotificationDelivery.branch_id.in_(allowed))
    rows = query.order_by(WorkflowNotificationDelivery.dead_letter_at.desc()).limit(200).all()
    return [{
        "id": row.id, "branch_id": row.branch_id, "channel": row.channel,
        "recipient_user_id": row.recipient_user_id, "attempts": row.attempts,
        "dead_letter_at": row.dead_letter_at.isoformat() if row.dead_letter_at else None,
        "last_error": row.last_error, "provider_message_id": row.provider_message_id,
        "provider_status": row.provider_status,
    } for row in rows]


@router.post("/notifications/dead-letter/{delivery_id}/retry")
def retry_dead_letter_delivery(
    delivery_id: int,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Explicitly requeue one dead-letter item; repeated retries cannot duplicate it."""
    require_permission(membership, "manage")
    row = db.query(WorkflowNotificationDelivery).filter_by(
        id=delivery_id, organization_id=membership.organization_id,
        status="dead_letter",
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Dead-letter delivery not found")
    allowed = branch_scope_ids(membership)
    if allowed is not None and (not allowed or row.branch_id not in allowed):
        raise HTTPException(404, "Dead-letter delivery not found")
    now = datetime.now(timezone.utc)
    row.status = "pending"
    row.attempts = 0
    row.next_attempt_at = now
    row.dead_letter_at = None
    row.last_error = "manual_replay_requested"
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=membership.organization_id,
        action="notification.dead_letter_requeued",
        resource_type="workflow_notification_delivery", resource_id=str(row.id),
        detail=f"channel={row.channel};branch_id={row.branch_id or ''}",
    ))
    db.commit()
    return {"id": row.id, "status": row.status, "next_attempt_at": row.next_attempt_at.isoformat()}


@router.get("/notifications")
def list_workflow_notifications(
    membership=Depends(active_membership), user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_permission(membership, "read")
    rows = _visible_query(db, membership, NOTIFICATION_TYPE).order_by(
        Record.id.desc()
    ).limit(200).all()
    result = []
    for row in rows:
        data = row.data or {}
        if _is_notification_recipient(data, user, membership):
            item = _view(row)
            item["is_read"] = user.id in data.get("read_by_user_ids", [])
            result.append(item)
    return result


@router.post("/notifications/{notification_id}/read")
def mark_workflow_notification_read(
    notification_id: int, membership=Depends(active_membership),
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    require_permission(membership, "update")
    row = _visible_query(db, membership, NOTIFICATION_TYPE).filter_by(
        id=notification_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Workflow notification not found")
    data = dict(row.data or {})
    if not _is_notification_recipient(data, user, membership):
        raise HTTPException(403, "You are not a recipient of this notification")
    read_by = list(data.get("read_by_user_ids", []))
    if user.id not in read_by:
        read_by.append(user.id)
    data["read_by_user_ids"] = read_by
    data["last_read_at"] = datetime.now(timezone.utc).isoformat()
    row.data = data
    db.commit()
    db.refresh(row)
    item = _view(row)
    item["is_read"] = True
    return item


@router.get("/notifications/preferences")
def get_notification_preferences(membership=Depends(active_membership)):
    """Return channel choices for the signed-in user's current organization membership."""
    preferences = membership.notification_preferences or {}
    return {
        "email": bool(preferences.get("email", True)),
        "sms": bool(preferences.get("sms", False)),
        "whatsapp": bool(preferences.get("whatsapp", False)),
        "sms_available": _channel_ready("sms"),
        "whatsapp_available": _channel_ready("whatsapp"),
    }


@router.put("/notifications/preferences")
def update_notification_preferences(
    payload: dict[str, Any] = Body(...),
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Allow users to opt in/out of optional SMS and WhatsApp workflow messages."""
    allowed = {"email", "sms", "whatsapp"}
    if set(payload) - allowed or any(type(value) is not bool for value in payload.values()):
        raise HTTPException(422, "Notification preferences accept boolean email, sms and whatsapp fields only")
    for channel in ("sms", "whatsapp"):
        if payload.get(channel) is True:
            if not re.fullmatch(r"^\+[1-9][0-9]{7,14}$", str(user.phone or "").strip()):
                raise HTTPException(422, "Set your phone number in E.164 format before enabling SMS or WhatsApp")
            if not _channel_ready(channel):
                raise HTTPException(409, f"{channel.upper()} delivery is not configured for this organization yet")
    current = membership.notification_preferences or {}
    updated = {
        "email": bool(current.get("email", True)),
        "sms": bool(current.get("sms", False)),
        "whatsapp": bool(current.get("whatsapp", False)),
    }
    updated.update(payload)
    membership.notification_preferences = updated
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return updated


@router.get("/notifications/deliveries")
def list_workflow_notification_deliveries(
    status: str | None = None,
    channel: str | None = None,
    limit: int = 50,
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Admin-only delivery receipt and retry monitor; never returns message payloads."""
    require_permission(membership, "manage")
    allowed_statuses = {"pending", "sending", "accepted", "delivered", "failed", "cancelled"}
    if status is not None and status not in allowed_statuses:
        raise HTTPException(422, "Unsupported workflow delivery status")
    if channel is not None and channel not in {"sms", "whatsapp"}:
        raise HTTPException(422, "Unsupported workflow delivery channel")
    limit = max(1, min(int(limit), 100))
    query = db.query(WorkflowNotificationDelivery).filter(
        WorkflowNotificationDelivery.organization_id == membership.organization_id
    )
    if status:
        query = query.filter(WorkflowNotificationDelivery.status == status)
    if channel:
        query = query.filter(WorkflowNotificationDelivery.channel == channel)
    rows = query.order_by(
        WorkflowNotificationDelivery.created_at.desc(),
        WorkflowNotificationDelivery.id.desc(),
    ).limit(limit).all()
    return [
        {
            "id": row.id,
            "branch_id": row.branch_id,
            "recipient_user_id": row.recipient_user_id,
            "channel": row.channel,
            "status": row.status,
            "attempts": row.attempts,
            "next_attempt_at": row.next_attempt_at,
            "expires_at": row.expires_at,
            "provider_message_id": row.provider_message_id,
            "provider_status": row.provider_status,
            "provider_updated_at": row.provider_updated_at,
            "delivered_at": row.delivered_at,
            "last_error": row.last_error,
            "created_at": row.created_at,
        }
        for row in rows
    ]


@router.get("/notifications/email-failures")
def list_workflow_email_failures(
    membership=Depends(active_membership), user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Show only failed workflow email metadata for active members of this tenant."""
    require_permission(membership, "manage")
    original_user_id = db.info.get("onecore_user_id")
    member_ids = [row[0] for row in db.query(Membership.user_id).filter(
        Membership.organization_id == membership.organization_id,
        Membership.is_active.is_(True),
    ).all()]
    results = []
    for member_id in member_ids:
        set_verified_user_context(db, member_id)
        rows = db.query(IdentityEmailDelivery).filter(
            IdentityEmailDelivery.user_id == member_id,
            IdentityEmailDelivery.purpose.in_(("workflow_assignment", "workflow_escalation")),
            IdentityEmailDelivery.status == "failed",
        ).order_by(IdentityEmailDelivery.updated_at.desc()).limit(50).all()
        results.extend({
            "id": row.id, "recipient_user_id": member_id, "purpose": row.purpose,
            "status": row.status, "attempts": row.attempts, "last_error": row.last_error,
            "provider_message_id": row.provider_message_id,
            "provider_delivery_status": row.provider_delivery_status,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        } for row in rows)
    if original_user_id is not None:
        set_verified_user_context(db, original_user_id)
    else:
        db.info.pop("onecore_user_id", None)
    return sorted(results, key=lambda item: item["updated_at"] or "", reverse=True)[:200]


@router.post("/notifications/email-failures/{delivery_id}/retry")
def retry_workflow_email_failure(
    delivery_id: int, membership=Depends(active_membership),
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    """Requeue a failed workflow email only if its recipient remains in this tenant."""
    require_permission(membership, "manage")
    member_ids = [row[0] for row in db.query(Membership.user_id).filter(
        Membership.organization_id == membership.organization_id,
        Membership.is_active.is_(True),
    ).all()]
    row = None
    for member_id in member_ids:
        set_verified_user_context(db, member_id)
        candidate = db.query(IdentityEmailDelivery).filter(
            IdentityEmailDelivery.id == delivery_id,
            IdentityEmailDelivery.user_id == member_id,
            IdentityEmailDelivery.purpose.in_(("workflow_assignment", "workflow_escalation")),
            IdentityEmailDelivery.status == "failed",
        ).with_for_update().first()
        if candidate is not None:
            row = candidate
            break
    if row is None:
        set_verified_user_context(db, user.id)
        raise HTTPException(404, "Failed workflow email not found")
    now = datetime.now(timezone.utc)
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expires <= now:
        set_verified_user_context(db, user.id)
        raise HTTPException(410, "Failed workflow email has expired")
    row.status = "pending"
    row.last_error = "manual_replay_requested"
    row.updated_at = now
    set_verified_user_context(db, user.id)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="notification.workflow_email_requeued", resource_type="identity_email_delivery",
        resource_id=str(row.id), detail=f"recipient_user_id={row.user_id}; purpose={row.purpose}"))
    db.commit()
    return {"id": row.id, "status": row.status, "next_attempt_at": row.next_attempt_at.isoformat()}


