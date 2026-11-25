"""Tenant-scoped bank adapters.

Only adapters with a reviewed institution contract are registered. The Stanbic
sandbox adapter uses the published OAuth token and mini-statement endpoints;
the request body and response field map are supplied from the bank's subscribed
API specification, never guessed by OneCore.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse

import httpx


STANBIC_KE_MINI_STATEMENT_V1 = "stanbic_ke_mini_statement_v1"
STANBIC_SANDBOX_HOST = "sandbox.connect.stanbicbank.co.ke"
STANBIC_TOKEN_URL = "https://sandbox.connect.stanbicbank.co.ke/api/sandbox/auth/oauth2/token"
STANBIC_STATEMENT_URL = "https://sandbox.connect.stanbicbank.co.ke/api/sandbox/fetchTransactions"


class BankAdapterError(RuntimeError):
    """Safe-to-report bank adapter failure; never contains credentials."""


@dataclass(frozen=True)
class BankTransaction:
    transaction_date: date
    description: str
    reference: str
    amount: Decimal


def _path(value: Any, dotted_path: str) -> Any:
    current = value
    for part in dotted_path.split("."):
        if isinstance(current, list):
            current = current[int(part)]
        elif isinstance(current, dict):
            current = current[part]
        else:
            raise KeyError(dotted_path)
    return current


def _https_url(value: str, expected_host: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.hostname != expected_host or parsed.username or parsed.password:
        raise BankAdapterError("Bank endpoint is not on the registered HTTPS sandbox host")
    return value


class StanbicKenyaMiniStatementAdapter:
    key = STANBIC_KE_MINI_STATEMENT_V1
    capabilities = ("account_mini_statement", "transaction_history")

    def __init__(self, transport: httpx.BaseTransport | None = None, timeout: float = 20.0):
        self._transport = transport
        self._timeout = timeout

    def _client(self) -> httpx.Client:
        return httpx.Client(transport=self._transport, timeout=self._timeout, follow_redirects=False)

    def _token(self, credentials: dict[str, str], config: dict[str, Any]) -> str:
        client_id = credentials.get("client_id", "").strip()
        client_secret = credentials.get("client_secret", "").strip()
        if not client_id or not client_secret:
            raise BankAdapterError("Stanbic sandbox OAuth credentials are missing")
        auth_method = config.get("token_auth_method", "client_secret_basic")
        data = {"grant_type": "client_credentials"}
        scope = str(config.get("scope", "")).strip()
        if scope:
            data["scope"] = scope
        auth = (client_id, client_secret) if auth_method == "client_secret_basic" else None
        if auth_method == "client_secret_post":
            data.update({"client_id": client_id, "client_secret": client_secret})
        elif auth_method != "client_secret_basic":
            raise BankAdapterError("Unsupported Stanbic OAuth client authentication method")
        try:
            with self._client() as client:
                response = client.post(STANBIC_TOKEN_URL, data=data, auth=auth,
                                       headers={"Accept": "application/json"})
                response.raise_for_status()
                payload = response.json()
            token = payload.get("access_token") if isinstance(payload, dict) else None
            if not isinstance(token, str) or not token:
                raise BankAdapterError("Stanbic sandbox token response did not contain an access token")
            return token
        except (httpx.HTTPError, ValueError) as exc:
            raise BankAdapterError("Stanbic sandbox OAuth request failed") from exc

    @staticmethod
    def validate_contract(config: dict[str, Any]) -> None:
        if config.get("adapter_key") != STANBIC_KE_MINI_STATEMENT_V1:
            raise BankAdapterError("Stanbic adapter key does not match this adapter")
        if str(config.get("bank_name", "")).strip().lower() not in {"stanbic", "stanbic bank", "stanbic bank kenya"}:
            raise BankAdapterError("This adapter is registered only for Stanbic Bank Kenya")
        if str(config.get("country", "")).upper() != "KE":
            raise BankAdapterError("Stanbic Kenya adapter requires country KE")
        if config.get("statement_url") not in (None, "", STANBIC_STATEMENT_URL) or config.get("statement_endpoint") not in (None, "", STANBIC_STATEMENT_URL):
            raise BankAdapterError("Stanbic statement endpoint differs from the registered sandbox endpoint")
        if config.get("token_url") not in (None, "", STANBIC_TOKEN_URL) or config.get("token_endpoint") not in (None, "", STANBIC_TOKEN_URL):
            raise BankAdapterError("Stanbic token endpoint differs from the registered sandbox endpoint")
        request_body = config.get("statement_request")
        mapping = config.get("response_mapping")
        if not isinstance(request_body, dict) or not request_body:
            raise BankAdapterError("Supply the request body from the subscribed Stanbic API specification")
        required = {"transaction_date", "description", "reference", "amount"}
        if not isinstance(mapping, dict) or not required.issubset(mapping):
            raise BankAdapterError("Supply transaction_date, description, reference and amount response mappings")

    def fetch_transactions(
        self, credentials: dict[str, str], config: dict[str, Any],
    ) -> list[BankTransaction]:
        self.validate_contract(config)
        token = self._token(credentials, config)
        endpoint = _https_url(STANBIC_STATEMENT_URL, STANBIC_SANDBOX_HOST)
        try:
            with self._client() as client:
                response = client.post(
                    endpoint,
                    json=config["statement_request"],
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                             "Content-Type": "application/json"},
                )
                response.raise_for_status()
                body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise BankAdapterError("Stanbic sandbox statement request failed") from exc
        mapping = config["response_mapping"]
        rows_path = str(config.get("transactions_path", "transactions"))
        try:
            rows = _path(body, rows_path)
            if not isinstance(rows, list):
                raise TypeError(rows_path)
            result = []
            seen = set()
            for row in rows:
                tx_date = date.fromisoformat(str(_path(row, mapping["transaction_date"]))[:10])
                description = str(_path(row, mapping["description"])).strip()
                reference = str(_path(row, mapping["reference"]) or "").strip()
                amount = Decimal(str(_path(row, mapping["amount"])))
                if not description or not amount.is_finite():
                    raise ValueError("invalid transaction")
                fingerprint = (tx_date.isoformat(), reference)
                if reference and fingerprint in seen:
                    continue
                seen.add(fingerprint)
                result.append(BankTransaction(tx_date, description, reference, amount))
            return result
        except (KeyError, IndexError, TypeError, ValueError, InvalidOperation) as exc:
            raise BankAdapterError("Stanbic response did not match the configured API response mapping") from exc



KCB_BUNI_KE_STATEMENT_V1 = "kcb_buni_ke_statement_v1"
KCB_BUNI_TOKEN_URL = "https://uat.buni.kcbgroup.com/token"
KCB_BUNI_ALLOWED_HOSTS = {"uat.buni.kcbgroup.com", "sandbox.buni.kcbgroup.com"}


class KcbBuniStatementAdapter(StanbicKenyaMiniStatementAdapter):
    """KCB BUNI adapter using the official OAuth token flow and portal endpoint."""

    key = KCB_BUNI_KE_STATEMENT_V1
    capabilities = ("account_statement", "transaction_history", "reconciliation_notifications")

    def _token(self, credentials: dict[str, str], config: dict[str, Any]) -> str:
        client_id = credentials.get("client_id", "").strip()
        client_secret = credentials.get("client_secret", "").strip()
        if not client_id or not client_secret:
            raise BankAdapterError("KCB BUNI sandbox OAuth credentials are missing")
        try:
            with self._client() as client:
                response = client.post(
                    KCB_BUNI_TOKEN_URL,
                    data={"grant_type": "client_credentials"},
                    auth=(client_id, client_secret),
                    headers={"Accept": "application/json"},
                )
                response.raise_for_status()
                payload = response.json()
            token = payload.get("access_token") if isinstance(payload, dict) else None
            if not isinstance(token, str) or not token:
                raise BankAdapterError("KCB BUNI token response did not contain an access token")
            return token
        except (httpx.HTTPError, ValueError) as exc:
            raise BankAdapterError("KCB BUNI sandbox OAuth request failed") from exc

    @staticmethod
    def validate_contract(config: dict[str, Any]) -> None:
        if config.get("adapter_key") != KCB_BUNI_KE_STATEMENT_V1:
            raise BankAdapterError("KCB BUNI adapter key does not match this adapter")
        if str(config.get("bank_name", "")).strip().lower() not in {"kcb", "kcb bank", "kcb bank kenya", "kenya commercial bank"}:
            raise BankAdapterError("This adapter is registered only for KCB Bank Kenya")
        if str(config.get("country", "")).upper() != "KE":
            raise BankAdapterError("KCB BUNI adapter requires country KE")
        endpoint = urlparse(str(config.get("statement_url", "")))
        if endpoint.scheme != "https" or endpoint.hostname not in KCB_BUNI_ALLOWED_HOSTS or endpoint.username or endpoint.password:
            raise BankAdapterError("Supply the official HTTPS statement endpoint from the subscribed KCB BUNI API")
        request_body = config.get("statement_request")
        mapping = config.get("response_mapping")
        if not isinstance(request_body, dict) or not request_body:
            raise BankAdapterError("Supply the exact request body from the subscribed KCB BUNI API specification")
        required = {"transaction_date", "description", "reference", "amount"}
        if not isinstance(mapping, dict) or not required.issubset(mapping):
            raise BankAdapterError("Supply transaction_date, description, reference and amount response mappings")

    def fetch_transactions(self, credentials: dict[str, str], config: dict[str, Any]) -> list[BankTransaction]:
        self.validate_contract(config)
        token = self._token(credentials, config)
        endpoint = _https_url(str(config["statement_url"]), urlparse(str(config["statement_url"])).hostname or "")
        try:
            with self._client() as client:
                response = client.post(
                    endpoint,
                    json=config["statement_request"],
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                             "Content-Type": "application/json"},
                )
                response.raise_for_status()
                body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise BankAdapterError("KCB BUNI sandbox statement request failed") from exc
        mapping = config["response_mapping"]
        try:
            rows = _path(body, str(config.get("transactions_path", "transactions")))
            if not isinstance(rows, list):
                raise TypeError("transactions")
            result = []
            seen = set()
            for row in rows:
                tx_date = date.fromisoformat(str(_path(row, mapping["transaction_date"]))[:10])
                description = str(_path(row, mapping["description"])).strip()
                reference = str(_path(row, mapping["reference"]) or "").strip()
                amount = Decimal(str(_path(row, mapping["amount"])))
                if not description or not amount.is_finite():
                    raise ValueError("invalid transaction")
                fingerprint = (tx_date.isoformat(), reference)
                if reference and fingerprint in seen:
                    continue
                seen.add(fingerprint)
                result.append(BankTransaction(tx_date, description, reference, amount))
            return result
        except (KeyError, IndexError, TypeError, ValueError, InvalidOperation) as exc:
            raise BankAdapterError("KCB BUNI response did not match the configured API response mapping") from exc


BANK_ADAPTERS = {
    STANBIC_KE_MINI_STATEMENT_V1: StanbicKenyaMiniStatementAdapter,
    KCB_BUNI_KE_STATEMENT_V1: KcbBuniStatementAdapter,
}


def get_bank_adapter(adapter_key: str, transport: httpx.BaseTransport | None = None):
    adapter_type = BANK_ADAPTERS.get(adapter_key)
    if adapter_type is None:
        return None
    return adapter_type(transport=transport)
