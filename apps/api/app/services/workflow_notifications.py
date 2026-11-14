"""Role- and branch-aware workflow notification fan-out into the encrypted email outbox."""
import logging

from sqlalchemy.exc import IntegrityError

from app.core.authorization import branch_scope_ids
from app.core.models import Membership, User
from app.core.security import set_verified_user_context
from app.services.identity_email import queue_workflow_email

logger = logging.getLogger("onecore.workflow_notifications")


def _eligible_memberships(db, organization_id: int, branch_id: str | None):
    rows = db.query(Membership).filter(
        Membership.organization_id == organization_id,
        Membership.is_active.is_(True),
    ).all()
    eligible = []
    for membership in rows:
        allowed = branch_scope_ids(membership)
        if allowed is not None and (not branch_id or branch_id not in allowed):
            continue
        eligible.append(membership)
    return eligible


def queue_workflow_notifications(
    db,
    *,
    organization_id: int,
    workflow_row,
    kind: str,
    include_org_admins: bool = False,
) -> int:
    """Queue one idempotent email per active, branch-authorized assignee."""
    data = workflow_row.data or {}
    steps = data.get("steps") or []
    step_index = data.get("current_step", 0)
    if not isinstance(step_index, int) or not 0 <= step_index < len(steps):
        return 0
    step = steps[step_index]
    role = str(step.get("assignee_role") or "").strip().lower()
    assigned_ids = {
        int(value) for value in step.get("assignee_user_ids", [])
        if isinstance(value, int) and value > 0
    }
    memberships = _eligible_memberships(db, organization_id, workflow_row.branch_id)
    recipient_ids = set()
    for membership in memberships:
        is_assignee = membership.user_id in assigned_ids or (role and membership.role.lower() == role)
        if is_assignee and not (
            data.get("maker_checker") and data.get("maker_user_id") == membership.user_id
        ):
            recipient_ids.add(membership.user_id)
        if include_org_admins and membership.role.lower() == "org_admin":
            recipient_ids.add(membership.user_id)
    if not recipient_ids:
        return 0

    users = db.query(User).filter(
        User.id.in_(sorted(recipient_ids)),
        User.is_active.is_(True),
    ).all()
    queued = 0
    for recipient in users:
        if not recipient.email:
            continue
        set_verified_user_context(db, recipient.id)
        try:
            with db.begin_nested():
                queue_workflow_email(
                    db,
                    user_id=recipient.id,
                    email=recipient.email,
                    full_name=recipient.full_name,
                    workflow_id=workflow_row.id,
                    workflow_title=str(data.get("title") or "Approval request"),
                    step_name=str(step.get("name") or "Approval"),
                    step_index=step_index,
                    kind=kind,
                    due_at=str(data.get("due_at") or ""),
                )
                db.flush()
            queued += 1
        except IntegrityError:
            # Unique (user_id, event_key) makes retries and overlapping scans safe.
            continue
        except RuntimeError as exc:
            # Email configuration must not block the underlying financial or
            # operational approval transaction. Delivery remains disabled until
            # the required encryption, site URL and SMTP settings are configured.
            logger.warning(
                "Workflow email was not queued: workflow_id=%s recipient_id=%s reason=%s",
                workflow_row.id,
                recipient.id,
                type(exc).__name__,
            )
            break
    return queued
