from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from fastapi import HTTPException
from pydantic import ValidationError
from starlette.requests import Request
import pytest

from app.core.database import Base
from app.core.models import (
    AuditEvent, DeveloperApiKey, DeveloperApiKeyUsage, Membership, Organization, Record, User,
    OrganizationRolePermission, MembershipPermissionOverride,
)
from app.core.developer_access_models import DeveloperAccessRequest
from app.core.platform_catalog_models import TenantEntitlement
from app.core.platform_commerce_models import SubscriptionPlan, OrganizationSubscription
from app.api.developer_api_keys import (
    DeveloperApiKeyCreate, create_developer_api_key, list_developer_api_keys,
    revoke_developer_api_key, current_developer_api_key, developer_api_organization,
)


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        AuditEvent.__table__, DeveloperApiKey.__table__, DeveloperApiKeyUsage.__table__, Record.__table__,
        SubscriptionPlan.__table__, OrganizationSubscription.__table__,
        OrganizationRolePermission.__table__, MembershipPermissionOverride.__table__,
        DeveloperAccessRequest.__table__, TenantEntitlement.__table__,
    ])
    return engine


def _user(db, organization, email, role="developer"):
    user = User(email=email, full_name=email.split("@")[0], password_hash="unused")
    db.add(user)
    db.flush()
    db.add(Membership(
        user_id=user.id, organization_id=organization.id,
        role=role, is_active=True,
    ))
    db.flush()
    plan = SubscriptionPlan(
        code=f"developer-test-{organization.id}-{user.id}",
        name="Developer test plan", amount=0, currency="KES",
        entitlements={"modules": ["developer"]}, is_active=True,
    )
    db.add(plan)
    db.flush()
    db.add(OrganizationSubscription(
        organization_id=organization.id, plan_id=plan.id, status="active",
        created_by=user.id,
    ))
    db.flush()
    db.add(DeveloperAccessRequest(
        organization_id=organization.id, requested_by_user_id=user.id,
        status="approved",
        requested_scopes=[
            "organization:read", "inventory:read", "procurement:read", "invoices:read",
            "payments:read", "procurement:suppliers:read", "finance:accounts:read",
            "inventory:products:read", "hr:employees:read", "pos:sales:read",
        ],
        requested_environment="production",
        business_justification="Approved test access", review_reason="Test approval",
    ))
    db.add(TenantEntitlement(
        organization_id=organization.id, entitlement_key="developer", enabled=True,
        source="manual", reason="Approved test access", created_by_user_id=user.id,
    ))
    db.flush()
    return user


def test_developer_api_key_is_issued_once_hashed_and_scoped_to_active_organization():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Tenant A", slug="tenant-a")
        db.add(org)
        db.flush()
        developer = _user(db, org, "dev@example.com")
        db.commit()

        created = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="Integration test",
                environment="sandbox", scopes=["organization:read"],
            ), developer, db,
        )
        assert created["secret"].startswith("oc_test_")
        assert len(created["secret"]) >= 40
        key = db.query(DeveloperApiKey).filter_by(id=created["id"]).one()
        assert key.secret_hash != created["secret"]
        assert key.secret_hash
        listed = list_developer_api_keys(org.id, developer, db)
        assert len(listed) == 1
        assert "secret" not in listed[0]
        assert listed[0]["key_prefix"] == created["key_prefix"]
    engine.dispose()


def test_developer_api_key_management_requires_active_developer_or_org_admin_membership():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Tenant A", slug="tenant-a")
        db.add(org)
        db.flush()
        staff = _user(db, org, "staff@example.com", role="staff")
        db.commit()
        with pytest.raises(HTTPException) as denied:
            create_developer_api_key(
                DeveloperApiKeyCreate(organization_id=org.id, name="Not allowed"),
                staff, db,
            )
        assert denied.value.status_code == 404
    engine.dispose()


def test_developer_api_key_authentication_records_usage_and_rejects_revoked_keys():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Tenant A", slug="tenant-a")
        db.add(org)
        db.flush()
        developer = _user(db, org, "dev@example.com")
        db.commit()
        created = create_developer_api_key(
            DeveloperApiKeyCreate(organization_id=org.id, name="Usage test"),
            developer, db,
        )
        request = Request({
            "type": "http", "method": "GET", "path": "/api/v1/developer/v1/organization",
            "headers": [], "query_string": b"", "scheme": "https",
            "server": ("api.example.com", 443), "client": ("127.0.0.1", 1234),
        })
        key = current_developer_api_key(request, created["secret"], db)
        response = developer_api_organization(request, key, db)
        assert response["organization"]["id"] == "sandbox-organization"
        assert db.query(DeveloperApiKeyUsage).filter_by(api_key_id=key.id).count() == 1
        revoked = revoke_developer_api_key(key.id, developer, db)
        assert revoked["revoked"] is True
        with pytest.raises(HTTPException) as denied:
            current_developer_api_key(request, created["secret"], db)
        assert denied.value.status_code == 401
    engine.dispose()


def test_developer_api_key_rejects_unsupported_scopes():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Tenant A", slug="tenant-a")
        db.add(org)
        db.flush()
        developer = _user(db, org, "dev@example.com")
        db.commit()
        with pytest.raises(HTTPException) as denied:
            create_developer_api_key(
                DeveloperApiKeyCreate(
                    organization_id=org.id, name="Bad scope",
                    scopes=["admin:root"],
                ), developer, db,
            )
        assert denied.value.status_code == 422
    engine.dispose()


def test_sandbox_key_cannot_access_live_scoped_module_records():
    from app.api.developer_api_keys import _developer_scope_membership

    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Sandbox tenant", slug="sandbox-tenant")
        db.add(org)
        db.flush()
        developer = _user(db, org, "sandbox-scope@example.com")
        db.commit()
        created = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="Sandbox inventory",
                environment="sandbox", scopes=["inventory:read"],
            ), developer, db,
        )
        key = db.query(DeveloperApiKey).filter_by(id=created["id"]).one()
        with pytest.raises(HTTPException) as denied:
            _developer_scope_membership(db, key, "inventory:read", "inventory")
        assert denied.value.status_code == 403
    engine.dispose()


def test_developer_api_key_supports_least_privilege_read_scopes():
    from app.api.developer_api_keys import ALLOWED_SCOPES, DeveloperApiKeyCreate

    expected = {
        "organization:read", "inventory:read", "procurement:read",
        "invoices:read", "payments:read", "procurement:suppliers:read",
        "finance:accounts:read", "inventory:products:read",
        "hr:employees:read", "pos:sales:read",
    }
    assert ALLOWED_SCOPES == expected
    payload = DeveloperApiKeyCreate(
        organization_id=1, name="Read-only integration",
        scopes=sorted(expected),
    )
    assert set(payload.scopes) == expected
    with pytest.raises(ValidationError):
        DeveloperApiKeyCreate(
            organization_id=1, name="Unsafe write integration",
            scopes=["inventory:write"],
        )



def test_scoped_developer_endpoint_rejects_missing_exact_scope_before_data_access():
    from app.api.developer_api_keys import _developer_scope_membership

    key = type("Key", (), {
        "scopes": ["procurement:read"],
        "environment": "production",
        "created_by_user_id": 10,
        "organization_id": 20,
    })()
    with pytest.raises(HTTPException) as denied:
        _developer_scope_membership(None, key, "inventory:read", "inventory")
    assert denied.value.status_code == 403
    assert "inventory:read" in denied.value.detail


def test_sandbox_scoped_endpoint_cannot_read_live_inventory_or_procurement():
    from app.api.developer_api_keys import _developer_scope_membership

    for scope, module in (("inventory:read", "inventory"), ("procurement:read", "procurement")):
        key = type("Key", (), {
            "scopes": [scope],
            "environment": "sandbox",
            "created_by_user_id": 10,
            "organization_id": 20,
        })()
        with pytest.raises(HTTPException) as denied:
            _developer_scope_membership(None, key, scope, module)
        assert denied.value.status_code == 403
        assert "Sandbox credentials" in denied.value.detail


def test_developer_api_key_migration_is_chained_after_support_attachments():
    from pathlib import Path

    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0056_developer_api_keys.py"
    source = migration.read_text()
    assert 'revision = "0056_developer_api_keys"' in source
    assert 'down_revision = "0055_support_attachments"' in source
    assert "developer_api_key_select" in source
    assert "developer_api_key_usage_insert" in source


def test_developer_api_key_routes_are_registered():
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/v1/developer/api-keys" in paths
    assert "/api/v1/developer/api-keys/{key_id}/revoke" in paths
    assert "/api/v1/developer/api-keys/{key_id}/usage" in paths
    assert "/api/v1/developer/v1/organization" in paths
    assert "/api/v1/developer/v1/inventory/movements" in paths
    assert "/api/v1/developer/v1/procurement/orders" in paths
    assert "/api/v1/developer/v1/invoices" in paths
    assert "/api/v1/developer/v1/payments" in paths
    assert "/api/v1/developer/v1/inventory/products" in paths
    assert "/api/v1/developer/v1/procurement/suppliers" in paths
    assert "/api/v1/developer/v1/finance/accounts" in paths
    assert "/api/v1/developer/v1/hr/employees" in paths
    assert "/api/v1/developer/v1/pos/sales" in paths


def test_developer_api_key_cannot_be_managed_by_another_tenant():
    engine = _db()
    with Session(engine) as db:
        org_a = Organization(name="A", slug="org-a")
        org_b = Organization(name="B", slug="org-b")
        db.add_all([org_a, org_b])
        db.flush()
        owner = _user(db, org_a, "owner@example.com")
        outsider = _user(db, org_b, "outsider@example.com", role="org_admin")
        db.commit()
        created = create_developer_api_key(
            DeveloperApiKeyCreate(organization_id=org_a.id, name="Tenant A key"),
            owner, db,
        )
        with pytest.raises(HTTPException) as denied:
            revoke_developer_api_key(created["id"], outsider, db)
        assert denied.value.status_code == 404
        assert db.query(DeveloperApiKey).filter_by(id=created["id"]).one().revoked_at is None
    engine.dispose()


def test_developer_api_key_stops_working_when_issuing_user_is_deactivated():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Tenant A", slug="tenant-a")
        db.add(org)
        db.flush()
        developer = _user(db, org, "dev@example.com")
        db.commit()
        created = create_developer_api_key(
            DeveloperApiKeyCreate(organization_id=org.id, name="Deactivation test"),
            developer, db,
        )
        developer.is_active = False
        db.commit()
        request = Request({
            "type": "http", "method": "GET", "path": "/api/v1/developer/v1/organization",
            "headers": [], "query_string": b"", "scheme": "https",
            "server": ("api.example.com", 443), "client": ("127.0.0.1", 1234),
        })
        with pytest.raises(HTTPException) as denied:
            current_developer_api_key(request, created["secret"], db)
        assert denied.value.status_code == 401
    engine.dispose()



def _api_request():
    return Request({
        "type": "http", "method": "GET", "path": "/api/v1/developer/v1/organization",
        "headers": [], "query_string": b"", "scheme": "https",
        "server": ("api.example.com", 443), "client": ("127.0.0.1", 1234),
    })


def test_sandbox_api_key_reads_only_synthetic_organization_data():
    engine = _db()
    with Session(engine) as db:
        org = Organization(
            name="CONFIDENTIAL Production Tenant", slug="private-production-tenant",
            industry="healthcare", country="KE", currency="KES",
        )
        db.add(org)
        db.flush()
        developer = _user(db, org, "sandbox-dev@example.com")
        db.commit()
        created = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="Sandbox integration",
                environment="sandbox", scopes=["organization:read"],
            ), developer, db,
        )
        request = _api_request()
        key = current_developer_api_key(request, created["secret"], db)
        response = developer_api_organization(request, key, db)
        assert response["organization"]["id"] == "sandbox-organization"
        assert response["organization"]["name"] == "OneCore Sandbox Organization"
        assert response["organization"]["slug"] == "onecore-sandbox"
        assert "CONFIDENTIAL" not in str(response)
        assert response["api_key"]["data_mode"] == "synthetic"
    engine.dispose()


def test_production_api_key_reads_only_its_authorized_organization():
    engine = _db()
    with Session(engine) as db:
        org = Organization(
            name="Production Tenant", slug="production-tenant",
            industry="retail", country="KE", currency="KES",
        )
        db.add(org)
        db.flush()
        developer = _user(db, org, "production-admin@example.com", role="org_admin")
        db.commit()
        created = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="Production integration",
                environment="production", scopes=["organization:read"],
            ), developer, db,
        )
        request = _api_request()
        key = current_developer_api_key(request, created["secret"], db)
        response = developer_api_organization(request, key, db)
        assert response["organization"]["id"] == org.id
        assert response["organization"]["name"] == "Production Tenant"
        assert response["api_key"]["data_mode"] == "live"
    engine.dispose()


def test_developer_role_cannot_issue_production_api_keys():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Tenant", slug="tenant")
        db.add(org)
        db.flush()
        developer = _user(db, org, "developer-only@example.com", role="developer")
        with pytest.raises(HTTPException) as denied:
            create_developer_api_key(
                DeveloperApiKeyCreate(
                    organization_id=org.id, name="Production credential",
                    environment="production", scopes=["organization:read"],
                ), developer, db,
            )
        assert denied.value.status_code == 403
    engine.dispose()


def test_developer_monitoring_and_documentation_routes_are_registered():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/developer/overview" in paths
    assert "get" in paths["/api/v1/developer/overview"]
    assert "/api/v1/developer/documentation" in paths
    assert "get" in paths["/api/v1/developer/documentation"]



def test_scoped_developer_api_rejects_missing_scope_and_sandbox_live_reads():
    from types import SimpleNamespace
    from app.api.developer_api_keys import _developer_scope_membership

    missing = SimpleNamespace(scopes=["procurement:read"], environment="production")
    with pytest.raises(HTTPException) as denied:
        _developer_scope_membership(None, missing, "inventory:read", "inventory")
    assert denied.value.status_code == 403

    sandbox = SimpleNamespace(scopes=["inventory:read"], environment="sandbox")
    with pytest.raises(HTTPException) as sandbox_denied:
        _developer_scope_membership(None, sandbox, "inventory:read", "inventory")
    assert sandbox_denied.value.status_code == 403
    assert "Sandbox credentials" in sandbox_denied.value.detail


def test_scoped_developer_read_endpoints_are_documented_and_registered():
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/v1/developer/v1/inventory/movements" in paths
    assert "/api/v1/developer/v1/procurement/orders" in paths
    assert "/api/v1/developer/v1/invoices" in paths
    assert "/api/v1/developer/v1/payments" in paths



def test_developer_api_key_supports_granular_read_scopes_and_documents_them():
    from types import SimpleNamespace
    from app.api.developer_api_keys import ALLOWED_SCOPES, DeveloperApiKeyCreate, developer_documentation

    granular = {
        "procurement:suppliers:read", "finance:accounts:read",
        "inventory:products:read", "hr:employees:read", "pos:sales:read",
    }
    assert granular.issubset(ALLOWED_SCOPES)
    payload = DeveloperApiKeyCreate(
        organization_id=1, name="Granular integration",
        scopes=sorted(granular),
    )
    assert set(payload.scopes) == granular
    docs = developer_documentation(
        user=SimpleNamespace(id=1), active=SimpleNamespace(role="developer"),
    )
    assert granular.issubset(set(docs["supported_scopes"]))
    assert docs["finance_accounts_read_endpoint"] == "GET /api/v1/developer/v1/finance/accounts"
    assert docs["hr_employees_read_endpoint"] == "GET /api/v1/developer/v1/hr/employees"
    assert docs["pos_sales_read_endpoint"] == "GET /api/v1/developer/v1/pos/sales"
