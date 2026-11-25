"""SSRF-resistant outbound HTTP for configured external providers."""
import ipaddress
import socket
from urllib.parse import urlsplit

import httpx


class ProviderDeliveryError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


MAX_PROVIDER_RESPONSE_BYTES = 256_000


def safe_provider_request(method: str, url: str, **request_kwargs) -> httpx.Response:
    """Send a bounded HTTPS request to a DNS-validated public provider IP.

    Pinning the validated address prevents DNS rebinding between validation and
    connection. The original Host header and TLS SNI preserve certificate and
    virtual-host verification. Redirects and environment proxies are disabled
    so credentials and message content cannot be forwarded elsewhere.
    """
    try:
        parsed = urlsplit(url)
        port = parsed.port
        raw_host = parsed.hostname
    except ValueError as exc:
        raise ProviderDeliveryError("Provider endpoint is invalid", retryable=False) from exc
    if (
        parsed.scheme != "https" or not raw_host or port not in (None, 443)
        or parsed.username or parsed.password or parsed.fragment
    ):
        raise ProviderDeliveryError("Provider endpoint must be an HTTPS public origin on port 443", retryable=False)
    try:
        try:
            ipaddress.ip_address(raw_host)
            host = raw_host.lower()
        except ValueError:
            host = raw_host.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ProviderDeliveryError("Provider hostname is invalid", retryable=False) from exc
    try:
        answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ProviderDeliveryError("Provider hostname could not be resolved", retryable=True) from exc
    addresses = sorted({item[4][0].split("%", 1)[0] for item in answers})
    if not addresses:
        raise ProviderDeliveryError("Provider hostname has no addresses", retryable=True)
    for address in addresses:
        try:
            parsed_ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise ProviderDeliveryError("Provider hostname returned an invalid IP address", retryable=False) from exc
        if not parsed_ip.is_global:
            raise ProviderDeliveryError("Provider hostname must resolve only to public IP addresses", retryable=False)

    target = httpx.URL(url).copy_with(host=addresses[0])
    headers = dict(request_kwargs.pop("headers", {}) or {})
    headers["Host"] = host
    extensions = {}
    try:
        ipaddress.ip_address(host)
    except ValueError:
        extensions["sni_hostname"] = host.encode("ascii")
    try:
        with httpx.Client(
            timeout=httpx.Timeout(20, connect=8.0),
            follow_redirects=False,
            trust_env=False,
        ) as client:
            with client.stream(
                method.upper(), target, headers=headers, extensions=extensions, **request_kwargs,
            ) as response:
                body = bytearray()
                for chunk in response.iter_bytes():
                    if len(body) + len(chunk) > MAX_PROVIDER_RESPONSE_BYTES:
                        raise ProviderDeliveryError("Provider response exceeded the 256 KB limit", retryable=False)
                    body.extend(chunk)
                return httpx.Response(
                    status_code=response.status_code,
                    headers=response.headers,
                    content=bytes(body),
                    request=response.request,
                )
    except ProviderDeliveryError:
        raise
    except httpx.RequestError:
        raise


def _response_payload(response: httpx.Response) -> dict:
    try:
        value = response.json()
    except ValueError:
        value = {}
    return value if isinstance(value, dict) else {}


def check_provider_response(response: httpx.Response) -> dict:
    """Accept only 2xx provider responses; classify transient status codes."""
    if not 200 <= response.status_code < 300:
        retryable = response.status_code in {408, 425, 429} or response.status_code >= 500
        raise ProviderDeliveryError(
            f"Provider returned HTTP {response.status_code}",
            retryable=retryable,
        )
    return _response_payload(response)


def safe_provider_post(url: str, **request_kwargs) -> httpx.Response:
    return safe_provider_request('POST', url, **request_kwargs)


def safe_provider_get(url: str, **request_kwargs) -> httpx.Response:
    return safe_provider_request('GET', url, **request_kwargs)
