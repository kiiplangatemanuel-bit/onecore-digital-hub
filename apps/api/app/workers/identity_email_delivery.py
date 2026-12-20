"""API-hosted dispatcher for encrypted identity email outbox delivery."""
import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import and_, or_, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.database import create_worker_engine
from app.core.identity_models import IdentityEmailDelivery
from app.services.identity_email import decrypt_identity_email_payload
from app.services.platform_provider_runtime import get_shared_provider_credentials

logger = logging.getLogger("onecore.identity_email_delivery")
MAX_ATTEMPTS = 8
BATCH_SIZE = 10
STALE_SENDING_AFTER = timedelta(minutes=10)
RESEND_API_URL = "https://api.resend.com/emails"


def _send_email(payload: dict, delivery_id: int) -> str:
    """Send through Resend's HTTPS API; credentials never enter logs."""
    shared = get_shared_provider_credentials("email_provider")
    api_key = (shared or {}).get("api_key", settings.resend_api_key).strip()
    sender = (shared or {}).get("from_email", settings.email_from).strip()
    if shared and not sender:
        raise RuntimeError("Shared email provider requires a verified from_email")
    sender = sender or "onboarding@resend.dev"
    if not ((bool(shared) or settings.integration_email_enabled) and api_key):
        raise RuntimeError("Identity email Resend API is not configured")

    sender_name = str(payload.get("sender_name") or "").strip()
    if sender_name:
        import re
        email_match = re.search(r"<([^<>]+)>", sender)
        sender_address = email_match.group(1) if email_match else sender
        sender = f"{sender_name} <{sender_address}>"

    response = httpx.post(
        RESEND_API_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Idempotency-Key": f"onecore-identity-email-{delivery_id}",
        },
        json={
            "from": sender,
            "to": [payload["recipient_email"]],
            "subject": payload["subject"],
            "text": payload["body"],
            **({"attachments": [
                {"filename": item["filename"], "content": item["content"]}
                for item in payload.get("attachments", [])
            ]} if payload.get("attachments") else {}),
        },
        timeout=20.0,
    )
    if response.is_error:
        # Avoid logging response bodies: providers may echo recipient data.
        raise RuntimeError(f"Resend API request failed with HTTP {response.status_code}")
    result = response.json()
    if not isinstance(result, dict) or not result.get("id"):
        raise RuntimeError("Resend API response did not contain an email ID")
    return str(result["id"])


def _worker_engine():
    database_url = settings.identity_email_worker_database_url.strip()
    environment = settings.app_env.strip().lower()
    hosted = environment in {"production", "prod", "staging"}
    if hosted and not database_url:
        raise RuntimeError(
            "IDENTITY_EMAIL_WORKER_DATABASE_URL must use the dedicated NOBYPASSRLS worker role"
        )
    # The API process keeps its normal onecore_api runtime role. This
    # dedicated worker engine assumes the email-only role per session below.
    if not database_url:
        database_url = settings.database_connection_url
    return create_worker_engine(database_url, "onecore-identity-email-worker")


def _assert_worker_role(db) -> None:
    if db.bind.dialect.name != "postgresql":
        return
    role = db.execute(text("SELECT current_user")).scalar_one()
    if role != "onecore_identity_email_worker":
        raise RuntimeError("Identity email worker must assume onecore_identity_email_worker")
    flags = db.execute(text("""
        SELECT rolsuper AS is_superuser, rolbypassrls AS bypasses_rls
        FROM pg_roles WHERE rolname = current_user
    """)).mappings().one_or_none()
    if not flags or flags["is_superuser"] or flags["bypasses_rls"]:
        raise RuntimeError("Identity email worker role must be a non-superuser NOBYPASSRLS role")


def run_identity_email_worker(limit: int = BATCH_SIZE) -> int:
    engine = _worker_engine()
    SessionLocal = sessionmaker(
        bind=engine, autoflush=False, expire_on_commit=False,
        info={"onecore_runtime_database_role": "onecore_identity_email_worker"},
    )
    processed = 0
    try:
        with SessionLocal() as db:
            _assert_worker_role(db)
            now = datetime.now(timezone.utc)
            rows = (
                db.query(IdentityEmailDelivery)
                .filter(
                    or_(
                        and_(
                            IdentityEmailDelivery.status == "pending",
                            IdentityEmailDelivery.next_attempt_at <= now,
                        ),
                        and_(
                            IdentityEmailDelivery.status == "sending",
                            IdentityEmailDelivery.updated_at <= now - STALE_SENDING_AFTER,
                        ),
                    )
                )
                .order_by(IdentityEmailDelivery.next_attempt_at, IdentityEmailDelivery.id)
                .with_for_update(skip_locked=True)
                .limit(max(1, min(int(limit), 500)))
                .all()
            )
            delivery_ids = []
            for row in rows:
                row.status = "sending"
                row.attempts += 1
                row.updated_at = now
                delivery_ids.append(row.id)
            db.commit()

        for delivery_id in delivery_ids:
            with SessionLocal() as db:
                row = (
                    db.query(IdentityEmailDelivery)
                    .filter(IdentityEmailDelivery.id == delivery_id)
                    .with_for_update()
                    .one_or_none()
                )
                if row is None or row.status != "sending":
                    continue
                now = datetime.now(timezone.utc)
                if _aware(row.expires_at) <= now:
                    row.status = "cancelled"
                    row.last_error = "expired"
                    row.updated_at = now
                    db.commit()
                    processed += 1
                    continue
                try:
                    payload = decrypt_identity_email_payload(row)
                    provider_message_id = _send_email(payload, delivery_id)
                except Exception as exc:
                    row.status = "failed" if row.attempts >= MAX_ATTEMPTS else "pending"
                    delay_seconds = min(60 * (2 ** min(row.attempts, 6)), 3600)
                    row.next_attempt_at = datetime.now(timezone.utc) + timedelta(seconds=delay_seconds)
                    row.last_error = type(exc).__name__[:120]
                    row.updated_at = datetime.now(timezone.utc)
                    db.commit()
                    logger.warning(
                        "Identity email delivery %s failed (%s)",
                        delivery_id,
                        type(exc).__name__,
                    )
                else:
                    accepted_at = datetime.now(timezone.utc)
                    row.status = "delivered"
                    row.delivered_at = accepted_at
                    row.provider_message_id = provider_message_id
                    row.provider_delivery_status = "accepted"
                    row.last_error = ""
                    row.updated_at = accepted_at
                    db.commit()
                processed += 1
        return processed
    finally:
        engine.dispose()


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

def _run_support_maintenance() -> tuple[int, int]:
    """Run support outbox and SLA batches from the API lifespan."""
    from app.workers.support_email_outbox import run_support_email_outbox
    from app.workers.support_sla_alerts import run_support_sla_alerts
    return run_support_email_outbox(), run_support_sla_alerts()
