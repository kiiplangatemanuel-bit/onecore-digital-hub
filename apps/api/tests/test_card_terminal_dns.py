import pytest

from app.services import card_terminals


def _config():
    return {
        "base_url": "https://gateway.example",
        "allowed_hosts": ["gateway.example"],
        "api_key": "test-key",
        "api_secret": "test-secret",
        "merchant_id": "merchant-1",
    }


def test_card_terminal_request_pins_validated_ip_and_preserves_host_and_sni(monkeypatch):
    monkeypatch.setattr(card_terminals.socket, "getaddrinfo", lambda *args, **kwargs: [
        (2, 1, 6, "", ("93.184.216.34", 443)),
    ])
    captured = {}

    class Response:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def iter_bytes(self):
            yield b'{"transaction_id":"txn-1","status":"approved"}'

    class Client:
        def __init__(self, **kwargs):
            assert kwargs["follow_redirects"] is False
            assert kwargs["trust_env"] is False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def stream(self, method, url, content, headers, extensions):
            captured.update(
                method=method, url=str(url), content=content,
                headers=headers, extensions=extensions,
            )
            return Response()

    monkeypatch.setattr(card_terminals.httpx, "Client", Client)
    result = card_terminals._signed_request(
        _config(), "POST", "/v1/transactions",
        {"amount": "100.00"}, "terminal-idempotency-1",
    )

    assert captured["method"] == "POST"
    assert captured["url"] == "https://93.184.216.34/v1/transactions"
    assert captured["headers"]["Host"] == "gateway.example"
    assert captured["extensions"]["sni_hostname"] == b"gateway.example"
    assert captured["headers"]["Idempotency-Key"] == "terminal-idempotency-1"
    assert result["transaction_id"] == "txn-1"



def test_card_terminal_provider_response_is_size_limited(monkeypatch):
    monkeypatch.setattr(card_terminals.socket, "getaddrinfo", lambda *args, **kwargs: [
        (2, 1, 6, "", ("93.184.216.34", 443)),
    ])

    class Response:
        status_code = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def iter_bytes(self):
            yield b"x" * 256_001

    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def stream(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(card_terminals.httpx, "Client", Client)
    with pytest.raises(card_terminals.CardTerminalError, match="256 KB"):
        card_terminals._signed_request(_config(), "GET", "/v1/transactions/txn-1")

def test_card_terminal_provider_rejects_mixed_public_and_private_dns(monkeypatch):
    monkeypatch.setattr(card_terminals.socket, "getaddrinfo", lambda *args, **kwargs: [
        (2, 1, 6, "", ("93.184.216.34", 443)),
        (2, 1, 6, "", ("10.0.0.12", 443)),
    ])

    with pytest.raises(card_terminals.CardTerminalNotConfigured, match="public IP"):
        card_terminals._resolve_provider_target(_config())


def test_card_terminal_provider_rejects_dns_answers_that_are_all_private(monkeypatch):
    monkeypatch.setattr(card_terminals.socket, "getaddrinfo", lambda *args, **kwargs: [
        (2, 1, 6, "", ("127.0.0.1", 443)),
    ])

    with pytest.raises(card_terminals.CardTerminalNotConfigured, match="public IP"):
        card_terminals._resolve_provider_target(_config())
