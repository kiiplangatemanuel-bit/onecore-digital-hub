"""Read-only DNS and TLS diagnostics for verified customer hostnames."""
from __future__ import annotations

import ipaddress
import re
import socket
import ssl


def _normalize_hostname(hostname: str) -> str:
    value = (hostname or "").strip().rstrip(".").encode("idna").decode("ascii").lower()
    try:
        ipaddress.ip_address(value)
    except ValueError:
        pass
    else:
        raise ValueError("Provide a DNS hostname, not an IP address.")
    if len(value) > 253 or not value or "/" in value or ":" in value or "@" in value:
        raise ValueError("Provide a valid DNS hostname, not a URL or IP address.")
    labels = value.split(".")
    if len(labels) < 2 or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", item) for item in labels):
        raise ValueError("Provide a fully qualified DNS hostname.")
    return value


def diagnose_hosting(hostname: str) -> dict:
    """Inspect DNS and HTTPS certificate state. Never changes DNS or hosting config."""
    host = _normalize_hostname(hostname)
    result = {"hostname": host, "mode": "read_only", "dns": {}, "tls": {"status": "not_checked"}, "warnings": []}
    try:
        import dns.resolver
        resolver = dns.resolver.Resolver(configure=True)
        resolver.timeout = 2
        resolver.lifetime = 4
        for record_type in ("A", "AAAA", "CNAME", "TXT"):
            try:
                answers = resolver.resolve(host, record_type, lifetime=4)
                if record_type == "TXT":
                    values = [b"".join(item.strings).decode("utf-8", "replace")[:200] for item in answers]
                else:
                    values = [str(item).rstrip(".") for item in answers]
                result["dns"][record_type] = values
            except Exception as exc:
                result["dns"][record_type] = []
                if type(exc).__name__ not in {"NoAnswer", "NXDOMAIN"}:
                    result["warnings"].append(f"{record_type} lookup: {type(exc).__name__}")
    except Exception as exc:
        result["warnings"].append(f"DNS resolver unavailable: {type(exc).__name__}")

    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        public_addresses = sorted({item[4][0] for item in addresses if ipaddress.ip_address(item[4][0]).is_global})
        if not public_addresses:
            result["tls"] = {"status": "blocked_non_public_resolution"}
            result["warnings"].append("TLS probe blocked because the hostname did not resolve to a public address.")
            return result
        context = ssl.create_default_context()
        with socket.create_connection((public_addresses[0], 443), timeout=5) as raw:
            with context.wrap_socket(raw, server_hostname=host) as secure:
                cert = secure.getpeercert()
                result["tls"] = {
                    "status": "valid", "version": secure.version(),
                    "subject": cert.get("subject", []),
                    "not_after": cert.get("notAfter"),
                    "issuer": cert.get("issuer", []),
                }
    except ssl.SSLCertVerificationError as exc:
        result["tls"] = {"status": "certificate_error", "error": type(exc).__name__}
    except (OSError, ssl.SSLError) as exc:
        result["tls"] = {"status": "unavailable", "error": type(exc).__name__}
    except Exception as exc:
        result["tls"] = {"status": "unavailable", "error": type(exc).__name__}
    return result
