import pytest
from fastapi import HTTPException

from app.api.website import _host


def test_custom_domain_is_normalized_and_idna_safe():
    assert _host("HTTPS://WWW.Example.CO.KE/") == "www.example.co.ke"
    assert _host("shop.example.com") == "shop.example.com"


@pytest.mark.parametrize("hostname", ["onecore.co.ke", "www.onecore.co.ke", "api.onecore.co.ke"])
def test_onecore_domains_are_reserved(hostname):
    with pytest.raises(HTTPException) as error:
        _host(hostname)
    assert error.value.status_code == 409


@pytest.mark.parametrize("hostname", ["not a domain", "localhost", "example", "-bad.example.com", "example.com:8080"])
def test_invalid_or_non_public_domains_are_rejected(hostname):
    with pytest.raises(HTTPException):
        _host(hostname)


def test_website_routes_are_registered():
    from app.main import app
    paths = app.openapi()["paths"]
    assert "/api/v1/website/public" in paths
    assert "/api/v1/website/settings" in paths
    assert "/api/v1/website/pages" in paths
    assert "/api/v1/website/domains" in paths
