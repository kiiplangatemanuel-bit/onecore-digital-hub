"""Scheduled in-app escalation for overdue OneCore approval workflows.

The worker uses the existing tenant-scoped Record table. It takes a PostgreSQL
advisory lock so multiple API instances cannot deliver the same escalation.
"""
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.core.models import Organization, Record
from app.core.security import set_verified_organization_context, set_verified_branch_scope

logger = logging.getLogger("onecore.workflow_escalations")
LOCK_KEY = 0x4F4E45434F524557  # "ONECOREW"
INSTANCE_TYPE = "workflow.instance"
NOTIFICATION_TYPE = "workflow.notification"


def build_escalation_notification(data: dict[str, Any], now: datetime) -> dict[str, Any] | None:
    """Return one idempotent escalation notification when a pending step is overdue."""
    if not isinstance(data, dict) or data.get("status") != "pending":
        return None
    if data.get("escalation_sent_at"):
        return None
    try:
        due_at = datetime.fromisoformat(str(data["due_at"]))
    except (KeyError, TypeError, ValueError):
        return None
    if due_at.tzinfo is None:
        due_at = due_at.replace(tzinfo=timezone.utc)
    if due_at > now:
        return None
    steps = data.get("steps") or []
    step_index = data.get("current_step", 0)
    if not isinstance(step_index, int) or not 0 <= step_index < len(steps):
        return None
    step = steps[step_index]
    if not isinstance(step, dict):
        return None
    role = str(step.get("escalation_role") or "org_admin").strip().lower()
    if not role:
        role = "org_admin"
    title = str(data.get("title") or "Approval required")[:180]
    return {
        "notification_type": "workflow_escalation",
        "instance_id": data.get("id"),
        "title": f"Approval overdue: {title}"[:200],
        "message": (
            f'The approval request "{title}" is overdue. '
            f'Please review the pending step: {str(step.get("name") or "Approval")[:100]}.'
        ),
        "module_key": str(data.get("module_key") or "workflow_engine"),
        "recipient_user_ids": sorted({
            int(user_id) for user_id in data.get("assignee_user_ids", [])
            if isinstance(user_id, int) and user_id > 0
        }),
        "recipient_role": role,
        "read_by_user_ids": [],
        "due_at": due_at.isoformat(),
        "created_at": now.isoformat(),
    }


def _verify_escalation_runtime_role(db) -> None:
    """Fail closed unless hosted escalation runs under the restricted tenant role."""
    role = db.execute(text("SELECT current_user")).scalar_one()
    flags = db.execute(text("""
        SELECT rolsuper AS is_superuser, rolbypassrls AS bypasses_rls
        FROM pg_roles WHERE rolname = current_user
    """)).mappings().one_or_none()
    if role != "onecore_api" or not flags or flags["is_superuser"] or flags["bypasses_rls"]:
        raise RuntimeError("Workflow escalation requires the onecore_api NOBYPASSRLS role")


def run_due_workflow_escalations(limit_per_organization: int = 100) -> int:
    """Create at most one in-app escalation notification per overdue workflow step."""
    if settings.app_env.strip().lower() not in {"production", "prod", "staging"}:
        return 0
    if engine.dialect.name != "postgresql":
        return 0

    processed = 0
    with engine.connect() as lock_connection:
        acquired = lock_connection.execute(
            text("SELECT pg_try_advisory_lock(:lock_key)"), {"lock_key": LOCK_KEY}
        ).scalar_one()
        if not acquired:
            return 0
        try:
            with SessionLocal() as db:
                _verify_escalation_runtime_role(db)
                organization_ids = [
                    row[0] for row in db.query(Organization.id).order_by(Organization.id).all()
                ]

            for organization_id in organization_ids:
                try:
                    with SessionLocal() as db:
                        set_verified_organization_context(db, organization_id)
                        # The escalation worker is a trusted cross-branch service:
                        # it has no interactive membership, so it explicitly
                        # scopes this tenant transaction to all of its branches.
                        set_verified_branch_scope(db, "*")
                        rows = (
                            db.query(Record)
                            .filter(
                                Record.organization_id == organization_id,
                                Record.module_key == "workflow_engine",
                                Record.record_type == INSTANCE_TYPE,
                                Record.data["status"].as_string() == "pending",
                            )
                            .order_by(Record.id.asc())
                            .with_for_update(skip_locked=True)
                            .limit(max(1, min(int(limit_per_organization), 500)))
                            .all()
                        )
                        now = datetime.now(timezone.utc)
                        for row in rows:
                            instance_data = dict(row.data or {})
                            notification_data = build_escalation_notification(instance_data, now)
                            if notification_data is None:
                                continue
                            notification_data["instance_id"] = row.id
                            notification = Record(
                                organization_id=organization_id,
                                module_key="workflow_engine",
                                record_type=NOTIFICATION_TYPE,
                                data=notification_data,
                                branch_id=row.branch_id,
                                created_by=row.created_by,
                            )
                            db.add(notification)
                            db.flush()
                            instance_data["escalation_sent_at"] = now.isoformat()
                            instance_data["escalation_notification_id"] = notification.id
                            instance_data["escalation_count"] = int(instance_data.get("escalation_count", 0)) + 1
                            row.data = instance_data
                            processed += 1
                        db.commit()
                except Exception:
                    logger.exception(
                        "Workflow escalation batch failed for organization_id=%s",
                        organization_id,
                    )
            return processed
        finally:
            try:
                lock_connection.execute(
                    text("SELECT pg_advisory_unlock(:lock_key)"), {"lock_key": LOCK_KEY}
                )
            except Exception:
                logger.exception("Could not release workflow escalation advisory lock")
