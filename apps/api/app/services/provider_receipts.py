"""Bounded, monotonic handling of external provider delivery receipts."""
from datetime import datetime, timezone

from fastapi import HTTPException

MAX_PROVIDER_RECEIPT_BYTES = 256_000


def receipt_time(value) -> datetime:
    try:
        if value is not None:
            if isinstance(value, (int, float)):
                return datetime.fromtimestamp(value, tz=timezone.utc)
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError, OverflowError):
        pass
    return datetime.now(timezone.utc)


async def read_bounded_body(request) -> bytes:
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


def receipt_is_stale(row, provider_status: str, event_at: datetime) -> bool:
    """Prevent out-of-order callbacks from replacing a newer provider state."""
    previous = row.provider_updated_at
    previous_status = str(getattr(row, "provider_status", "") or "").lower()
    status_rank = {
        "sending": 0, "sent": 1, "accepted": 1, "queued": 1, "submitted": 1,
        "delivered": 3, "failed": 3, "undelivered": 3, "rejected": 3, "read": 4,
    }
    # The worker records its local acceptance timestamp before the provider
    # callback may arrive. Allow a higher-progress receipt even if the
    # provider's clock is a little behind that local timestamp.
    if (
        previous is not None
        and event_at < receipt_time(previous)
        and status_rank.get(provider_status, 0) <= status_rank.get(previous_status, 0)
    ):
        return True
    if row.status in {"delivered", "failed", "cancelled"} and provider_status in {
        "sent", "sending", "accepted", "queued", "submitted",
    }:
        return True
    if row.status == "delivered" and provider_status in {"failed", "undelivered", "rejected"}:
        return True
    if row.status == "failed" and provider_status in {"delivered", "read"}:
        return True
    return False
