from pathlib import Path


def test_qa_tenant_migration_is_a_single_head_successor():
    migration = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "0089_qa_tenant_marker.py"
    ).read_text(encoding="utf-8")
    assert 'revision = "0089_qa_tenant_marker"' in migration
    assert 'down_revision = "0088_seed_product_module_entitlements"' in migration
    assert 'sa.Column("is_test_tenant", sa.Boolean(), nullable=False, server_default=sa.false())' in migration
    assert "ix_organizations_is_test_tenant" in migration


def test_qa_tenant_routes_are_registered_and_root_only():
    from app.main import app
    from app.core.security import require_root_superadmin

    routes = {
        route.path: route
        for route in app.routes
        if getattr(route, "path", None) in {
            "/api/v1/admin/platform/qa-tenants",
        }
    }
    assert set(routes) == {"/api/v1/admin/platform/qa-tenants"}
    route = routes["/api/v1/admin/platform/qa-tenants"]
    guarded = {dependency.call for dependency in route.dependant.dependencies}
    assert require_root_superadmin in guarded


def test_qa_provisioning_is_fixed_slug_and_never_changes_credentials():
    source = (
        Path(__file__).parents[1]
        / "app"
        / "api"
        / "qa_tenants.py"
    ).read_text(encoding="utf-8")
    assert 'QA_TENANT_SLUG = "onecore-production-qa"' in source
    assert ".password_hash =" not in source
    assert ".auth_version =" not in source
    assert "is_test_tenant=True" in source
    assert "platform.qa_tenant_created" in source


def test_qa_tenant_model_has_explicit_test_marker():
    from app.core.models import Organization

    assert "is_test_tenant" in Organization.__table__.c
    assert Organization.__table__.c.is_test_tenant.nullable is False


def test_qa_cleanup_orders_tenant_children_before_parents_and_tracks_external_dependents():
    from sqlalchemy import Column, ForeignKey, Integer, MetaData, String, create_engine
    from sqlalchemy.orm import Session
    from app.api.qa_tenants import _tenant_delete_order

    engine = create_engine("sqlite://")
    metadata = MetaData()
    organizations = __import__("sqlalchemy").Table(
        "organizations", metadata, Column("id", Integer, primary_key=True)
    )
    parent = __import__("sqlalchemy").Table(
        "qa_parent", metadata,
        Column("id", Integer, primary_key=True),
        Column("organization_id", Integer, ForeignKey("organizations.id")),
    )
    __import__("sqlalchemy").Table(
        "qa_child", metadata,
        Column("id", Integer, primary_key=True),
        Column("organization_id", Integer, ForeignKey("organizations.id")),
        Column("parent_id", Integer, ForeignKey("qa_parent.id")),
    )
    tickets = __import__("sqlalchemy").Table(
        "support_tickets", metadata,
        Column("id", Integer, primary_key=True),
        Column("organization_id", Integer, ForeignKey("organizations.id")),
    )
    __import__("sqlalchemy").Table(
        "support_attachments", metadata,
        Column("id", Integer, primary_key=True),
        Column("ticket_id", Integer, ForeignKey("support_tickets.id")),
        Column("object_key", String(100)),
    )
    metadata.create_all(engine)

    with Session(engine) as db:
        schema, ordered, dependents = _tenant_delete_order(db)
        assert schema is None
        assert ordered.index("qa_child") < ordered.index("qa_parent")
        assert dependents["support_attachments"] == ("ticket_id", "support_tickets", "id")
    engine.dispose()


def test_qa_cleanup_fails_closed_on_unreviewed_unscoped_child_table():
    from fastapi import HTTPException
    from sqlalchemy import Column, ForeignKey, Integer, MetaData, create_engine
    from sqlalchemy.orm import Session
    from app.api.qa_tenants import _tenant_delete_order

    engine = create_engine("sqlite://")
    metadata = MetaData()
    __import__("sqlalchemy").Table(
        "organizations", metadata, Column("id", Integer, primary_key=True)
    )
    __import__("sqlalchemy").Table(
        "tenant_parent", metadata,
        Column("id", Integer, primary_key=True),
        Column("organization_id", Integer, ForeignKey("organizations.id")),
    )
    __import__("sqlalchemy").Table(
        "unreviewed_child", metadata,
        Column("id", Integer, primary_key=True),
        Column("parent_id", Integer, ForeignKey("tenant_parent.id")),
    )
    metadata.create_all(engine)

    with Session(engine) as db:
        try:
            _tenant_delete_order(db)
            assert False, "Unreviewed dependent table must block deletion"
        except HTTPException as exc:
            assert exc.status_code == 409
            assert "unreviewed dependent table" in exc.detail
    engine.dispose()


def test_qa_tenant_delete_route_is_authenticated_not_root_only():
    from app.main import app
    from app.core.security import current_user

    route = next(
        route for route in app.routes
        if getattr(route, "path", None) == "/api/v1/admin/platform/qa-tenants/{organization_id}"
    )
    assert "DELETE" in route.methods
    dependencies = {dependency.call for dependency in route.dependant.dependencies}
    assert current_user in dependencies



def test_qa_cleanup_fails_closed_on_unreviewed_direct_organization_child():
    from fastapi import HTTPException
    from sqlalchemy import Column, ForeignKey, Integer, MetaData, create_engine
    from sqlalchemy.orm import Session
    from app.api.qa_tenants import _tenant_delete_order

    engine = create_engine("sqlite://")
    metadata = MetaData()
    __import__("sqlalchemy").Table(
        "organizations", metadata, Column("id", Integer, primary_key=True)
    )
    __import__("sqlalchemy").Table(
        "unscoped_org_child", metadata,
        Column("id", Integer, primary_key=True),
        Column("org_ref", Integer, ForeignKey("organizations.id")),
    )
    metadata.create_all(engine)

    with Session(engine) as db:
        try:
            _tenant_delete_order(db)
            assert False, "Unreviewed direct organization dependency must block deletion"
        except HTTPException as exc:
            assert exc.status_code == 409
            assert "unreviewed dependent table" in exc.detail
    engine.dispose()



def test_qa_tenant_receives_only_active_catalogue_product_and_module_entitlements():
    from app.api.qa_tenants import _active_qa_entitlement_keys
    from app.core.platform_catalog_models import PlatformModule, PlatformProduct

    class Query:
        def __init__(self, rows):
            self.rows = rows

        def filter(self, *args):
            return self

        def join(self, *args):
            return self

        def all(self):
            return self.rows

    class FakeDB:
        def query(self, column):
            if column is PlatformProduct.product_key:
                return Query([("onecore-business-suite",), ("onecore-school",)])
            if column is PlatformModule.module_key:
                return Query([("crm",), ("school",)])
            raise AssertionError("Unexpected catalogue query")

    assert _active_qa_entitlement_keys(FakeDB()) == [
        "crm",
        "onecore-business-suite",
        "onecore-school",
        "school",
    ]



def test_qa_seed_fixtures_cover_all_catalogue_modules_and_are_non_transactional():
    from scripts.seed_qa_tenant import FIXTURE_TYPES, fixture_data

    expected_modules = {
        "crm", "billing", "finance", "hr", "inventory", "procurement", "pos",
        "customer-admin", "documents", "reports", "workflows", "ai", "school",
        "hospital", "pharmacy", "laboratory", "sacco", "property", "hotel",
        "restaurant", "industry", "developer",
    }
    assert set(FIXTURE_TYPES) == expected_modules

    for module in expected_modules:
        fixture_type, payload = fixture_data(module, 1)
        assert fixture_type
        assert payload["qa_seed"] is True
        assert payload["qa_seed_batch"] == "onecore-production-qa-v1"
        assert payload["test_only"] is True
        assert payload["sequence"] == 1
    assert fixture_data("ai", 1)[1]["external_call"] is False
    assert fixture_data("sacco", 1)[1]["mpesa_initiated"] is False
    assert fixture_data("pos", 1)[1]["paid"] is False
    assert fixture_data("developer", 1)[1]["api_key_created"] is False
