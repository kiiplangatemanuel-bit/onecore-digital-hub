from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services.provider_receipts import (
    MAX_PROVIDER_RECEIPT_BYTES,
    read_bounded_body,
    receipt_is_stale,
)


class _Request:
    def __init__(self, chunks, content_length=None):
        self.headers = {}
        if content_length is not None:
            self.headers["content-length"] = str(content_length)
        self._chunks = chunks

    async def stream(self):
        for chunk in self._chunks:
            yield chunk


def test_provider_receipt_body_accepts_bounded_chunked_payload():
    import asyncio
    body = asyncio.run(read_bounded_body(_Request([b'{"status":', b'"delivered"}'])))
    assert body == b'{"status":"delivered"}'


def test_provider_receipt_body_rejects_oversized_content_length_before_reading():
    request = _Request([], content_length=MAX_PROVIDER_RECEIPT_BYTES + 1)
    import asyncio
    with pytest.raises(HTTPException) as error:
        asyncio.run(read_bounded_body(request))
    assert error.value.status_code == 413


def test_provider_receipt_body_rejects_oversized_chunked_payload():
    request = _Request([b"x" * MAX_PROVIDER_RECEIPT_BYTES, b"x"])
    import asyncio
    with pytest.raises(HTTPException) as error:
        asyncio.run(read_bounded_body(request))
    assert error.value.status_code == 413


def test_provider_receipt_body_rejects_invalid_content_length():
    request = _Request([], content_length="not-a-number")
    import asyncio
    with pytest.raises(HTTPException) as error:
        asyncio.run(read_bounded_body(request))
    assert error.value.status_code == 400


def test_older_receipt_cannot_replace_newer_provider_status():
    now = datetime.now(timezone.utc)
    row = SimpleNamespace(status="delivered", provider_updated_at=now)
    assert receipt_is_stale(row, "sent", now - timedelta(seconds=10)) is True
    assert receipt_is_stale(row, "accepted", now + timedelta(seconds=1)) is True


def test_terminal_receipt_cannot_be_regressed_by_late_nonterminal_status():
    now = datetime.now(timezone.utc)
    row = SimpleNamespace(status="delivered", provider_updated_at=now - timedelta(seconds=1))
    assert receipt_is_stale(row, "queued", now) is True
    assert receipt_is_stale(row, "failed", now) is True
    assert receipt_is_stale(row, "read", now) is False


def test_failed_receipt_cannot_be_reopened_by_late_delivery_status():
    now = datetime.now(timezone.utc)
    row = SimpleNamespace(status="failed", provider_updated_at=now - timedelta(seconds=1))
    assert receipt_is_stale(row, "delivered", now) is True

def test_advanced_delivery_receipt_is_not_rejected_for_small_provider_clock_skew():
    now = datetime.now(timezone.utc)
    row = SimpleNamespace(status="accepted", provider_status="accepted", provider_updated_at=now)
    assert receipt_is_stale(row, "delivered", now - timedelta(seconds=2)) is False
    assert receipt_is_stale(row, "queued", now - timedelta(seconds=2)) is True
