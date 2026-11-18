"""Scheduled overdue-workflow fan-out using the existing encrypted email outbox."""
import logging
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.database import create_worker_engine
from app.core.models import Organization, Record
from app.core.security import set_verified_organization_context
from app.services.workflow_notifications import queue_workflow_notifications

logger = logging.getLogger("onecore.workflow_escalation_scheduler")
LOCK_KEY = 0x4F4E45434F524553  # transaction-scoped scheduler singleton


def _due_at(data: dict) -> datetime | None:
    """Parse legacy ISO timestamps and normalize them for chronological comparisons."""
    if not isinstance(data, dict):
        return None
    value = data.get("due_at")
    if not isinstance(value, str):
        return None
    try:
        due_at = datetime.fromisoformat(value)
    except ValueError:
        return None
    if due_at.tzinfo is None:
        due_at = due_at.replace(tzinfo=timezone.utc)
    return due_at.astimezone(timezone.utc)


def _due(data: dict, now: datetime) -> bool:
    if not isinstance(data, dict) or data.get("status") != "pending":
        return False
    due_at = _due_at(data)
    if due_at is None:
        return False
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return due_at <= now.astimezone(timezone.utc)


def _due_workflows(rows, now: datetime, limit: int):
    """Select the earliest overdue pending workflows without lexicographic date filtering."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)
    candidates = []
    for row in rows:
        data = row.data or {}
        due_at = _due_at(data)
        if data.get("status") == "pending" and due_at is not None and due_at <= now:
            candidates.append((due_at, row.id, row))
    candidates.sort(key=lambda item: (item[0], item[1]))
    return [row for _, _, row in candidates[:max(1, min(int(limit), 2000))]]


def verify_scheduler_runtime_role(db) -> None:
    """Require the restricted API database role in every hosted production-like environment."""
    environment = settings.app_env.strip().lower()
    if environment not in {"production", "prod", "staging"}:
        return
    role = db.execute(text("SELECT current_user")).scalar_one()
    flags = db.execute(text("""
        SELECT rolsuper AS is_superuser, rolbypassrls AS bypasses_rls
        FROM pg_roles WHERE rolname = current_user
    """)).mappings().one_or_none()
    if role != "onecore_api" or not flags or flags["is_superuser"] or flags["bypasses_rls"]:
        raise RuntimeError(
            "Workflow scheduler must use the onecore_api NOBYPASSRLS role "
            "in production and staging"
        )


def run_workflow_escalation_scheduler(limit_per_organization: int = 500) -> int:
    """Queue overdue reminders for assigned approvers and org admins, once per step."""
    engine = create_worker_engine(
        settings.database_connection_url,
        "onecore-workflow-escalation-scheduler",
    )
    SessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
        info={"onecore_runtime_database_role": "onecore_api"},
    )
    queued = 0
    try:
        with SessionLocal() as db:
            if db.bind.dialect.name == "postgresql":
                acquired = db.execute(
                    text("SELECT pg_try_advisory_xact_lock(:lock_key)"),
                    {"lock_key": LOCK_KEY},
                ).scalar_one()
                if not acquired:
                    logger.info("Workflow escalation scan skipped; another worker owns the lock")
                    return 0

            verify_scheduler_runtime_role(db)

            organization_ids = [
                row[0] for row in db.query(Organization.id).order_by(Organization.id).all()
            ]
            now = datetime.now(timezone.utc)
            for organization_id in organization_ids:
                set_verified_organization_context(db, organization_id)
                # Do not compare ISO timestamp strings in SQL: offsets such as
                # +03:00 and +00:00 are not lexicographically chronological.
                pending_rows = (
                    db.query(Record)
                    .filter_by(
                        organization_id=organization_id,
                        module_key="workflow_engine",
                        record_type="workflow.instance",
                    )
                    .filter(Record.data["status"].as_string() == "pending")
                    .order_by(Record.id.asc())
                    .all()
                )
                for row in _due_workflows(pending_rows, now, limit_per_organization):
                    queued += queue_workflow_notifications(
                        db,
                        organization_id=organization_id,
                        workflow_row=row,
                        kind="workflow_escalation",
                        include_org_admins=True,
                    )
            db.commit()
        return queued
    finally:
        engine.dispose()
