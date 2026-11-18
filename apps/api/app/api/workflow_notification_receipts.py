"""Public, token-bound provider receipt callbacks for workflow SMS/WhatsApp."""
import base64
import hashlib
import hmac
import json
import secrets
from urllib.parse import parse_qs
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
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


def _extract_provider_receipt(payload: dict, callback_token: str | None = None):
    """Accept the documented SMS adapter receipt or Meta WhatsApp status webhook."""
    token = str(callback_token or payload.get("callback_token") or "").strip()
    status = str(payload.get("status") or "").strip().lower()
    provider_message_id = str(payload.get("provider_message_id") or payload.get("message_id") or "").strip()
    timestamp = payload.get("timestamp")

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
                        timestamp = item.get("timestamp")
                        break
                if token:
                    break
            if token:
                break

    if not token or len(token) > 256:
        raise HTTPException(400, "Provider receipt is missing its OneCore callback token")
    if not provider_message_id or len(provider_message_id) > 255:
        provider_message_id = ""
    if status not in {"sent", "sending", "accepted", "queued", "submitted", "delivered", "read", "failed", "undelivered", "rejected"}:
        raise HTTPException(422, "Unsupported provider receipt status")
    return token, status, provider_message_id, timestamp


def _twilio_signature(request_url: str, raw_body: bytes, auth_token: str) -> str:
    """Return Twilio's HMAC-SHA1 signature for a form-encoded callback."""
    params = parse_qs(raw_body.decode("utf-8"), keep_blank_values=True)
    material = request_url + "".join(
        key + "".join(sorted(values))
        for key, values in sorted(params.items())
    )
    return base64.b64encode(
        hmac.new(auth_token.encode("utf-8"), material.encode("utf-8"), hashlib.sha1).digest()
    ).decode("ascii")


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


MAX_PROVIDER_RECEIPT_BYTES = 256_000


async def _read_bounded_body(request: Request) -> bytes:
    """Read provider callbacks with a strict cap, including chunked requests."""
    raw_length = request.headers.get("content-length")
    if raw_length is not None:
        try:
            content_length = int(raw_length)
        except (TypeError, ValueError) as exc:
            raise HTTPException(400, "Invalid provider receipt content length") from exc
        if content_length < 0:
            raise HTTPException(400, "Invalid provider receipt content length")
        if content_length > MAX_PROVIDER_RECEIPT_BYTES:
            raise HTTPException(413, "Provider receipt exceeds the 256 KB limit")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_PROVIDER_RECEIPT_BYTES:
            raise HTTPException(413, "Provider receipt exceeds the 256 KB limit")
        body.extend(chunk)
    return bytes(body)


def _receipt_is_stale(row, provider_status: str, event_at: datetime) -> bool:
    """Prevent out-of-order callbacks from replacing a newer provider state."""
    previous = row.provider_updated_at
    if previous is not None and event_at < _receipt_time(previous):
        return True
    # A late queued/sent/accepted callback must never regress a terminal state.
    if row.status in {"delivered", "failed", "cancelled"} and provider_status in {
        "sent", "sending", "accepted", "queued", "submitted",
    }:
        return True
    if row.status == "delivered" and provider_status in {"failed", "undelivered", "rejected"}:
        return True
    if row.status == "failed" and provider_status in {"delivered", "read"}:
        return True
    return False


def _apply_receipt(payload: dict, callback_token: str, db: Session, expected_channel: str):
    token, provider_status, provider_message_id, timestamp = _extract_provider_receipt(
        payload, callback_token
    )
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    set_provider_callback_token_context(db, digest)
    row = db.query(WorkflowNotificationDelivery).filter_by(
        callback_token_hash=digest
    ).with_for_update().first()
    if row is None or row.channel != expected_channel:
        raise HTTPException(404, "Unknown workflow notification receipt token")

    # Expiry is a server-side security boundary. Never trust the provider's
    # event timestamp to decide whether a bearer callback token is still valid.
    received_at = datetime.now(timezone.utc)
    event_at = _receipt_time(timestamp)
    expires_at = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= received_at:
        raise HTTPException(410, "Workflow notification receipt token has expired")
    if row.provider_message_id and provider_message_id and row.provider_message_id != provider_message_id:
        raise HTTPException(409, "Provider message ID does not match the queued delivery")

    if _receipt_is_stale(row, provider_status, event_at):
        return {"accepted": True, "delivery_id": row.id, "status": row.status, "ignored": "stale"}

    set_verified_organization_context(db, row.organization_id)
    set_verified_branch_scope(db, row.branch_id or "*")
    if provider_message_id and not row.provider_message_id:
        row.provider_message_id = provider_message_id
    row.provider_status = provider_status
    row.provider_updated_at = event_at
    if provider_status in {"delivered", "read"}:
        row.status = "delivered"
        row.delivered_at = row.delivered_at or event_at
        row.last_error = ""
    elif provider_status in {"failed", "undelivered", "rejected"}:
        if row.status != "delivered":
            row.status = "failed"
            row.last_error = f"provider_{provider_status}"
    elif row.status not in {"delivered", "failed", "cancelled"}:
        row.status = "accepted"
    row.updated_at = received_at
    delivery_id = row.id
    final_status = row.status
    db.commit()
    return {"accepted": True, "delivery_id": delivery_id, "status": final_status}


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


async def _receive_provider_receipt(
    request: Request, callback_token: str | None, db: Session, expected_channel: str
):
    raw = await _read_bounded_body(request)
    content_type = request.headers.get("content-type", "").lower()
    if "application/x-www-form-urlencoded" in content_type:
        if not callback_token or settings.sms_provider.strip().lower() != "twilio":
            raise HTTPException(415, "Form-encoded SMS receipts are accepted only from the configured Twilio adapter")
        try:
            params = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
        except UnicodeError:
            raise HTTPException(400, "Invalid Twilio receipt body")
        auth_token = settings.sms_api_key.split(":", 1)[1] if ":" in settings.sms_api_key else ""
        signature = request.headers.get("X-Twilio-Signature", "")
        signed_url = (
            settings.workflow_notification_callback_base_url.rstrip("/") + "/" + callback_token
        ) if settings.workflow_notification_callback_base_url.strip() else ""
        expected = _twilio_signature(signed_url, raw, auth_token) if auth_token and signed_url else ""
        if not auth_token or not signature or not hmac.compare_digest(signature, expected):
            raise HTTPException(403, "Twilio receipt signature verification failed")
        payload = {
            "status": (params.get("MessageStatus") or [""])[0],
            "provider_message_id": (params.get("MessageSid") or [""])[0],
        }
        return _apply_receipt(payload, callback_token, db, expected_channel)

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise HTTPException(400, "Invalid provider receipt JSON")
    if not isinstance(payload, dict):
        raise HTTPException(400, "Provider receipt must be a JSON object")

    # Meta signs the raw webhook body with the WhatsApp app secret. SMS
    # generic REST adapters use a random per-delivery token in the callback URL path.
    if "entry" in payload:
        secret = settings.whatsapp_app_secret.strip()
        signature = request.headers.get("X-Hub-Signature-256", "")
        expected = "sha256=" + hmac.new(
            secret.encode("utf-8"), raw, hashlib.sha256
        ).hexdigest() if secret else ""
        if not secret or not signature or not hmac.compare_digest(signature, expected):
            raise HTTPException(403, "WhatsApp provider signature verification failed")
    return _apply_receipt(payload, callback_token, db, expected_channel)


@router.post("/workflow-notifications")
async def receive_whatsapp_receipt(request: Request, db: Session = Depends(get_db)):
    """Receive Meta WhatsApp status callbacks; signatures are mandatory."""
    return await _receive_provider_receipt(request, None, db, "whatsapp")


@router.post("/workflow-notifications/{token}")
async def receive_sms_receipt(
    request: Request,
    token: str = Path(..., min_length=32, max_length=256),
    db: Session = Depends(get_db),
):
    """Receive SMS provider receipts bound to a per-delivery path token."""
    return await _receive_provider_receipt(request, token, db, "sms")
