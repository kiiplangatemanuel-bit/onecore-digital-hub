#!/usr/bin/env python3
"""Non-destructive OneCore API smoke checks for an explicitly supplied environment.

Checks liveness, database/security readiness, baseline response security headers,
and the unauthenticated authentication boundary. This script never logs response
bodies, credentials, tokens, or environment variable values.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class SmokeCheckError(RuntimeError):
    """A safe, operator-readable smoke-check failure."""


def _validate_base_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise SmokeCheckError("Base URL must be an absolute HTTP(S) URL.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise SmokeCheckError("Base URL must not contain credentials, query parameters, or fragments.")
    if parsed.path not in {"", "/"}:
        raise SmokeCheckError("Base URL must identify the API origin, without a path prefix.")
    return value.strip().rstrip("/")


def _get(base_url: str, path: str, timeout: float) -> tuple[int, Any, bytes]:
    request = Request(
        f"{base_url}{path}",
        headers={"Accept": "application/json", "User-Agent": "OneCore-SmokeCheck/1.0"},
        method="GET",
    )
    try:
        response = urlopen(request, timeout=timeout)
    except HTTPError as error:
        response = error
    except (URLError, TimeoutError, OSError) as error:
        raise SmokeCheckError(f"{path}: request could not reach the service ({type(error).__name__}).") from None
    try:
        with response:
            status = int(response.status)
            headers = response.headers
            body = response.read(64 * 1024)
            return status, headers, body
    except (OSError, ValueError) as error:
        raise SmokeCheckError(f"{path}: response could not be read ({type(error).__name__}).") from None


def run_smoke_checks(base_url: str, timeout: float = 8.0) -> list[str]:
    """Run safe, read-only checks and return passed check labels."""
    base = _validate_base_url(base_url)
    if timeout <= 0 or timeout > 60:
        raise SmokeCheckError("Timeout must be greater than 0 and no more than 60 seconds.")

    passed: list[str] = []
    status, headers, body = _get(base, "/health", timeout)
    if status != 200:
        raise SmokeCheckError(f"/health: expected HTTP 200, received HTTP {status}.")
    try:
        health = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise SmokeCheckError("/health: response was not valid JSON.") from None
    if not isinstance(health, dict) or health.get("status") != "ok" or health.get("service") != "onecore-api":
        raise SmokeCheckError("/health: service identity or liveness payload did not match.")
    for name, expected in (
        ("x-content-type-options", "nosniff"),
        ("x-frame-options", "DENY"),
    ):
        if headers.get(name) != expected:
            raise SmokeCheckError(f"/health: required security header {name} is missing or incorrect.")
    if not headers.get("x-request-id"):
        raise SmokeCheckError("/health: request correlation header is missing.")
    if not headers.get("content-security-policy"):
        raise SmokeCheckError("/health: Content-Security-Policy header is missing.")
    passed.append("API liveness and response security headers")

    status, _, body = _get(base, "/ready", timeout)
    if status != 200:
        raise SmokeCheckError(f"/ready: expected HTTP 200, received HTTP {status}.")
    try:
        ready = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise SmokeCheckError("/ready: response was not valid JSON.") from None
    if not isinstance(ready, dict) or ready.get("status") != "ready" or ready.get("service") != "onecore-api":
        raise SmokeCheckError("/ready: database/security readiness payload did not match.")
    passed.append("Database and tenant-security readiness")

    status, _, _ = _get(base, "/api/v1/auth/me", timeout)
    if status not in {401, 403}:
        raise SmokeCheckError(
            f"/api/v1/auth/me: unauthenticated request must be denied with HTTP 401/403, received HTTP {status}."
        )
    passed.append("Unauthenticated API boundary")

    return passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url",
        default=os.environ.get("ONECORE_SMOKE_BASE_URL"),
        help="API origin (or set ONECORE_SMOKE_BASE_URL); no credentials or path prefix.",
    )
    parser.add_argument("--timeout", type=float, default=8.0, help="Per-request timeout in seconds (default: 8).")
    args = parser.parse_args(argv)
    if not args.base_url:
        parser.error("provide --base-url or set ONECORE_SMOKE_BASE_URL")
    try:
        checks = run_smoke_checks(args.base_url, args.timeout)
    except SmokeCheckError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    for check in checks:
        print(f"PASS: {check}")
    print(f"Smoke checks passed: {len(checks)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
