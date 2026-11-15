"""Public, token-bound provider receipt callbacks for workflow SMS/WhatsApp."""
import hashlib
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.models import WorkflowNotificationDelivery
from app.core.security import (
    set_provider_callback_token_context,
    set_verified_branch_scope,
    set_verified_organization_context,
)

router = APIRouter(prefix="/api/v1/provider-callbacks", tags=["provider-callbacks"])


def _extract_provider_receipt(payload: dict, query_token: str | None = None) -> tuple[str, str, str, str]:
    """Accept the documented SMS adapter receipt or Meta WhatsApp status webhook."""
    token = str(query_token or payload.get("callback_token") or "").strip()
    status = str(payload.get("status") or "").strip().lower()
    provider_message_id = str(payload.get("provider_message_id") or payload.get("message_id") or "").strip()

    if not token:
        for entry in payload.get("entry", []) if isinstance(payload.get("entry"), list) else []:
            for change in entry.get("changes", []) if isinstance(entry, dict) and isinstance(entry.get("changes"), list) else []:
                value = change.get("value", {}) if isinstance(change, dict) else {}
                statuses = value.get("statuses", []) if isinstance(value, dict) else []
                for item in statuses if isinstance(statuses, list) else []:
                    if not isinstance(item, dict):
                        continue
                    token = str(item.get("biz_opaque_callback_data") or "").strip()
                    if token:
                        status = str(item.get("status") or "").strip().lower()
                        provider_message_id = str(item.get("id") or "").strip()
                        break
                if token:
                    break
            if token:
                break

    if not token or len(token) > 256:
        raise HTTPException(400, "Provider receipt is missing its OneCore callback token")
    if not provider_message_id or len(provider_message_id) > 255:
        # Some compatible SMS adapters omit IDs; the unguessable callback token
        # remains the primary correlation key.
        provider_message_id = ""
    if status not in {"sent", "accepted", "queued", "submitted", "delivered", "read", "failed", "undelivered", "rejected"}:
        raise HTTPException(422, "Unsupported provider receipt status")
    return token, status, provider_message_id, status


def _receipt_time(value) -> datetime:
    try:
        if value is not None:
            if isinstance(value, (int, float)):
                return datetime.fromtimestamp(value, tz=timezone.utc)
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError, OverflowError):
        pass
    return datetime.now(timezone.utc)


@router.get("/workflow-notifications", response_class=PlainTextResponse)
def verify_whatsapp_webhook(
    mode: str | None = Query(None, alias="hub.mode"),
    verify_token: str | None = Query(None, alias="hub.verify_token"),
    challenge: str | None = Query(None, alias="hub.challenge"),
):
    """Meta WhatsApp webhook subscription verification handshake."""
    if (
        mode != "subscribe"
        or not settings.whatsapp_webhook_verify_token
        or not verify_token
        or not secrets.compare_digest(verify_token, settings.whatsapp_webhook_verify_token)
        or not challenge
    ):
        raise HTTPException(403, "WhatsApp webhook verification failed")
    return PlainTextResponse(challenge)


@router.post("/workflow-notifications")
def receive_workflow_notification_receipt(
    payload: dict = Body(...),
    token: str | None = Query(None),
    db: Session = Depends(get_db),
):
    """Update one delivery using its unguessable per-message callback token."""
    callback_token, provider_status, provider_message_id, _ = _extract_provider_receipt(payload, token)
    digest = hashlib.sha256(callback_token.encode("utf-8")).hexdigest()
    set_provider_callback_token_context(db, digest)
    row = db.query(WorkflowNotificationDelivery).filter_by(
        callback_token_hash=digest
    ).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Unknown workflow notification receipt token")

    now = _receipt_time(payload.get("timestamp"))
    if row.expires_at and row.expires_at <= now:
        raise HTTPException(410, "Workflow notification receipt token has expired")
    if row.provider_message_id and provider_message_id and row.provider_message_id != provider_message_id:
        raise HTTPException(409, "Provider message ID does not match the queued delivery")

    set_verified_organization_context(db, row.organization_id)
    set_verified_branch_scope(db, row.branch_id or "*")
    if provider_message_id and not row.provider_message_id:
        row.provider_message_id = provider_message_id
    row.provider_status = provider_status
    row.provider_updated_at = now
    if provider_status in {"delivered", "read"}:
        row.status = "delivered"
        row.delivered_at = row.delivered_at or now
        row.last_error = ""
    elif provider_status in {"failed", "undelivered", "rejected"}:
        if row.status != "delivered":
            row.status = "failed"
            row.last_error = f"provider_{provider_status}"
    elif row.status not in {"delivered", "failed", "cancelled"}:
        row.status = "accepted"
    row.updated_at = now
    delivery_id = row.id
    final_status = row.status
    db.commit()
    return {"accepted": True, "delivery_id": delivery_id, "status": final_status}
