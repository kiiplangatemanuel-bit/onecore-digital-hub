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



def test_staff_custom_domain_resolves_to_existing_organization():
    """A branded staff hostname is an alias to the existing tenant, not a new portal."""
    from app.core.host_routing import organization_for_host
    from app.core.models import CustomDomain, Organization

    domain = SimpleNamespace(organization_id=42)
    organization = SimpleNamespace(id=42, is_active=True)

    class Query:
        def __init__(self, model):
            self.model = model
            self.filters = {}

        def filter_by(self, **kwargs):
            self.filters = kwargs
            return self

        def first(self):
            if self.model is CustomDomain:
                assert self.filters == {
                    "hostname": "staff.nexus.com",
                    "status": "active",
                    "tls_status": "active",
                }
                return domain
            raise AssertionError("Unexpected query")

    class Database:
        def query(self, model):
            return Query(model)

        def get(self, model, identity):
            assert model is Organization
            assert identity == 42
            return organization

    assert organization_for_host(Database(), "STAFF.NEXUS.COM:443") is organization



def test_two_custom_domains_resolve_to_two_distinct_existing_organizations():
    from app.core.host_routing import organization_for_host
    from app.core.models import CustomDomain, Organization

    tenants = {
        "staff.nexus.example": (101, SimpleNamespace(id=101, is_active=True)),
        "staff.orbit.example": (202, SimpleNamespace(id=202, is_active=True)),
    }

    class Query:
        def __init__(self, model):
            self.model = model
            self.hostname = None

        def filter_by(self, **kwargs):
            assert kwargs["status"] == "active"
            assert kwargs["tls_status"] == "active"
            self.hostname = kwargs["hostname"]
            return self

        def first(self):
            if self.model is CustomDomain:
                item = tenants.get(self.hostname)
                return SimpleNamespace(organization_id=item[0]) if item else None
            raise AssertionError("Unexpected query")

    class Database:
        def query(self, model):
            return Query(model)

        def get(self, model, identity):
            assert model is Organization
            for _, (organization_id, organization) in tenants.items():
                if organization_id == identity:
                    return organization
            return None

    db = Database()
    nexus = organization_for_host(db, "STAFF.NEXUS.EXAMPLE:443")
    orbit = organization_for_host(db, "staff.orbit.example")

    assert nexus.id == 101
    assert orbit.id == 202
    assert nexus is not orbit
