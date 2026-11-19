"""Retryable delivery for encrypted public support emails."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import text
from sqlalchemy.orm import Session, load_only

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.models import SupportEmailOutbox, SupportTicketEvent, SupportTicketVerification, User
from app.core.security import set_verified_branch_scope, set_verified_user_context


def process_due_support_email_outbox(db: Session, now: datetime | None = None, limit: int = 50) -> int:
    now = now or datetime.now(timezone.utc)
    if not (settings.integration_email_enabled and settings.resend_api_key.strip()
            and settings.email_from.strip() and settings.identity_email_encryption_key.strip()):
        return 0
    try:
        cipher = Fernet(settings.identity_email_encryption_key.strip().encode())
    except Exception:
        return 0
    rows = db.query(SupportEmailOutbox).filter(
        SupportEmailOutbox.status == "queued",
        SupportEmailOutbox.next_attempt_at <= now,
        SupportEmailOutbox.attempts < 5,
    ).order_by(SupportEmailOutbox.next_attempt_at.asc(), SupportEmailOutbox.id.asc()) \
        .with_for_update(skip_locked=True).limit(limit).all()
    processed = 0
    backoff = (60, 300, 900, 3600, 7200)
    for row in rows:
        try:
            payload = json.loads(cipher.decrypt(row.encrypted_payload.encode()).decode())
            response = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": "Bearer " + settings.resend_api_key.strip(),
                         "Idempotency-Key": "onecore-support-" + row.event_key},
                json={"from": settings.email_from.strip(), "to": [row.recipient_email],
                      "subject": payload["subject"], "text": payload["body"]},
                timeout=20.0,
            )
            provider_id = response.json().get("id") if not response.is_error else None
            if response.is_error or not provider_id:
                raise RuntimeError("provider_http_" + str(response.status_code))
            row.status = "sent"
            row.provider_message_id = str(provider_id)[:120]
            row.sent_at = now
            row.last_error = ""
            if row.verification_id:
                verification = db.query(SupportTicketVerification).options(load_only(SupportTicketVerification.id, SupportTicketVerification.last_sent_at, SupportTicketVerification.last_error)).filter_by(id=row.verification_id).first()
                if verification:
                    verification.last_sent_at = now
                    verification.last_error = ""
            db.add(SupportTicketEvent(ticket_id=row.ticket_id, actor_user_id=None,
                event_type="email_delivery", previous_value="queued",
                new_value="accepted_by_provider", reason="Resend accepted message ID " + str(provider_id)[:80]))
        except Exception as exc:
            row.attempts += 1
            row.last_error = (str(exc)[:500] if isinstance(exc, RuntimeError) else type(exc).__name__[:120])
            row.status = "failed" if row.attempts >= 5 else "queued"
            row.next_attempt_at = now + timedelta(seconds=backoff[min(row.attempts - 1, len(backoff) - 1)])
            if row.verification_id:
                verification = db.query(SupportTicketVerification).options(load_only(SupportTicketVerification.id, SupportTicketVerification.last_sent_at, SupportTicketVerification.last_error)).filter_by(id=row.verification_id).first()
                if verification:
                    verification.last_error = row.last_error[:500]
            db.add(SupportTicketEvent(ticket_id=row.ticket_id, actor_user_id=None,
                event_type="email_delivery", previous_value="queued",
                new_value="retry_scheduled" if row.status == "queued" else "failed",
                reason=row.last_error[:400]))
        processed += 1
    db.commit()
    return processed


def run_support_email_outbox() -> int:
    """Run with a verified platform-admin context and an advisory lock."""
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
            locked = db.execute(text("SELECT pg_try_advisory_xact_lock(:key)"),
                                {"key": 734912609}).scalar()
            if not locked:
                db.rollback()
                return 0
        return process_due_support_email_outbox(db)
