from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from fastapi import HTTPException
from starlette.requests import Request
import pytest

from app.core.database import Base
from app.core.models import (
    AccountingAccount, AuditEvent, DeveloperApiKey, DeveloperApiKeyUsage, InventoryProduct, Membership, Organization, Record, User,
    OrganizationRolePermission, MembershipPermissionOverride, ProcurementSupplier,
)
from app.core.platform_commerce_models import SubscriptionPlan, OrganizationSubscription
from app.core.hr_payroll_models import HREmployee
from app.api.developer_api_keys import (
    DeveloperApiKeyCreate, create_developer_api_key, list_developer_api_keys,
    revoke_developer_api_key, current_developer_api_key, developer_api_organization,
)


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        AuditEvent.__table__, DeveloperApiKey.__table__, DeveloperApiKeyUsage.__table__, Record.__table__, AccountingAccount.__table__,
        SubscriptionPlan.__table__, OrganizationSubscription.__table__,
        OrganizationRolePermission.__table__, MembershipPermissionOverride.__table__,
        ProcurementSupplier.__table__, InventoryProduct.__table__, HREmployee.__table__,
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
    assert "/api/v1/developer/v1/procurement/suppliers" in paths
    assert "/api/v1/developer/v1/finance/accounts" in paths
    assert "/api/v1/developer/v1/inventory/products" in paths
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



def test_procurement_supplier_scope_is_issued_and_endpoint_is_read_only_and_tenant_scoped(monkeypatch):
    import app.api.developer_api_keys as developer_api
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Supplier Tenant", slug="supplier-tenant")
        other = Organization(name="Other Tenant", slug="other-tenant")
        db.add_all([org, other])
        db.flush()
        developer = _user(db, org, "supplier-dev@example.com")
        db.commit()
        created = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="Supplier sync",
                environment="sandbox",
                scopes=["organization:read", "procurement:suppliers:read"],
            ), developer, db,
        )
        key = db.query(DeveloperApiKey).filter_by(id=created["id"]).one()
        assert "procurement:suppliers:read" in key.scopes

        request = Request({
            "type": "http", "method": "GET",
            "path": "/api/v1/developer/v1/procurement/suppliers",
            "headers": [], "query_string": b"", "scheme": "https",
            "server": ("api.example.com", 443), "client": ("127.0.0.1", 1234),
        })
        import app.core.tenancy as tenancy
        import app.core.authorization as authorization
        monkeypatch.setattr(tenancy, "_has_active_module_entitlement", lambda *args: True)
        monkeypatch.setattr(authorization, "has_effective_permission", lambda *args: True)
        # The sandbox must return synthetic supplier fixtures, never tenant rows.
        db.add(ProcurementSupplier(
            organization_id=org.id, name="CONFIDENTIAL Supplier",
            email="private@example.com", phone="+254711111111",
            tax_pin="A000000000Z", is_active=True, created_by=developer.id,
        ))
        db.commit()
        authenticated = current_developer_api_key(request, created["secret"], db)
        response = developer_api.developer_api_procurement_suppliers(request, authenticated, db)
        assert response["count"] == 1
        assert response["suppliers"][0]["name"] == "OneCore Sandbox Supplier"
        assert "CONFIDENTIAL" not in str(response)
        assert response["api_key"]["data_mode"] == "synthetic"
        assert db.query(DeveloperApiKeyUsage).filter_by(
            api_key_id=key.id, endpoint=request.url.path,
        ).count() == 1
    engine.dispose()


def test_procurement_supplier_endpoint_rejects_keys_without_scope():
    import app.api.developer_api_keys as developer_api
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Tenant", slug="tenant")
        db.add(org)
        db.flush()
        developer = _user(db, org, "no-supplier-scope@example.com")
        db.commit()
        created = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="Organization only",
                scopes=["organization:read"],
            ), developer, db,
        )
        key = db.query(DeveloperApiKey).filter_by(id=created["id"]).one()
        with pytest.raises(HTTPException) as denied:
            developer_api.developer_api_procurement_suppliers(_api_request(), key, db)
        assert denied.value.status_code == 403
        assert "procurement:suppliers:read" in denied.value.detail
    engine.dispose()


def test_developer_documentation_lists_only_implemented_scoped_endpoints():
    from app.api.developer_api_keys import developer_documentation
    from types import SimpleNamespace

    response = developer_documentation(
        user=SimpleNamespace(id=1),
        active=SimpleNamespace(role="developer"),
    )
    assert "organization:read" in response["supported_scopes"]
    assert "procurement:suppliers:read" in response["supported_scopes"]
    assert response["procurement_suppliers_read_endpoint"] == (
        "GET /api/v1/developer/v1/procurement/suppliers"
    )



def test_finance_account_scope_is_tenant_scoped_and_permission_gated(monkeypatch):
    import app.api.developer_api_keys as developer_api
    import app.core.tenancy as tenancy
    import app.core.authorization as authorization

    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Finance Tenant", slug="finance-tenant")
        other = Organization(name="Other Finance Tenant", slug="other-finance-tenant")
        db.add_all([org, other])
        db.flush()
        developer = _user(db, org, "finance-dev@example.com")
        db.add_all([
            AccountingAccount(
                organization_id=org.id, code="1000", name="Operating Cash",
                account_type="asset", is_active=True, created_by=developer.id,
            ),
            AccountingAccount(
                organization_id=other.id, code="2000", name="Other Tenant Secret",
                account_type="liability", is_active=True, created_by=developer.id,
            ),
        ])
        db.commit()
        created = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="Finance chart read",
                environment="production", scopes=["finance:accounts:read"],
            ),
            _user(db, org, "finance-admin@example.com", role="org_admin"), db,
        )
        monkeypatch.setattr(tenancy, "_has_active_module_entitlement", lambda *args: True)
        monkeypatch.setattr(authorization, "has_effective_permission", lambda *args: True)
        request = Request({
            "type": "http", "method": "GET",
            "path": "/api/v1/developer/v1/finance/accounts",
            "headers": [], "query_string": b"", "scheme": "https",
            "server": ("api.example.com", 443), "client": ("127.0.0.1", 1234),
        })
        key = current_developer_api_key(request, created["secret"], db)
        response = developer_api.developer_api_finance_accounts(request, key, db)
        assert response["count"] == 1
        assert response["accounts"][0]["code"] == "1000"
        assert "Other Tenant Secret" not in str(response)
        assert response["api_key"]["data_mode"] == "live"
    engine.dispose()


def test_finance_account_endpoint_rejects_missing_scope_and_missing_finance_access(monkeypatch):
    import app.api.developer_api_keys as developer_api
    import app.core.tenancy as tenancy
    import app.core.authorization as authorization

    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Finance Tenant", slug="finance-tenant")
        db.add(org)
        db.flush()
        developer = _user(db, org, "finance-no-scope@example.com")
        db.commit()
        created = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="Organization-only key",
                scopes=["organization:read"],
            ), developer, db,
        )
        key = db.query(DeveloperApiKey).filter_by(id=created["id"]).one()
        with pytest.raises(HTTPException) as missing_scope:
            developer_api.developer_api_finance_accounts(_api_request(), key, db)
        assert missing_scope.value.status_code == 403
        assert "finance:accounts:read" in missing_scope.value.detail

        created_finance = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="Finance scoped key",
                scopes=["finance:accounts:read"],
            ), developer, db,
        )
        finance_key = db.query(DeveloperApiKey).filter_by(id=created_finance["id"]).one()
        monkeypatch.setattr(tenancy, "_has_active_module_entitlement", lambda *args: False)
        monkeypatch.setattr(authorization, "has_effective_permission", lambda *args: True)
        with pytest.raises(HTTPException) as no_entitlement:
            developer_api.developer_api_finance_accounts(_api_request(), finance_key, db)
        assert no_entitlement.value.status_code == 403
        assert "finance read access" in no_entitlement.value.detail
    engine.dispose()


def test_developer_documentation_advertises_finance_scope_only_after_endpoint_exists():
    from app.api.developer_api_keys import developer_documentation
    from types import SimpleNamespace

    response = developer_documentation(
        user=SimpleNamespace(id=1),
        active=SimpleNamespace(role="developer"),
    )
    assert "finance:accounts:read" in response["supported_scopes"]
    assert response["finance_accounts_read_endpoint"] == (
        "GET /api/v1/developer/v1/finance/accounts"
    )



def test_inventory_product_scope_is_tenant_scoped_and_excludes_cost_and_stock(monkeypatch):
    import app.api.developer_api_keys as developer_api
    import app.core.tenancy as tenancy
    import app.core.authorization as authorization

    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Inventory Tenant", slug="inventory-tenant")
        other = Organization(name="Other Inventory Tenant", slug="other-inventory-tenant")
        db.add_all([org, other])
        db.flush()
        developer = _user(db, org, "inventory-dev@example.com", role="org_admin")
        db.add_all([
            InventoryProduct(
                organization_id=org.id, sku="SKU-100", name="Visible Item",
                description="Catalogue item", unit="each", sale_price="120.00",
                cost_price="70.00", tax_rate="16.0000", is_active=True,
                created_by=developer.id,
            ),
            InventoryProduct(
                organization_id=other.id, sku="SKU-SECRET", name="Foreign Tenant Item",
                description="Must not leak", unit="each", sale_price="999.00",
                cost_price="1.00", tax_rate="0", is_active=True,
                created_by=developer.id,
            ),
        ])
        db.commit()
        created = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="Inventory read",
                environment="production", scopes=["inventory:products:read"],
            ), developer, db,
        )
        monkeypatch.setattr(tenancy, "_has_active_module_entitlement", lambda *args: True)
        monkeypatch.setattr(authorization, "has_effective_permission", lambda *args: True)
        request = Request({
            "type": "http", "method": "GET",
            "path": "/api/v1/developer/v1/inventory/products",
            "headers": [], "query_string": b"", "scheme": "https",
            "server": ("api.example.com", 443), "client": ("127.0.0.1", 1234),
        })
        key = current_developer_api_key(request, created["secret"], db)
        response = developer_api.developer_api_inventory_products(request, key, db)
        assert response["count"] == 1
        product = response["products"][0]
        assert product["sku"] == "SKU-100"
        assert product["sale_price"] == "120.00"
        assert "cost_price" not in product
        assert "quantity" not in product and "stock" not in product
        assert "Foreign Tenant Item" not in str(response)
        assert response["api_key"]["data_mode"] == "live"
    engine.dispose()


def test_inventory_product_endpoint_rejects_missing_scope_and_missing_entitlement(monkeypatch):
    import app.api.developer_api_keys as developer_api
    import app.core.tenancy as tenancy
    import app.core.authorization as authorization

    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Inventory Tenant", slug="inventory-tenant")
        db.add(org)
        db.flush()
        developer = _user(db, org, "inventory-denied@example.com")
        db.commit()
        no_scope = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="No inventory scope",
                scopes=["organization:read"],
            ), developer, db,
        )
        key = db.query(DeveloperApiKey).filter_by(id=no_scope["id"]).one()
        with pytest.raises(HTTPException) as denied_scope:
            developer_api.developer_api_inventory_products(_api_request(), key, db)
        assert denied_scope.value.status_code == 403
        assert "inventory:products:read" in denied_scope.value.detail

        with_scope = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="Inventory scope",
                scopes=["inventory:products:read"],
            ), developer, db,
        )
        scoped_key = db.query(DeveloperApiKey).filter_by(id=with_scope["id"]).one()
        monkeypatch.setattr(tenancy, "_has_active_module_entitlement", lambda *args: False)
        monkeypatch.setattr(authorization, "has_effective_permission", lambda *args: True)
        with pytest.raises(HTTPException) as denied_entitlement:
            developer_api.developer_api_inventory_products(_api_request(), scoped_key, db)
        assert denied_entitlement.value.status_code == 403
        assert "inventory read access" in denied_entitlement.value.detail
    engine.dispose()


def test_developer_documentation_advertises_inventory_scope_and_endpoint():
    from app.api.developer_api_keys import developer_documentation
    from types import SimpleNamespace

    response = developer_documentation(
        user=SimpleNamespace(id=1),
        active=SimpleNamespace(role="developer"),
    )
    assert "inventory:products:read" in response["supported_scopes"]
    assert response["inventory_products_read_endpoint"] == (
        "GET /api/v1/developer/v1/inventory/products"
    )



def test_hr_employee_scope_is_tenant_scoped_and_excludes_sensitive_payroll_fields(monkeypatch):
    import app.api.developer_api_keys as developer_api
    import app.core.tenancy as tenancy
    import app.core.authorization as authorization

    engine = _db()
    with Session(engine) as db:
        org = Organization(name="HR Tenant", slug="hr-tenant")
        other = Organization(name="Other HR Tenant", slug="other-hr-tenant")
        db.add_all([org, other])
        db.flush()
        developer = _user(db, org, "hr-dev@example.com", role="org_admin")
        db.add_all([
            HREmployee(
                organization_id=org.id, employee_number="EMP-001",
                first_name="Visible", last_name="Employee", email="private@example.com",
                phone="+254700000000", department="Finance", job_title="Analyst",
                employment_type="permanent", employment_status="active",
                hire_date=__import__("datetime").datetime(2024, 1, 1),
                base_salary="125000.00", currency="KES", created_by=developer.id,
            ),
            HREmployee(
                organization_id=other.id, employee_number="EMP-SECRET",
                first_name="Foreign", last_name="Employee", email="secret@example.com",
                phone="+254711111111", department="Secret", job_title="Hidden",
                employment_type="permanent", employment_status="active",
                hire_date=__import__("datetime").datetime(2024, 1, 1),
                base_salary="999999.00", currency="KES", created_by=developer.id,
            ),
        ])
        db.commit()
        created = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="HR employee read",
                environment="production", scopes=["hr:employees:read"],
            ), developer, db,
        )
        monkeypatch.setattr(tenancy, "_has_active_module_entitlement", lambda *args: True)
        monkeypatch.setattr(authorization, "has_effective_permission", lambda *args: True)
        request = Request({
            "type": "http", "method": "GET",
            "path": "/api/v1/developer/v1/hr/employees",
            "headers": [], "query_string": b"", "scheme": "https",
            "server": ("api.example.com", 443), "client": ("127.0.0.1", 1234),
        })
        key = current_developer_api_key(request, created["secret"], db)
        response = developer_api.developer_api_hr_employees(request, key, db)
        assert response["count"] == 1
        employee = response["employees"][0]
        assert employee["employee_number"] == "EMP-001"
        assert employee["department"] == "Finance"
        for sensitive in ("email", "phone", "base_salary", "currency", "hire_date", "pension_contribution"):
            assert sensitive not in employee
        assert "Foreign Employee" not in str(response)
        assert response["api_key"]["data_mode"] == "live"
    engine.dispose()


def test_hr_employee_endpoint_rejects_missing_scope_and_missing_entitlement(monkeypatch):
    import app.api.developer_api_keys as developer_api
    import app.core.tenancy as tenancy
    import app.core.authorization as authorization

    engine = _db()
    with Session(engine) as db:
        org = Organization(name="HR Tenant", slug="hr-denied-tenant")
        db.add(org)
        db.flush()
        developer = _user(db, org, "hr-denied@example.com")
        db.commit()
        no_scope = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="No HR scope",
                scopes=["organization:read"],
            ), developer, db,
        )
        key = db.query(DeveloperApiKey).filter_by(id=no_scope["id"]).one()
        with pytest.raises(HTTPException) as denied_scope:
            developer_api.developer_api_hr_employees(_api_request(), key, db)
        assert denied_scope.value.status_code == 403
        assert "hr:employees:read" in denied_scope.value.detail

        with_scope = create_developer_api_key(
            DeveloperApiKeyCreate(
                organization_id=org.id, name="HR scope",
                scopes=["hr:employees:read"],
            ), developer, db,
        )
        scoped_key = db.query(DeveloperApiKey).filter_by(id=with_scope["id"]).one()
        monkeypatch.setattr(tenancy, "_has_active_module_entitlement", lambda *args: False)
        monkeypatch.setattr(authorization, "has_effective_permission", lambda *args: True)
        with pytest.raises(HTTPException) as denied_entitlement:
            developer_api.developer_api_hr_employees(_api_request(), scoped_key, db)
        assert denied_entitlement.value.status_code == 403
        assert "HR read access" in denied_entitlement.value.detail
    engine.dispose()


def test_developer_documentation_advertises_hr_employee_scope_and_endpoint():
    from app.api.developer_api_keys import developer_documentation
    from types import SimpleNamespace

    response = developer_documentation(
        user=SimpleNamespace(id=1),
        active=SimpleNamespace(role="developer"),
    )
    assert "hr:employees:read" in response["supported_scopes"]
    assert response["hr_employees_read_endpoint"] == (
        "GET /api/v1/developer/v1/hr/employees"
    )


def test_pos_sales_scope_is_rejected_when_not_granted():
    import app.api.developer_api_keys as developer_api
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Tenant", slug="tenant")
        db.add(org)
        db.flush()
        developer = _user(db, org, "no-pos-scope@example.com")
        db.commit()
        created = create_developer_api_key(DeveloperApiKeyCreate(organization_id=org.id, name="Organization only", scopes=["organization:read"]), developer, db)
        key = db.query(DeveloperApiKey).filter_by(id=created["id"]).one()
        with pytest.raises(HTTPException) as denied:
            developer_api.developer_api_pos_sales(_api_request(), key, db)
        assert denied.value.status_code == 403
        assert "pos:sales:read" in denied.value.detail
    engine.dispose()


def test_developer_documentation_lists_pos_sales_read_scope():
    from app.api.developer_api_keys import developer_documentation
    from types import SimpleNamespace
    response = developer_documentation(user=SimpleNamespace(id=1), active=SimpleNamespace(role="developer"))
    assert "pos:sales:read" in response["supported_scopes"]
    assert response["pos_sales_read_endpoint"] == "GET /api/v1/developer/v1/pos/sales"
