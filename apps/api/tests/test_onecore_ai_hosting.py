import pytest

from app.services.onecore_ai_hosting import _normalize_hostname


@pytest.mark.parametrize("value,expected", [
    ("example.com", "example.com"),
    ("WWW.Example.COM.", "www.example.com"),
    ("münich.example", "xn--mnich-kva.example"),
])
def test_hostname_normalization(value, expected):
    assert _normalize_hostname(value) == expected


@pytest.mark.parametrize("value", ["https://example.com", "127.0.0.1", "localhost", "example.com/path", "user@example.com"])
def test_hostname_rejects_urls_ips_and_local_names(value):
    with pytest.raises(ValueError):
        _normalize_hostname(value)
