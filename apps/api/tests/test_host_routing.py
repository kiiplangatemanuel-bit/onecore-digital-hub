from types import SimpleNamespace

import pytest
from fastapi import HTTPException


@pytest.mark.parametrize(
    "hostname",
    [
        "onecore.co.ke",
        "www.onecore.co.ke",
        "onecore-digital-hub.vercel.app",
        "onecore-digital-hub.onrender.com",
        "customer.onecore.co.ke",
    ],
)
def test_shared_onecore_hosts_do_not_resolve_a_tenant(hostname):
    from app.core.host_routing import organization_for_host

    class UnexpectedDatabase:
        def query(self, _model):
            raise AssertionError("Shared hosts must not query custom tenant domains")

    assert organization_for_host(UnexpectedDatabase(), hostname) is None


def test_operator_configured_shared_host_is_not_a_tenant(monkeypatch):
    from app.core.host_routing import organization_for_host

    monkeypatch.setenv("ONECORE_SHARED_HOSTS", "preview.onecore.example")
    assert organization_for_host(object(), "PREVIEW.ONECORE.EXAMPLE:443") is None


def test_unknown_non_shared_host_remains_rejected(caplog):
    from app.core.host_routing import organization_for_host

    class Query:
        def filter_by(self, **kwargs):
            assert kwargs == {
                "hostname": "unverified.example",
                "status": "active",
                "tls_status": "active",
            }
            return self

        def first(self):
            return None

    class Database:
        def query(self, _model):
            return Query()

    import logging

    with caplog.at_level(logging.WARNING, logger="app.core.host_routing"):
        with pytest.raises(HTTPException) as error:
            organization_for_host(Database(), "unverified.example")

    assert error.value.status_code == 404
    assert error.value.detail == "Unknown or inactive host"
    assert "unverified.example" in caplog.text


def test_inactive_custom_domain_organization_remains_rejected():
    from app.core.host_routing import organization_for_host
    from app.core.models import CustomDomain, Organization

    domain = SimpleNamespace(organization_id=91)

    class Query:
        def filter_by(self, **kwargs):
            assert kwargs["hostname"] == "tenant.example"
            return self

        def first(self):
            return domain

    class Database:
        def query(self, model):
            assert model is CustomDomain
            return Query()

        def get(self, model, identity):
            assert model is Organization
            assert identity == 91
            return SimpleNamespace(id=91, is_active=False)

    with pytest.raises(HTTPException) as error:
        organization_for_host(Database(), "tenant.example")

    assert error.value.status_code == 404
