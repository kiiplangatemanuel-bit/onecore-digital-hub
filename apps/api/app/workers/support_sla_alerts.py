"""Dispatch persistent support SLA warnings and breaches."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, text
from sqlalchemy.orm import Session, load_only

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.models import SupportNotification, SupportTicket, SupportTicketEvent, User
from app.core.security import set_verified_branch_scope, set_verified_user_context


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def process_due_support_sla_alerts(db: Session, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    warning_cutoff = now + timedelta(minutes=settings.support_sla_warning_minutes)
    active_statuses = ("open", "assigned", "in_progress", "waiting_on_customer",
                       "waiting_on_internal", "escalated", "reopened")
    tickets = db.query(SupportTicket).options(load_only(
        SupportTicket.id, SupportTicket.branch_id, SupportTicket.ticket_number,
        SupportTicket.subject, SupportTicket.status, SupportTicket.assigned_to_user_id,
        SupportTicket.created_by_user_id, SupportTicket.first_response_at,
        SupportTicket.response_due_at, SupportTicket.sla_due_at, SupportTicket.updated_at,
        SupportTicket.response_sla_warning_at, SupportTicket.response_sla_breached_at,
        SupportTicket.resolution_sla_warning_at, SupportTicket.resolution_sla_breached_at,
    )).filter(
        SupportTicket.status.in_(active_statuses),
        or_(
            SupportTicket.first_response_at.is_(None) & SupportTicket.response_due_at.isnot(None),
            SupportTicket.sla_due_at.isnot(None),
        ),
    ).order_by(SupportTicket.updated_at.asc()).with_for_update(skip_locked=True).limit(200).all()
    admin_ids = {
        row[0] for row in db.query(User.id).filter(
            User.is_active.is_(True),
            User.platform_role.in_(("root_superadmin", "platform_admin", "support_admin")),
        ).all()
    }
    processed = 0
    for ticket in tickets:
        alerts: list[tuple[str, str, str, str]] = []
        response_due = _utc(ticket.response_due_at)
        if ticket.first_response_at is None and response_due is not None:
            if response_due <= now and ticket.response_sla_breached_at is None:
                ticket.response_sla_breached_at = now
                alerts.append(("sla_breach", "First response SLA breached",
                               "first_response", response_due.isoformat()))
            elif response_due <= warning_cutoff and ticket.response_sla_warning_at is None:
                ticket.response_sla_warning_at = now
                alerts.append(("sla_warning", "First response SLA warning",
                               "first_response", response_due.isoformat()))
        resolution_due = _utc(ticket.sla_due_at)
        if resolution_due is not None:
            if resolution_due <= now and ticket.resolution_sla_breached_at is None:
                ticket.resolution_sla_breached_at = now
                alerts.append(("sla_breach", "Resolution SLA breached",
                               "resolution", resolution_due.isoformat()))
            elif resolution_due <= warning_cutoff and ticket.resolution_sla_warning_at is None:
                ticket.resolution_sla_warning_at = now
                alerts.append(("sla_warning", "Resolution SLA warning",
                               "resolution", resolution_due.isoformat()))
        if not alerts:
            continue
        if ticket.status not in {"escalated", "waiting_on_customer"} and any(
            event_type == "sla_breach" for event_type, _title, _target, _due in alerts
        ):
            previous_status = ticket.status
            ticket.status = "escalated"
            ticket.updated_at = now
            db.add(SupportTicketEvent(
                ticket_id=ticket.id, actor_user_id=None, event_type="status",
                previous_value=previous_status, new_value="escalated",
                reason="Automatic escalation after a configured support SLA breach",
            ))
            alerts.append(("sla_escalation", "Support ticket automatically escalated",
                           "escalation", now.isoformat()))
        recipients = set(admin_ids)
        if ticket.assigned_to_user_id:
            recipients.add(ticket.assigned_to_user_id)
        for event_type, title, target, due_at in alerts:
            db.add(SupportTicketEvent(
                ticket_id=ticket.id, actor_user_id=None, event_type=event_type,
                previous_value="", new_value=target,
                reason=f"Configured SLA deadline: {due_at}",
            ))
            for recipient_id in recipients:
                db.add(SupportNotification(
                    ticket_id=ticket.id, recipient_user_id=recipient_id,
                    notification_type=event_type, title=title,
                    message=f"{ticket.ticket_number}: {target.replace('_', ' ')} target for {ticket.subject}",
                ))
            processed += 1
    db.commit()
    return processed


def run_support_sla_alerts() -> int:
    """Run under a verified platform-admin context and a PostgreSQL advisory lock."""
    with SessionLocal() as db:
        admin = db.query(User.id).filter(
            User.is_active.is_(True),
            User.platform_role.in_(("root_superadmin", "platform_admin")),
        ).order_by(User.id.asc()).first()
        if not admin:
            return 0
        set_verified_user_context(db, admin[0])
        set_verified_branch_scope(db, "*")
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            locked = db.execute(
                text("SELECT pg_try_advisory_xact_lock(:key)"),
                {"key": 734912608},
            ).scalar()
            if not locked:
                db.rollback()
                return 0
        return process_due_support_sla_alerts(db)
