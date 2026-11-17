"""Configurable server-side card-terminal adapter registry.

Provider secrets are supplied only through ONECORE_CARD_TERMINAL_PROVIDERS.
This adapter defines a documented HMAC/JSON contract; vendor-specific gateways
must implement that contract or ship a dedicated adapter after provider UAT.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener


class CardTerminalError(RuntimeError):
    pass


class CardTerminalNotConfigured(CardTerminalError):
    pass


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


def provider_config(provider: str) -> dict:
    raw = os.getenv("ONECORE_CARD_TERMINAL_PROVIDERS", "").strip()
    if not raw:
        raise CardTerminalNotConfigured("No card-terminal providers are configured")
    try:
        values = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CardTerminalNotConfigured("Card-terminal provider configuration is invalid JSON") from exc
    config = values.get(provider) if isinstance(values, dict) else None
    if not isinstance(config, dict):
        raise CardTerminalNotConfigured("The requested card-terminal provider is not configured")
    base = urlparse(str(config.get("base_url", "")))
    hosts = config.get("allowed_hosts") or []
    try:
        hostname, port = base.hostname, base.port
    except ValueError as exc:
        raise CardTerminalNotConfigured("Provider URL contains an invalid hostname or port") from exc
    allowed = {str(host).lower() for host in hosts} if isinstance(hosts, list) else set()
    if (base.scheme != "https" or not hostname or port not in (None, 443)
            or hostname.lower() not in allowed or base.username or base.password
            or base.query or base.fragment):
        raise CardTerminalNotConfigured("Provider HTTPS host must exactly match its allowed_hosts entry")
    if not config.get("api_key") or not config.get("api_secret") or not config.get("merchant_id"):
        raise CardTerminalNotConfigured("Provider merchant credentials are incomplete")
    return config


def _signed_request(config: dict, method: str, path: str, payload: dict | None = None,
                    idempotency_key: str | None = None) -> dict:
    base = str(config["base_url"]).rstrip("/")
    if not path.startswith("/") or path.startswith("//") or "://" in path:
        raise CardTerminalNotConfigured("Provider path must be a relative absolute-path under the approved host")
    raw = json.dumps(payload or {}, separators=(",", ":"), sort_keys=True).encode("utf-8")
    timestamp = str(int(time.time()))
    signed_message = method.upper().encode("ascii") + b"\n" + path.encode("utf-8") + b"\n" + timestamp.encode("ascii") + b"." + raw
    signature = hmac.new(
        str(config["api_secret"]).encode("utf-8"), signed_message, hashlib.sha256,
    ).hexdigest()
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "X-Merchant-ID": str(config["merchant_id"]),
        "X-API-Key": str(config["api_key"]),
        "X-OneCore-Timestamp": timestamp,
        "X-OneCore-Signature": signature,
    }
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    request = Request(base + path, data=raw if method != "GET" else None,
                      headers=headers, method=method)
    try:
        with build_opener(_RejectRedirects()).open(request, timeout=15) as response:
            data = json.loads(response.read(256_000).decode("utf-8"))
    except HTTPError as exc:
        raise CardTerminalError(f"Card provider returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise CardTerminalError("Card provider request failed; transaction status is unknown") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CardTerminalError("Card provider returned an invalid response") from exc
    if not isinstance(data, dict):
        raise CardTerminalError("Card provider response must be a JSON object")
    return data


def _normalise(data: dict) -> dict:
    status = str(data.get("status", "")).lower()
    if status not in {"pending", "approved", "declined", "cancelled", "failed"}:
        raise CardTerminalError("Card provider returned an unsupported transaction status")
    transaction_id = str(data.get("transaction_id") or "").strip()
    if not transaction_id or len(transaction_id) > 120:
        raise CardTerminalError("Card provider response has no valid transaction_id")
    try:
        amount_value = Decimal(str(data["amount"]))
        if not amount_value.is_finite() or amount_value <= 0:
            raise InvalidOperation
        amount = str(amount_value.quantize(Decimal("0.01")))
    except (KeyError, TypeError, ValueError, InvalidOperation):
        raise CardTerminalError("Card provider response has no valid transaction amount")
    currency = str(data.get("currency") or "").upper()
    if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
        raise CardTerminalError("Card provider response has no valid currency")
    return {
        "transaction_id": transaction_id,
        "status": status,
        "amount": amount,
        "currency": currency,
        "merchant_reference": str(data.get("merchant_reference") or "")[:120],
        "terminal_id": str(data.get("terminal_id") or "")[:100],
        "message": str(data.get("message") or "")[:300],
    }


def create_transaction(provider: str, *, terminal_id: str, amount: str, currency: str,
                       merchant_reference: str, idempotency_key: str) -> dict:
    config = provider_config(provider)
    path = str(config.get("create_path") or "/v1/transactions")
    result = _signed_request(config, "POST", path, {
        "merchant_id": config["merchant_id"],
        "terminal_id": terminal_id,
        "amount": amount,
        "currency": currency,
        "merchant_reference": merchant_reference,
    }, idempotency_key)
    return _normalise(result)


def get_transaction(provider: str, transaction_id: str) -> dict:
    config = provider_config(provider)
    template = str(config.get("status_path") or "/v1/transactions/{transaction_id}")
    path = template.replace("{transaction_id}", quote(transaction_id, safe=""))
    return _normalise(_signed_request(config, "GET", path))


def cancel_transaction(provider: str, transaction_id: str) -> dict:
    config = provider_config(provider)
    template = str(config.get("cancel_path") or "/v1/transactions/{transaction_id}/cancel")
    path = template.replace("{transaction_id}", quote(transaction_id, safe=""))
    return _normalise(_signed_request(
        config, "POST", path, {}, idempotency_key=f"cancel-{transaction_id[:80]}"
    ))


def verify_webhook(provider: str, raw_body: bytes, supplied_signature: str) -> bool:
    config = provider_config(provider)
    expected = hmac.new(str(config["api_secret"]).encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return bool(supplied_signature) and hmac.compare_digest(expected, supplied_signature)
