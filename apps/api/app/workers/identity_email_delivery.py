"""Dedicated least-privilege worker for encrypted identity email delivery."""
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from sqlalchemy import and_, or_, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.database import create_worker_engine
from app.core.identity_models import IdentityEmailDelivery
from app.services.identity_email import decrypt_identity_email_payload
from app.services.platform_provider_runtime import get_shared_provider_credentials

logger = logging.getLogger("onecore.identity_email_delivery")
_shutdown_requested = False


MAX_ATTEMPTS = 8
BATCH_SIZE = 10
STALE_SENDING_AFTER = timedelta(minutes=10)
RESEND_API_URL = "https://api.resend.com/emails"


def _send_email(payload: dict, delivery_id: int) -> str:
    """Send through Resend's HTTPS API; credentials never enter logs."""
    shared = get_shared_provider_credentials("email_provider")
    api_key = (shared or {}).get("api_key", settings.resend_api_key).strip()
    sender = (shared or {}).get("from_email", settings.email_from).strip() or "onboarding@resend.dev"
    if not ((bool(shared) or settings.integration_email_enabled) and api_key):
        raise RuntimeError("Identity email Resend API is not configured")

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


def _write_heartbeat() -> None:
    try:
        Path("/tmp/identity-email-worker-heartbeat").touch()
    except OSError:
        logger.warning("Could not write identity email worker heartbeat")


def _run_support_maintenance() -> tuple[int, int]:
    """Run support email delivery and SLA scans from the existing worker process."""
    from app.workers.support_email_outbox import run_support_email_outbox
    from app.workers.support_sla_alerts import run_support_sla_alerts

    delivered = run_support_email_outbox()
    alerts = run_support_sla_alerts()
    return delivered, alerts


def _worker_loop() -> None:
    global _shutdown_requested
    from app.workers.workflow_escalation_scheduler import run_workflow_escalation_scheduler

    last_escalation_scan = 0.0
    last_support_scan = 0.0
    while not _shutdown_requested:
        if time.monotonic() - last_escalation_scan >= 60:
            last_escalation_scan = time.monotonic()
            try:
                escalations = run_workflow_escalation_scheduler()
                if escalations:
                    logger.info("Queued %s overdue workflow notifications", escalations)
            except Exception:
                logger.exception("Workflow escalation scan failed")

        if time.monotonic() - last_support_scan >= 30:
            last_support_scan = time.monotonic()
            try:
                delivered, alerts = _run_support_maintenance()
                if delivered:
                    logger.info("Processed %s support email outbox messages", delivered)
                if alerts:
                    logger.info("Processed %s support SLA alert batches", alerts)
            except Exception:
                logger.exception("Support email/SLA maintenance iteration failed")

        try:
            processed = run_identity_email_worker()
            if processed:
                logger.info("Processed %s identity email deliveries", processed)
        except Exception:
            logger.exception("Identity email delivery iteration failed")
        try:
            from app.workers.workflow_notification_delivery import run_workflow_notification_delivery_worker
            channel_processed = run_workflow_notification_delivery_worker()
            if channel_processed:
                logger.info("Processed %s workflow SMS/WhatsApp deliveries", channel_processed)
        except Exception:
            logger.exception("Workflow SMS/WhatsApp delivery iteration failed")
        _write_heartbeat()
        if not _shutdown_requested:
            time.sleep(10)
    logger.info("Identity email worker stopped cleanly")


def main() -> None:
    """Run the queue consumer with a tiny HTTP health endpoint for Render web services.

    The existing Render resource is a web service, not a background worker. Binding
    a health port keeps that service deployable while the actual queue consumer runs
    in a managed thread. The endpoint exposes health only; no queue or delivery data.
    """
    global _shutdown_requested
    import uvicorn
    from contextlib import asynccontextmanager
    from fastapi import FastAPI

    logging.basicConfig(level=logging.INFO)

    @asynccontextmanager
    async def lifespan(_app):
        global _shutdown_requested
        _shutdown_requested = False
        consumer = threading.Thread(
            target=_worker_loop,
            name="identity-email-consumer",
            daemon=True,
        )
        consumer.start()
        try:
            yield
        finally:
            _shutdown_requested = True
            consumer.join(timeout=45)
            if consumer.is_alive():
                logger.error("Identity email worker did not stop within the shutdown grace period")

    app = FastAPI(title="OneCore identity email worker", lifespan=lifespan)

    @app.get("/health")
    @app.get("/ready")
    def health():
        return {"status": "ok", "service": "identity-email-worker"}

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        log_level=os.getenv("LOG_LEVEL", "info").lower(),
        access_log=False,
    )


if __name__ == "__main__":
    main()
