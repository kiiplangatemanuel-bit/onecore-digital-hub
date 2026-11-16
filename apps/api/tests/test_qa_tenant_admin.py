from pathlib import Path


def test_qa_tenant_migration_is_a_single_head_successor():
    migration = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "0089_qa_tenant_marker.py"
    ).read_text(encoding="utf-8")
    assert 'revision = "0087_qa_tenant_marker"' in migration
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
    assert 'slug = "onecore-production-qa"' in source
    assert "password_hash" not in source
    assert "auth_version" not in source
    assert "is_test_tenant = true" in source
    assert "platform.qa_tenant_created" in source
