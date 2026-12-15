"""Tenant-scoped document lifecycle reminders using the shared encrypted email outbox.

This worker runs inside the existing API process. It does not create a second
notification service or grant a worker direct database credentials.
"""
import hashlib
import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal, engine
from app.core.models import AuditEvent, Membership, Organization, Record, User
from app.core.identity_models import IdentityEmailDelivery
from app.core.security import set_verified_organization_context, set_verified_branch_scope, set_verified_user_context
from app.services.identity_email import queue_document_lifecycle_reminder

logger = logging.getLogger("onecore.document_lifecycle")
LOCK_KEY = 0x4F4E4543444F4353  # "ONECDOCS"
DOCUMENT_MODULE = "document_center"
DOCUMENT_TYPE = "document"


def _date_value(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _events_for_document(data, today):
    """Return due reminder events without mutating the record."""
    terms = data.get("contract_terms") or {}
    end_date = _date_value(terms.get("end_date"))
    assignment = data.get("recipient_assignment") or {}
    due_date = _date_value(assignment.get("due_at"))
    events = []
    if end_date:
        days = (end_date - today).days
        if days in {30, 7, 1}:
            events.append((f"contract_expiry_{days}d", end_date.isoformat()))
        elif days <= 0:
            events.append(("contract_expired", end_date.isoformat()))
    if due_date and assignment.get("status") not in {"acknowledged", "cancelled"}:
        if due_date <= today:
            events.append(("acknowledgement_due", due_date.isoformat()))
    return events


def _archive_due_document(data: dict, policies: dict, today: date):
    """Return logical-archive metadata when an unheld document reaches retention age.

    Archiving never deletes or relocates the original file object or any version.
    """
    if data.get("retention_hold"):
        return None
    existing_archive = data.get("archive") or {}
    if existing_archive.get("archived_on"):
        return None
    if data.get("status") not in {"published", "expired"}:
        return None
    category = str(data.get("category") or "").strip().lower()
    policy = (policies or {}).get(category) or {}
    if not policy or policy.get("archive_on_expiry") is not True:
        return None
    try:
        retention_days = int(policy.get("retention_days"))
    except (TypeError, ValueError):
        return None
    if retention_days < 30:
        return None
    retained_from = _date_value(data.get("published_at") or data.get("created_at"))
    if retained_from is None:
        return None
    eligible_on = retained_from + timedelta(days=retention_days)
    if today < eligible_on:
        return None
    return {
        "archived_on": today.isoformat(),
        "eligible_on": eligible_on.isoformat(),
        "retention_start_date": retained_from.isoformat(),
        "retention_days": retention_days,
        "policy_updated_at": policy.get("updated_at"),
        "reason": "retention_period_elapsed",
        "archived_by": "system_retention_worker",
        "file_versions_preserved": True,
    }


def _recipient_marker(event_kind, due_date, user_id):
    return f"{event_kind}:{due_date}:user:{int(user_id)}"

def run_document_lifecycle_reminders(limit_per_organization: int = 500) -> int:
    """Queue contract/acknowledgement reminders once per tenant, document and due event."""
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
                organization_ids = [
                    row[0] for row in db.query(Organization.id).order_by(Organization.id).all()
                ]
            today = datetime.now(timezone.utc).date()
            for organization_id in organization_ids:
                try:
                    with SessionLocal() as db:
                        set_verified_organization_context(db, organization_id)
                        set_verified_branch_scope(db, "*")
                        organization = db.query(Organization).filter_by(id=organization_id).one_or_none()
                        organization_name = organization.name if organization else "Your organisation"
                        retention_row = db.query(Record).filter_by(
                            organization_id=organization_id, module_key=DOCUMENT_MODULE,
                            record_type="retention_policy",
                        ).first()
                        retention_policies = (retention_row.data or {}).get("policies", {}) if retention_row else {}
                        rows = (
                            db.query(Record)
                            .filter_by(organization_id=organization_id, module_key=DOCUMENT_MODULE,
                                       record_type=DOCUMENT_TYPE)
                            .order_by(Record.id.asc())
                            .with_for_update(skip_locked=True)
                            .limit(max(1, min(int(limit_per_organization), 2000)))
                            .all()
                        )
                        for row in rows:
                            data = dict(row.data or {})
                            archive_metadata = _archive_due_document(data, retention_policies, today)
                            if archive_metadata:
                                archive_metadata["archived_at"] = datetime.now(timezone.utc).isoformat()
                                data["archive"] = archive_metadata
                                row.data = data
                                db.add(AuditEvent(
                                    actor_user_id=None, organization_id=organization_id,
                                    action="document.retention_archived", resource_type="document",
                                    resource_id=str(row.id),
                                    detail=(f"category={data.get('category')};eligible_on={archive_metadata['eligible_on']};"
                                            "file_versions_preserved=true"),
                                ))
                                processed += 1
                            if data.get("status") not in {"published", "expired"}:
                                continue
                            sent = set(data.get("lifecycle_reminders_sent") or [])
                            due_events = _events_for_document(data, today)
                            if not due_events:
                                continue
                            recipients = set()
                            assignment = data.get("recipient_assignment") or {}
                            if assignment.get("recipient_user_id") and assignment.get("status") != "acknowledged":
                                recipients.add(int(assignment["recipient_user_id"]))
                            if any(kind.startswith("contract_expiry") or kind == "contract_expired"
                                   for kind, _ in due_events):
                                hr_members = db.query(Membership.user_id).filter(
                                    Membership.organization_id == organization_id,
                                    Membership.is_active.is_(True),
                                    Membership.role.in_(["org_admin", "hr_admin", "hr_manager"]),
                                ).all()
                                recipients.update(int(item[0]) for item in hr_members)
                            if not recipients:
                                continue
                            member_rows = db.query(Membership, User).join(
                                User, User.id == Membership.user_id
                            ).filter(
                                Membership.organization_id == organization_id,
                                Membership.is_active.is_(True),
                                Membership.user_id.in_(sorted(recipients)),
                                User.is_active.is_(True),
                            ).all()
                            queued_any = False
                            for kind, due_date in due_events:
                                event_marker = f"{kind}:{due_date}"
                                for member, recipient in member_rows:
                                    recipient_marker = _recipient_marker(kind, due_date, recipient.id)
                                    if recipient_marker in sent:
                                        continue
                                    preferences = member.notification_preferences or {}
                                    if not recipient.email or not bool(preferences.get("email", True)):
                                        continue
                                    try:
                                        set_verified_user_context(db, recipient.id)
                                        with db.begin_nested():
                                            queue_document_lifecycle_reminder(
                                                db, user_id=recipient.id, email=recipient.email,
                                                full_name=recipient.full_name or "",
                                                organization_name=organization_name,
                                                document_id=row.id,
                                                document_title=str(data.get("title") or "Organisation document"),
                                                event_kind=kind, due_date=due_date,
                                            )
                                            db.flush()
                                        sent.add(recipient_marker)
                                        processed += 1
                                        queued_any = True
                                    except IntegrityError:
                                        digest = hashlib.sha256(
                                            f"document:{int(row.id)}:{kind}:{due_date}".encode("utf-8")
                                        ).hexdigest()
                                        existing = db.query(IdentityEmailDelivery.id).filter_by(
                                            user_id=recipient.id,
                                            event_key=f"document_lifecycle_reminder:{digest}",
                                        ).first()
                                        if existing:
                                            sent.add(recipient_marker)
                                            queued_any = True
                                        else:
                                            logger.exception(
                                                "Document reminder insert failed integrity checks; event=%s recipient_id=%s",
                                                kind, recipient.id,
                                            )
                                    except (RuntimeError, ValueError):
                                        logger.warning(
                                            "Could not enqueue document reminder; event=%s recipient_id=%s",
                                            kind, recipient.id,
                                        )
                            if queued_any:
                                data["lifecycle_reminders_sent"] = sorted(sent)
                                row.data = data
                        db.commit()
                except Exception:
                    logger.exception("Document lifecycle reminder batch failed for organization_id=%s",
                                     organization_id)
            return processed
        finally:
            try:
                lock_connection.execute(
                    text("SELECT pg_advisory_unlock(:lock_key)"), {"lock_key": LOCK_KEY}
                )
            except Exception:
                logger.exception("Could not release document lifecycle advisory lock")
