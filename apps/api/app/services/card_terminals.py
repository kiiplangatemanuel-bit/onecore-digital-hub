"""Configurable server-side card-terminal adapter registry.

Provider secrets are supplied only through ONECORE_CARD_TERMINAL_PROVIDERS.
This adapter defines a documented HMAC/JSON contract; vendor-specific gateways
must implement that contract or ship a dedicated adapter after provider UAT.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
import socket
import time
from decimal import Decimal, InvalidOperation
from urllib.parse import quote, urlparse

import httpx


class CardTerminalError(RuntimeError):
    pass


class CardTerminalNotConfigured(CardTerminalError):
    pass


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


def _resolve_provider_target(config: dict) -> tuple[str, list[str]]:
    """Resolve the approved provider hostname and reject non-public DNS answers."""
    try:
        parsed = urlparse(str(config["base_url"]))
        raw_host = parsed.hostname
        port = parsed.port
    except (KeyError, ValueError):
        raise CardTerminalNotConfigured("Provider URL contains an invalid hostname or port")
    if not raw_host or parsed.scheme != "https" or port not in (None, 443):
        raise CardTerminalNotConfigured("Provider endpoint must use HTTPS on port 443")
    try:
        try:
            ipaddress.ip_address(raw_host)
            host = raw_host.lower()
        except ValueError:
            host = raw_host.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError:
        raise CardTerminalNotConfigured("Provider hostname is invalid")
    try:
        answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise CardTerminalNotConfigured("Provider hostname could not be resolved") from exc
    addresses = sorted({item[4][0].split("%", 1)[0] for item in answers})
    if not addresses:
        raise CardTerminalNotConfigured("Provider hostname has no addresses")
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            raise CardTerminalNotConfigured("Provider hostname returned an invalid IP address")
        if not ip.is_global:
            raise CardTerminalNotConfigured("Provider hostname must resolve only to public IP addresses")
    return host, addresses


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
    host, addresses = _resolve_provider_target(config)
    target = httpx.URL(base + path).copy_with(host=addresses[0])
    try:
        ipaddress.ip_address(host)
        tls_extensions = {}
    except ValueError:
        tls_extensions = {"sni_hostname": host.encode("ascii")}
    try:
        with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
            with client.stream(
                method.upper(), target,
                content=raw if method.upper() != "GET" else None,
                headers={**headers, "Host": host},
                extensions=tls_extensions,
            ) as response:
                if not 200 <= response.status_code < 300:
                    raise CardTerminalError(f"Card provider returned HTTP {response.status_code}")
                body = bytearray()
                for chunk in response.iter_bytes():
                    if len(body) + len(chunk) > 256_000:
                        raise CardTerminalError("Card provider response exceeded the 256 KB limit")
                    body.extend(chunk)
                data = json.loads(bytes(body).decode("utf-8"))
    except CardTerminalError:
        raise
    except (httpx.HTTPError, TimeoutError, OSError) as exc:
        raise CardTerminalError("Card provider request failed; transaction status is unknown") from exc
    except (UnicodeDecodeError, ValueError) as exc:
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


def refund_transaction(provider: str, *, terminal_id: str, original_transaction_id: str,
                       amount: str, currency: str, merchant_reference: str,
                       idempotency_key: str) -> dict:
    """Request a provider-side refund against an original approved terminal transaction."""
    config = provider_config(provider)
    path = str(config.get("refund_path") or "/v1/refunds")
    result = _signed_request(config, "POST", path, {
        "merchant_id": config["merchant_id"],
        "terminal_id": terminal_id,
        "original_transaction_id": original_transaction_id,
        "amount": amount,
        "currency": currency,
        "merchant_reference": merchant_reference,
    }, idempotency_key)
    return _normalise(result)


def get_refund_transaction(provider: str, transaction_id: str) -> dict:
    config = provider_config(provider)
    template = str(config.get("refund_status_path") or "/v1/refunds/{transaction_id}")
    path = template.replace("{transaction_id}", quote(transaction_id, safe=""))
    return _normalise(_signed_request(config, "GET", path))


def verify_webhook(provider: str, raw_body: bytes, supplied_signature: str) -> bool:
    config = provider_config(provider)
    expected = hmac.new(str(config["api_secret"]).encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return bool(supplied_signature) and hmac.compare_digest(expected, supplied_signature)
