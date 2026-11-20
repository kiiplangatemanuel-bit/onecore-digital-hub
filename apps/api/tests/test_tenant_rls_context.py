import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from starlette.requests import Request
from types import SimpleNamespace


def test_verified_organization_context_is_positive_and_persists_for_new_transactions():
    from app.core.security import set_verified_organization_context

    engine = create_engine("sqlite:///:memory:")
    with Session(engine) as db:
        set_verified_organization_context(db, 42)
        assert db.info["onecore_organization_id"] == 42
        with pytest.raises(ValueError):
            set_verified_organization_context(db, 0)
    engine.dispose()


def test_active_membership_binds_rls_context_only_after_membership_verification(monkeypatch):
    from app.core import tenancy
    from app.core.models import Membership, Organization

    membership = SimpleNamespace(user_id=7, organization_id=42, is_active=True)
    organization = SimpleNamespace(id=42, is_active=True)

    class Query:
        def filter_by(self, **kwargs):
            assert kwargs == {"user_id": 7, "organization_id": 42, "is_active": True}
            return self

        def first(self):
            return membership

    class Database:
        def query(self, model):
            assert model is Membership
            return Query()

        def get(self, model, identity):
            assert model is Organization
            assert identity == 42
            return organization

    bound = []
    user_bound = []
    from app.core import security
    monkeypatch.setattr(security, "set_verified_user_context", lambda db, user_id: user_bound.append(user_id))
    monkeypatch.setattr(tenancy, "organization_for_host", lambda db, host: None)
    monkeypatch.setattr(tenancy, "set_verified_organization_context", lambda db, org_id: bound.append(org_id))
    request = Request({
        "type": "http", "method": "GET", "path": "/", "headers": [],
        "query_string": b"", "server": ("onecore.co.ke", 80), "scheme": "https",
        "client": ("127.0.0.1", 1234), "root_path": "",
    })

    result = tenancy.active_membership(
        request, x_organization_id=42, user=SimpleNamespace(id=7), db=Database()
    )

    assert result is membership
    assert user_bound == [7]
    assert bound == [42]


def test_active_membership_does_not_bind_rls_context_for_inactive_membership(monkeypatch):
    from app.core import tenancy
    from app.core.models import Membership, Organization

    class Query:
        def filter_by(self, **kwargs):
            return self

        def first(self):
            return None

    class Database:
        def query(self, model):
            assert model is Membership
            return Query()

        def get(self, model, identity):
            assert model is Organization
            return SimpleNamespace(id=42, is_active=True)

    bound = []
    user_bound = []
    from app.core import security
    monkeypatch.setattr(security, "set_verified_user_context", lambda db, user_id: user_bound.append(user_id))
    monkeypatch.setattr(tenancy, "organization_for_host", lambda db, host: None)
    monkeypatch.setattr(tenancy, "set_verified_organization_context", lambda db, org_id: bound.append(org_id))
    request = Request({
        "type": "http", "method": "GET", "path": "/", "headers": [],
        "query_string": b"", "server": ("onecore.co.ke", 80), "scheme": "https",
        "client": ("127.0.0.1", 1234), "root_path": "",
    })

    with pytest.raises(HTTPException) as error:
        tenancy.active_membership(
            request, x_organization_id=42, user=SimpleNamespace(id=7), db=Database()
        )

    assert error.value.status_code == 403
    assert user_bound == []
    assert bound == []


def test_provider_callback_context_does_not_store_raw_callback_secrets():
    from app.core.security import set_provider_callback_token_context

    engine = create_engine("sqlite:///:memory:")
    with Session(engine) as db:
        set_provider_callback_token_context(db, "a" * 64)
        assert "onecore_user_id" not in db.info
        assert "onecore_organization_id" not in db.info
    engine.dispose()



def test_branded_staff_origin_selects_existing_tenant_on_shared_render_api(monkeypatch):
    from app.core import tenancy
    from app.core.models import Membership, Organization

    organization = SimpleNamespace(id=42, is_active=True)
    membership = SimpleNamespace(user_id=7, organization_id=42, is_active=True)
    looked_up_hosts = []

    def resolve_host(db, host):
        looked_up_hosts.append(host)
        if host == "onecore-digital-hub.onrender.com":
            return None
        if host == "staff.nexus.example":
            return organization
        raise HTTPException(404, "Unknown or inactive host")

    class Query:
        def filter_by(self, **kwargs):
            assert kwargs == {"user_id": 7, "organization_id": 42, "is_active": True}
            return self

        def first(self):
            return membership

    class Database:
        def query(self, model):
            assert model is Membership
            return Query()

        def get(self, model, identity):
            assert model is Organization
            assert identity == 42
            return organization

    from app.core import security
    from app.api import platform_admin
    monkeypatch.setattr(tenancy, "organization_for_host", resolve_host)
    monkeypatch.setattr(
        platform_admin, "tenant_entitlement_state",
        lambda db, organization_id, entitlement_key: {"enabled": True},
    )
    monkeypatch.setattr(security, "set_verified_user_context", lambda db, user_id: None)
    monkeypatch.setattr(tenancy, "set_verified_organization_context", lambda db, org_id: None)
    monkeypatch.setattr(tenancy, "_has_active_module_entitlement", lambda db, org_id, module: True)
    monkeypatch.setattr(tenancy, "has_effective_permission", lambda db, membership, module, action: True)
    monkeypatch.setattr(tenancy, "request_module_action", lambda path, method: None)
    monkeypatch.setattr(tenancy, "module_for_request_path", lambda path: None)

    request = Request({
        "type": "http", "method": "GET", "path": "/api/v1/workspace/access",
        "headers": [(b"origin", b"https://staff.nexus.example")],
        "query_string": b"", "server": ("onecore-digital-hub.onrender.com", 443),
        "scheme": "https", "client": ("127.0.0.1", 1234), "root_path": "",
    })
    result = tenancy.active_membership(
        request, x_organization_id=None, user=SimpleNamespace(id=7), db=Database()
    )

    assert result is membership
    assert looked_up_hosts == ["onecore-digital-hub.onrender.com", "staff.nexus.example"]


def test_branded_staff_origin_cannot_override_a_different_selected_organization(monkeypatch):
    from app.core import tenancy
    from app.core.models import Membership

    def resolve_host(db, host):
        if host == "onecore-digital-hub.onrender.com":
            return None
        if host == "staff.nexus.example":
            return SimpleNamespace(id=42, is_active=True)
        raise HTTPException(404, "Unknown or inactive host")

    class Database:
        def query(self, model):
            raise AssertionError("A conflicting organisation must be rejected before membership lookup")

    monkeypatch.setattr(tenancy, "organization_for_host", resolve_host)
    request = Request({
        "type": "http", "method": "GET", "path": "/api/v1/workspace/access",
        "headers": [(b"origin", b"https://staff.nexus.example")],
        "query_string": b"", "server": ("onecore-digital-hub.onrender.com", 443),
        "scheme": "https", "client": ("127.0.0.1", 1234), "root_path": "",
    })

    with pytest.raises(HTTPException) as error:
        tenancy.active_membership(
            request, x_organization_id=99, user=SimpleNamespace(id=7), db=Database()
        )

    assert error.value.status_code == 404
    assert error.value.detail == "Organization not found for this host"
