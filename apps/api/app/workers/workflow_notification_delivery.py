"""Durable, retrying SMS/WhatsApp workflow delivery with provider receipts."""
import ipaddress
import logging
import socket
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx
from sqlalchemy import and_, or_
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.models import WorkflowNotificationDelivery
from app.core.security import set_verified_branch_scope
from app.services.identity_email import decrypt_workflow_channel_payload
from app.services.platform_provider_runtime import get_shared_provider_credentials
from app.services.provider_http import (
    ProviderDeliveryError, check_provider_response as _check_provider_response,
    safe_provider_post as _provider_post,
)
from app.workers.identity_email_delivery import _assert_worker_role, _worker_engine

logger = logging.getLogger("onecore.workflow_channel_delivery")
MAX_ATTEMPTS = 8
BATCH_SIZE = 20
STALE_SENDING_AFTER = timedelta(minutes=10)
REQUEST_TIMEOUT_SECONDS = 20


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _send_sms(payload: dict[str, str], delivery_id: int) -> tuple[str, str]:
    shared = get_shared_provider_credentials("sms_provider")
    base_url = (shared or {}).get("base_url", settings.sms_base_url).strip()
    api_key = (shared or {}).get("api_key", settings.sms_api_key).strip()
    sender_id = (shared or {}).get("sender_id", settings.sms_sender_id).strip()
    provider = (shared or {}).get("provider", settings.sms_provider).strip().lower()
    if not (
        settings.integration_sms_enabled
        and settings.sms_base_url.startswith("https://")
        and settings.sms_api_key.strip()
        and settings.sms_sender_id.strip()
    ):
        raise ProviderDeliveryError("SMS provider is not configured", retryable=False)
    if provider == "twilio":
        if ":" not in api_key:
            raise ProviderDeliveryError("Twilio credentials are incomplete", retryable=False)
        account_sid, auth_token = api_key.split(":", 1)
        if (
            not auth_token.strip()
            or not settings.sms_base_url.startswith("https://api.twilio.com/2010-04-01/Accounts/")
            or f"/Accounts/{account_sid}/Messages.json" not in settings.sms_base_url
        ):
            raise ProviderDeliveryError("Twilio endpoint does not match the configured account", retryable=False)
        response = _provider_post(
            base_url,
            auth=(account_sid, auth_token),
            data={
                "To": payload["to"],
                "From": sender_id,
                "Body": payload["body"],
                "StatusCallback": payload["callback_url"],
            },
            headers={"X-OneCore-Delivery-ID": str(delivery_id)},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    else:
        response = _provider_post(
            settings.sms_base_url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "X-OneCore-Delivery-ID": str(delivery_id),
            },
            json={
                "to": payload["to"],
                "from": sender_id,
                "text": payload["body"],
                "client_reference": str(delivery_id),
                "status_callback_url": payload["callback_url"],
            },
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    result = _check_provider_response(response)
    message_id = str(result.get("message_id") or result.get("id") or result.get("sid") or "")[:255]
    status = str(result.get("status") or "accepted").lower()[:40]
    return message_id, status


def _send_whatsapp(payload: dict[str, str], delivery_id: int) -> tuple[str, str]:
    shared = get_shared_provider_credentials("whatsapp_cloud")
    base_url = (shared or {}).get("base_url", settings.whatsapp_base_url).strip()
    token = (shared or {}).get("access_token", (shared or {}).get("token", settings.whatsapp_token)).strip()
    phone_number_id = (shared or {}).get("phone_number_id", settings.whatsapp_phone_number_id).strip()
    if not (
        settings.integration_whatsapp_enabled
        and settings.whatsapp_base_url.startswith("https://graph.facebook.com/")
        and settings.whatsapp_token.strip()
        and settings.whatsapp_phone_number_id.strip()
    ):
        raise ProviderDeliveryError("WhatsApp provider is not configured", retryable=False)
    base = base_url.rstrip("/")
    endpoint = base if base.endswith("/messages") else (
        f"{base}/{phone_number_id}/messages"
    )
    response = _provider_post(
        endpoint,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-OneCore-Delivery-ID": str(delivery_id),
        },
        json={
            "messaging_product": "whatsapp",
            "to": payload["to"].lstrip("+"),
            "type": "text",
            "text": {"body": payload["body"]},
            # Meta echoes this value in its status webhook, binding the receipt
            # to the OneCore delivery without exposing tenant identifiers.
            "biz_opaque_callback_data": payload["callback_token"],
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    result = _check_provider_response(response)
    messages = result.get("messages") if isinstance(result.get("messages"), list) else []
    message_id = str((messages[0] or {}).get("id") or result.get("message_id") or "")[:255] if messages else str(result.get("message_id") or "")[:255]
    return message_id, "accepted"


def _send(row: WorkflowNotificationDelivery, payload: dict[str, str]) -> tuple[str, str]:
    if row.channel == "sms":
        return _send_sms(payload, row.id)
    if row.channel == "whatsapp":
        return _send_whatsapp(payload, row.id)
    raise ProviderDeliveryError("Unsupported workflow notification channel", retryable=False)


def _retry_delay(attempts: int) -> timedelta:
    return timedelta(seconds=min(60 * (2 ** min(max(attempts, 1), 6)), 3600))


def run_workflow_notification_delivery_worker(limit: int = BATCH_SIZE) -> int:
    """Claim a bounded batch, send provider requests, and persist retry/receipt state."""
    engine = _worker_engine()
    SessionLocal = sessionmaker(
        bind=engine, autoflush=False, expire_on_commit=False,
        info={"onecore_runtime_database_role": "onecore_identity_email_worker"},
    )
    processed = 0
    try:
        with SessionLocal() as db:
            _assert_worker_role(db)
            set_verified_branch_scope(db, "*")
            now = datetime.now(timezone.utc)
            rows = (
                db.query(WorkflowNotificationDelivery)
                .filter(
                    or_(
                        and_(
                            WorkflowNotificationDelivery.status == "pending",
                            WorkflowNotificationDelivery.next_attempt_at <= now,
                        ),
                        and_(
                            WorkflowNotificationDelivery.status == "sending",
                            WorkflowNotificationDelivery.updated_at <= now - STALE_SENDING_AFTER,
                        ),
                    )
                )
                .order_by(WorkflowNotificationDelivery.next_attempt_at, WorkflowNotificationDelivery.id)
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
                _assert_worker_role(db)
                set_verified_branch_scope(db, "*")
                row = (
                    db.query(WorkflowNotificationDelivery)
                    .filter(WorkflowNotificationDelivery.id == delivery_id)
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
                    payload = decrypt_workflow_channel_payload(row.payload_ciphertext)
                    provider_message_id, provider_status = _send(row, payload)
                except ProviderDeliveryError as exc:
                    retryable = exc.retryable
                    if retryable and row.attempts >= MAX_ATTEMPTS:
                        row.status = "dead_letter"
                        row.dead_letter_at = now
                    elif not retryable:
                        row.status = "failed"
                    else:
                        row.status = "pending"
                        row.next_attempt_at = now + _retry_delay(row.attempts)
                    row.last_error = type(exc).__name__[:120]
                    row.updated_at = datetime.now(timezone.utc)
                    db.commit()
                    logger.warning(
                        "Workflow %s delivery %s failed (%s)",
                        row.channel, delivery_id, type(exc).__name__,
                    )
                except httpx.RequestError as exc:
                    if row.attempts >= MAX_ATTEMPTS:
                        row.status = "dead_letter"
                        row.dead_letter_at = now
                    else:
                        row.status = "pending"
                        row.next_attempt_at = now + _retry_delay(row.attempts)
                    row.last_error = type(exc).__name__[:120]
                    row.updated_at = datetime.now(timezone.utc)
                    db.commit()
                    logger.warning(
                        "Workflow %s delivery %s had a transient transport error (%s)",
                        row.channel, delivery_id, type(exc).__name__,
                    )
                except Exception as exc:
                    row.status = "failed"
                    row.last_error = type(exc).__name__[:120]
                    row.updated_at = datetime.now(timezone.utc)
                    db.commit()
                    logger.exception(
                        "Workflow %s delivery %s failed permanently",
                        row.channel, delivery_id,
                    )
                else:
                    accepted_at = datetime.now(timezone.utc)
                    if provider_status in {"failed", "undelivered", "rejected"}:
                        row.status = "failed"
                        row.last_error = f"provider_{provider_status}"
                    elif provider_status in {"delivered", "read"}:
                        row.status = "delivered"
                        row.delivered_at = accepted_at
                        row.last_error = ""
                    else:
                        row.status = "accepted"
                        row.last_error = ""
                    row.provider_message_id = provider_message_id
                    row.provider_status = provider_status or "accepted"
                    row.provider_updated_at = accepted_at
                    row.updated_at = accepted_at
                    db.commit()
                processed += 1
        return processed
    finally:
        engine.dispose()
