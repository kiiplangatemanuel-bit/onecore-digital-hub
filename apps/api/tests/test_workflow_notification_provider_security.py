import pytest

from app.services import provider_http as worker


def test_provider_request_pins_public_ip_and_preserves_host_and_sni(monkeypatch):
    monkeypatch.setattr(worker.socket, "getaddrinfo", lambda *args, **kwargs: [
        (2, 1, 6, "", ("93.184.216.34", 443)),
    ])
    captured = {}

    class Response:
        status_code = 200
        headers = {"content-type": "application/json"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        @property
        def request(self):
            return None

        def iter_bytes(self):
            yield b'{"id":"message-1"}'

    class Client:
        def __init__(self, **kwargs):
            assert kwargs["follow_redirects"] is False
            assert kwargs["trust_env"] is False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def stream(self, method, url, headers, extensions, **kwargs):
            captured.update(method=method, url=str(url), headers=headers, extensions=extensions, kwargs=kwargs)
            return Response()

    monkeypatch.setattr(worker.httpx, "Client", Client)
    response = worker.safe_provider_post(
        "https://gateway.example/v1/messages",
        headers={"Authorization": "Bearer test-secret"},
        json={"to": "+254700000000"},
    )

    assert response.status_code == 200
    assert response.json() == {"id": "message-1"}
    assert captured["url"] == "https://93.184.216.34/v1/messages"
    assert captured["headers"]["Host"] == "gateway.example"
    assert captured["extensions"]["sni_hostname"] == b"gateway.example"
    assert captured["kwargs"]["json"] == {"to": "+254700000000"}


def test_provider_request_rejects_mixed_public_and_private_dns(monkeypatch):
    monkeypatch.setattr(worker.socket, "getaddrinfo", lambda *args, **kwargs: [
        (2, 1, 6, "", ("93.184.216.34", 443)),
        (2, 1, 6, "", ("10.0.0.8", 443)),
    ])
    with pytest.raises(worker.ProviderDeliveryError, match="public IP"):
        worker.safe_provider_post("https://gateway.example/messages")


@pytest.mark.parametrize("url", [
    "http://gateway.example/messages",
    "https://user:password@gateway.example/messages",
    "https://gateway.example:8443/messages",
    "https://gateway.example/messages#fragment",
])
def test_provider_request_rejects_unsafe_endpoint_shape(monkeypatch, url):
    monkeypatch.setattr(worker.socket, "getaddrinfo", lambda *args, **kwargs: [
        (2, 1, 6, "", ("93.184.216.34", 443)),
    ])
    with pytest.raises(worker.ProviderDeliveryError, match="HTTPS public origin"):
        worker.safe_provider_post(url)


def test_provider_request_caps_response_body(monkeypatch):
    monkeypatch.setattr(worker.socket, "getaddrinfo", lambda *args, **kwargs: [
        (2, 1, 6, "", ("93.184.216.34", 443)),
    ])

    class Response:
        status_code = 200
        headers = {}
        request = None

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

    monkeypatch.setattr(worker.httpx, "Client", Client)
    with pytest.raises(worker.ProviderDeliveryError, match="256 KB"):
        worker.safe_provider_post("https://gateway.example/messages")
