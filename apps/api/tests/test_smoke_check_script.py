from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from scripts.smoke_check import SmokeCheckError, run_smoke_checks


class FakeResponse:
    def __init__(self, status: int, payload: dict, headers: dict | None = None):
        self.status = status
        self.headers = headers or {}
        self._body = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit: int):
        return self._body


SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "x-request-id": "smoke-test-request",
    "content-security-policy": "default-src 'self'",
}


def test_smoke_checks_liveness_readiness_and_unauthenticated_boundary():
    responses = [
        FakeResponse(200, {"status": "ok", "service": "onecore-api"}, SECURITY_HEADERS),
        FakeResponse(200, {"status": "ready", "service": "onecore-api"}),
        FakeResponse(401, {"detail": "Not authenticated"}),
    ]
    requested = []

    def fake_urlopen(request, timeout):
        requested.append((request.full_url, request.get_header("Authorization"), timeout))
        return responses.pop(0)

    with patch("scripts.smoke_check.urlopen", side_effect=fake_urlopen):
        passed = run_smoke_checks("http://127.0.0.1:8000", timeout=3)

    assert passed == [
        "API liveness and response security headers",
        "Database and tenant-security readiness",
        "Unauthenticated API boundary",
    ]
    assert [item[0] for item in requested] == [
        "http://127.0.0.1:8000/health",
        "http://127.0.0.1:8000/ready",
        "http://127.0.0.1:8000/api/v1/auth/me",
    ]
    assert all(auth is None for _, auth, _ in requested)
    assert all(timeout == 3 for _, _, timeout in requested)


@pytest.mark.parametrize(
    ("payload", "headers", "message"),
    [
        ({"status": "ok", "service": "onecore-api"}, {}, "security header"),
        ({"status": "degraded", "service": "onecore-api"}, SECURITY_HEADERS, "payload"),
    ],
)
def test_smoke_checks_fail_closed_when_health_contract_is_invalid(payload, headers, message):
    with patch("scripts.smoke_check.urlopen", return_value=FakeResponse(200, payload, headers)):
        with pytest.raises(SmokeCheckError, match=message):
            run_smoke_checks("https://api.example.test")


def test_smoke_checks_reject_unready_database_security_boundary():
    responses = [
        FakeResponse(200, {"status": "ok", "service": "onecore-api"}, SECURITY_HEADERS),
        FakeResponse(503, {"detail": "Service dependencies or tenant-security controls are not ready"}),
    ]
    with patch("scripts.smoke_check.urlopen", side_effect=responses):
        with pytest.raises(SmokeCheckError, match=r"/ready: expected HTTP 200, received HTTP 503"):
            run_smoke_checks("https://api.example.test")


def test_smoke_checks_reject_an_open_unauthenticated_identity_endpoint():
    responses = [
        FakeResponse(200, {"status": "ok", "service": "onecore-api"}, SECURITY_HEADERS),
        FakeResponse(200, {"status": "ready", "service": "onecore-api"}),
        FakeResponse(200, {"id": 1, "email": "unexpected@example.test"}),
    ]
    with patch("scripts.smoke_check.urlopen", side_effect=responses):
        with pytest.raises(SmokeCheckError, match="must be denied"):
            run_smoke_checks("https://api.example.test")


@pytest.mark.parametrize(
    "url",
    [
        "api.example.test",
        "ftp://api.example.test",
        "https://user:password@api.example.test",
        "https://api.example.test/api/v1",
        "https://api.example.test?token=secret",
    ],
)
def test_smoke_checks_reject_unsafe_or_ambiguous_base_urls(url):
    with pytest.raises(SmokeCheckError):
        run_smoke_checks(url)
