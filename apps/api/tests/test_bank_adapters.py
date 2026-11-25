from datetime import date
import json

import httpx
import pytest

from app.services.bank_adapters import (
    BankAdapterError, STANBIC_KE_MINI_STATEMENT_V1, STANBIC_STATEMENT_URL, KCB_BUNI_TOKEN_URL, KCB_BUNI_KE_STATEMENT_V1, KcbBuniStatementAdapter,
    STANBIC_TOKEN_URL, StanbicKenyaMiniStatementAdapter,
)


def _config():
    return {
        "adapter_key": STANBIC_KE_MINI_STATEMENT_V1,
        "bank_name": "Stanbic Bank Kenya",
        "country": "KE",
        "connection_mode": "api",
        "statement_request": {"accountNumber": "SANDBOX-001"},
        "response_mapping": {
            "transaction_date": "bookingDate",
            "description": "narrative",
            "reference": "transactionReference",
            "amount": "signedAmount",
        },
        "transactions_path": "data.transactions",
    }


def test_stanbic_adapter_obtains_oauth_and_normalizes_transactions():
    calls = []

    def handler(request):
        calls.append(request)
        if request.url == httpx.URL(STANBIC_TOKEN_URL):
            return httpx.Response(200, json={"access_token": "test-token", "expires_in": 3600})
        assert request.url == httpx.URL(STANBIC_STATEMENT_URL)
        assert request.headers["Authorization"] == "Bearer test-token"
        assert json.loads(request.content) == {"accountNumber": "SANDBOX-001"}
        return httpx.Response(200, json={"data": {"transactions": [
            {"bookingDate": "2026-11-20", "narrative": "Customer receipt", "transactionReference": "TX-1", "signedAmount": "1500.00"},
            {"bookingDate": "2026-11-20", "narrative": "Customer receipt duplicate", "transactionReference": "TX-1", "signedAmount": "1500.00"},
            {"bookingDate": "2026-11-21", "narrative": "Supplier payment", "transactionReference": "TX-2", "signedAmount": "-250.00"},
        ]}})

    adapter = StanbicKenyaMiniStatementAdapter(transport=httpx.MockTransport(handler))
    rows = adapter.fetch_transactions(
        {"client_id": "sandbox-client", "client_secret": "sandbox-secret"}, _config()
    )
    assert len(calls) == 2
    assert rows[0].transaction_date == date(2026, 11, 20)
    assert rows[0].amount == 1500
    assert rows[1].amount == -250
    assert rows[1].reference == "TX-2"


def test_stanbic_adapter_rejects_wrong_bank_or_unregistered_endpoint():
    config = _config()
    config["bank_name"] = "Another Bank"
    with pytest.raises(BankAdapterError):
        StanbicKenyaMiniStatementAdapter.validate_contract(config)
    config = _config()
    config["statement_endpoint"] = "https://attacker.example/steal"
    with pytest.raises(BankAdapterError):
        StanbicKenyaMiniStatementAdapter.validate_contract(config)


def test_stanbic_adapter_requires_bank_issued_payload_and_response_map():
    config = _config()
    config.pop("statement_request")
    with pytest.raises(BankAdapterError):
        StanbicKenyaMiniStatementAdapter.validate_contract(config)


def test_stanbic_adapter_never_follows_redirects_or_returns_token_in_error():
    def handler(request):
        if request.url == httpx.URL(STANBIC_TOKEN_URL):
            return httpx.Response(200, json={"access_token": "secret-token"})
        return httpx.Response(302, headers={"Location": "https://attacker.example"})
    adapter = StanbicKenyaMiniStatementAdapter(transport=httpx.MockTransport(handler))
    with pytest.raises(BankAdapterError) as error:
        adapter.fetch_transactions({"client_id": "client", "client_secret": "secret"}, _config())
    assert "secret-token" not in str(error.value)



def test_kcb_buni_adapter_uses_documented_oauth_and_registered_uat_host():
    calls = []

    def handler(request):
        calls.append(request)
        if request.url == httpx.URL(KCB_BUNI_TOKEN_URL):
            assert request.headers["Authorization"].startswith("Basic ")
            assert request.content.decode() == "grant_type=client_credentials"
            return httpx.Response(200, json={"access_token": "kcb-test-token", "expires_in": 3600})
        assert request.url.host == "uat.buni.kcbgroup.com"
        assert request.headers["Authorization"] == "Bearer kcb-test-token"
        return httpx.Response(200, json={"transactions": [
            {"date": "2026-11-22", "memo": "Bank credit", "ref": "KCB-1", "amount": "900.00"}
        ]})

    config = {
        "adapter_key": KCB_BUNI_KE_STATEMENT_V1,
        "bank_name": "KCB Bank Kenya",
        "country": "KE",
        "statement_url": "https://uat.buni.kcbgroup.com/api/statement",
        "statement_request": {"account": "TEST-ACCOUNT"},
        "response_mapping": {
            "transaction_date": "date", "description": "memo",
            "reference": "ref", "amount": "amount",
        },
    }
    adapter = KcbBuniStatementAdapter(transport=httpx.MockTransport(handler))
    rows = adapter.fetch_transactions({"client_id": "key", "client_secret": "secret"}, config)
    assert len(calls) == 2
    assert rows[0].reference == "KCB-1"
    assert rows[0].amount == 900


def test_kcb_buni_adapter_rejects_non_bank_endpoint():
    config = {
        "adapter_key": KCB_BUNI_KE_STATEMENT_V1,
        "bank_name": "KCB", "country": "KE",
        "statement_url": "https://attacker.example/api/statement",
        "statement_request": {"account": "TEST"},
        "response_mapping": {
            "transaction_date": "date", "description": "memo",
            "reference": "ref", "amount": "amount",
        },
    }
    with pytest.raises(BankAdapterError):
        KcbBuniStatementAdapter.validate_contract(config)
