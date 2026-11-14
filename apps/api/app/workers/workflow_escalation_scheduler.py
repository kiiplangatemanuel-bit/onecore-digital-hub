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


def _due(data: dict, now: datetime) -> bool:
    if data.get("status") != "pending":
        return False
    value = data.get("due_at")
    if not isinstance(value, str):
        return False
    try:
        due_at = datetime.fromisoformat(value)
    except ValueError:
        return False
    if due_at.tzinfo is None:
        due_at = due_at.replace(tzinfo=timezone.utc)
    return due_at <= now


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

            if settings.app_env.strip().lower() in {"production", "prod"}:
                role = db.execute(text("SELECT current_user")).scalar_one()
                flags = db.execute(text("""
                    SELECT rolsuper AS is_superuser, rolbypassrls AS bypasses_rls
                    FROM pg_roles WHERE rolname = current_user
                """)).mappings().one_or_none()
                if role != "onecore_api" or not flags or flags["is_superuser"] or flags["bypasses_rls"]:
                    raise RuntimeError("Workflow scheduler must use the onecore_api NOBYPASSRLS role")

            organization_ids = [
                row[0] for row in db.query(Organization.id).order_by(Organization.id).all()
            ]
            now = datetime.now(timezone.utc)
            for organization_id in organization_ids:
                set_verified_organization_context(db, organization_id)
                rows = (
                    db.query(Record)
                    .filter_by(
                        organization_id=organization_id,
                        module_key="workflow_engine",
                        record_type="workflow.instance",
                    )
                    .filter(
                        Record.data["status"].as_string() == "pending",
                        Record.data["due_at"].as_string() <= now.isoformat(),
                    )
                    .order_by(Record.data["due_at"].as_string(), Record.id.asc())
                    .limit(max(1, min(int(limit_per_organization), 2000)))
                    .all()
                )
                for row in rows:
                    if not _due(row.data or {}, now):
                        continue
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
