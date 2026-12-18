"""Superadmin client implementation checklist, evidence and approval APIs."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, Organization, User
from app.core.platform_product_models import TenantProductProfile
from app.core.client_implementation_models import ClientImplementationTask
from app.core.security import (
    current_user,
    platform_permissions_for_user,
    set_verified_organization_context,
    set_verified_user_context,
)

router = APIRouter(prefix="/api/v1/admin/platform/product-centre", tags=["client implementation"])

STAGES = [
    ("discovery", "Discover & scope", [
        ("stakeholders", "Confirm sponsor, stakeholders and user groups"),
        ("requirements", "Approve requirements, scope and acceptance criteria"),
        ("data_sources", "Inventory source systems and data owners"),
    ]),
    ("architecture", "Solution architecture", [
        ("architecture", "Approve solution architecture and module map"),
        ("security", "Approve roles, tenant boundaries and security controls"),
        ("integrations", "Confirm integration contracts and dependencies"),
    ]),
    ("provisioning", "Configure & provision", [
        ("tenant", "Verify tenant, domain, branding and organisation settings"),
        ("modules", "Verify package, modules and permissions"),
    ]),
    ("migration", "Migrate & validate data", [
        ("mapping", "Approve source-to-target data mapping"),
        ("reconciliation", "Reconcile imported records and financial totals"),
        ("customer_validation", "Obtain customer data validation"),
    ]),
    ("testing", "Test & train", [
        ("role_tests", "Complete role-based workflow and tenant-isolation tests"),
        ("uat", "Record user acceptance testing and defect disposition"),
        ("training", "Record administrator and end-user training"),
    ]),
    ("go_live", "Go-live & handover", [
        ("readiness", "Complete backup, monitoring, rollback and support checks"),
        ("approval", "Obtain customer go-live approval"),
        ("handover", "Deliver documentation and support escalation contacts"),
    ]),
    ("operations", "Operate & improve", [
        ("support", "Confirm support ownership and service review cadence"),
        ("improvement", "Record post-launch review and improvement actions"),
    ]),
]
VALID_STATUSES = {"not_started", "in_progress", "blocked", "completed"}


def _require(permission: str):
    def dependency(user: User = Depends(current_user), db: Session = Depends(get_db)):
        grants = platform_permissions_for_user(user, db)
        if "*" not in grants and permission not in grants:
            raise HTTPException(403, f"OneCore Superadmin permission '{permission}' required")
        return user
    return dependency


class TaskUpdate(BaseModel):
    status: Literal["not_started", "in_progress", "blocked", "completed"]
    notes: str = Field(default="", max_length=5000)
    evidence_reference: str = Field(default="", max_length=500)


def _serialize(task: ClientImplementationTask):
    return {
        "id": task.id, "organization_id": task.organization_id,
        "stage_key": task.stage_key, "task_key": task.task_key,
        "title": task.title, "description": task.description,
        "status": task.status, "notes": task.notes,
        "evidence_reference": task.evidence_reference,
        "updated_by_user_id": task.updated_by_user_id,
        "approved_by_user_id": task.approved_by_user_id,
        "approved_at": task.approved_at.isoformat() if task.approved_at else None,
        "updated_at": task.updated_at.isoformat() if task.updated_at else None,
    }


@router.post("/clients/{organization_id}/implementation/initialize", status_code=201)
def initialize_implementation(organization_id: int,
    user: User = Depends(_require("organizations.manage")), db: Session = Depends(get_db)):
    org = db.query(Organization).filter_by(id=organization_id).first()
    if not org:
        raise HTTPException(404, "Client organization not found")
    profile = db.query(TenantProductProfile).filter_by(organization_id=organization_id).first()
    if not profile:
        raise HTTPException(409, "Client must have a provisioned product profile first")
    set_verified_user_context(db, user.id)
    set_verified_organization_context(db, organization_id)
    created = 0
    for stage_key, stage_title, tasks in STAGES:
        for task_key, title in tasks:
            key = f"{stage_key}.{task_key}"
            existing = db.query(ClientImplementationTask).filter_by(
                organization_id=organization_id, task_key=key).first()
            if existing:
                continue
            db.add(ClientImplementationTask(
                organization_id=organization_id, stage_key=stage_key,
                task_key=key, title=title,
                description=f"{stage_title}: {title}. Record the outcome and a non-secret evidence reference.",
                created_by_user_id=user.id, updated_by_user_id=user.id,
            ))
            created += 1
    db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
        action="platform.client_implementation_initialized",
        resource_type="organization", resource_id=str(organization_id),
        detail=f"created_tasks={created}"))
    db.commit()
    return {"organization_id": organization_id, "created": created}


@router.get("/clients/{organization_id}/implementation/tasks")
def list_implementation_tasks(organization_id: int,
    user: User = Depends(_require("organizations.read")), db: Session = Depends(get_db)):
    if not db.query(Organization.id).filter_by(id=organization_id).first():
        raise HTTPException(404, "Client organization not found")
    rows = db.query(ClientImplementationTask).filter_by(
        organization_id=organization_id).order_by(
        ClientImplementationTask.stage_key, ClientImplementationTask.id).all()
    return {"items": [_serialize(row) for row in rows], "total": len(rows), "stages": [
        {"key": key, "title": title} for key, title, _ in STAGES
    ]}


@router.patch("/clients/{organization_id}/implementation/tasks/{task_id}")
def update_implementation_task(organization_id: int, task_id: int, payload: TaskUpdate,
    user: User = Depends(_require("organizations.manage")), db: Session = Depends(get_db)):
    task = db.query(ClientImplementationTask).filter_by(
        id=task_id, organization_id=organization_id).with_for_update().first()
    if not task:
        raise HTTPException(404, "Implementation task not found")
    if task.status == "approved":
        raise HTTPException(409, "Approved tasks are immutable; create a follow-up task instead")
    set_verified_user_context(db, user.id)
    set_verified_organization_context(db, organization_id)
    task.status = payload.status
    task.notes = payload.notes.strip()
    task.evidence_reference = payload.evidence_reference.strip()
    task.updated_by_user_id = user.id
    task.updated_at = datetime.now(timezone.utc)
    task.approved_by_user_id = None
    task.approved_at = None
    db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
        action="platform.client_implementation_task_updated",
        resource_type="client_implementation_task", resource_id=str(task.id),
        detail=f"status={task.status};evidence_reference_present={bool(task.evidence_reference)}"))
    db.commit()
    db.refresh(task)
    return _serialize(task)


@router.post("/clients/{organization_id}/implementation/tasks/{task_id}/approve")
def approve_implementation_task(organization_id: int, task_id: int,
    user: User = Depends(_require("organizations.manage")), db: Session = Depends(get_db)):
    task = db.query(ClientImplementationTask).filter_by(
        id=task_id, organization_id=organization_id).with_for_update().first()
    if not task:
        raise HTTPException(404, "Implementation task not found")
    if task.status != "completed":
        raise HTTPException(409, "Only completed tasks can be approved")
    if task.updated_by_user_id == user.id:
        raise HTTPException(409, "A different authorized user must approve the task")
    if not task.evidence_reference:
        raise HTTPException(409, "An evidence reference is required before approval")
    set_verified_user_context(db, user.id)
    set_verified_organization_context(db, organization_id)
    task.status = "approved"
    task.approved_by_user_id = user.id
    task.approved_at = datetime.now(timezone.utc)
    task.updated_at = task.approved_at
    db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
        action="platform.client_implementation_task_approved",
        resource_type="client_implementation_task", resource_id=str(task.id),
        detail="Independent approval recorded"))
    db.commit()
    db.refresh(task)
    return _serialize(task)
