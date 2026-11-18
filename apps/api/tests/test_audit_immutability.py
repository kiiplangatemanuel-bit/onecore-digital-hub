from pathlib import Path
import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app.main import app


ROOT = Path(__file__).parents[1]


def test_audit_immutability_migration_is_chained_to_current_head():
    migration = ROOT / "migrations" / "versions" / "0097_immutable_audit_events.py"
    source = migration.read_text(encoding="utf-8")
    assert 'revision = "0097_immutable_audit_events"' in source
    assert 'down_revision = "0096_pos_refund_provider_reference_unique"' in source
    assert "BEFORE UPDATE OR DELETE" in source
    assert "onecore_is_root_superadmin()" in source
    assert "CREATE POLICY audit_event_delete_root" in source
    assert "app.audit_admin_delete" in source
    assert "REVOKE UPDATE, DELETE, TRUNCATE" in source


def test_root_only_audit_deletion_route_is_registered():
    operation = app.openapi()["paths"]["/api/v1/admin/platform/audit/{event_id}"]["delete"]
    assert "AuditEventDeleteIn" in str(operation)
    from app.api import platform_admin
    route = next(
        route for route in platform_admin.router.routes
        if getattr(route, "path", None) == "/api/v1/admin/platform/audit/{event_id}"
    )
    dependency_names = {getattr(dep.call, "__name__", "") for dep in route.dependant.dependencies}
    assert "require_root_superadmin" in dependency_names


@pytest.mark.skipif(not os.getenv("SUPABASE_DB_URL"), reason="PostgreSQL integration database is not configured")
def test_postgres_audit_events_reject_update_and_non_root_delete():
    engine = create_engine(os.environ["SUPABASE_DB_URL"])
    try:
        with engine.begin() as connection:
            # Savepoint keeps the deliberately rejected mutations isolated and rolls
            # back the test event so no fixture data is retained.
            with connection.begin_nested():
                event_id = connection.execute(text("""
                    INSERT INTO public.audit_events
                        (organization_id, actor_user_id, action, resource_type, resource_id, detail, created_at)
                    VALUES (NULL, NULL, 'test.audit.immutable', 'test', 'pytest', 'temporary integration event', now())
                    RETURNING id
                """)).scalar_one()
                connection.execute(text("SELECT set_config('app.user_id', '0', true)"))
                with pytest.raises(DBAPIError):
                    with connection.begin_nested():
                        connection.execute(text(
                            "UPDATE public.audit_events SET detail = 'tampered' WHERE id = :id"
                        ), {"id": event_id})
                with pytest.raises(DBAPIError):
                    with connection.begin_nested():
                        connection.execute(text(
                            "DELETE FROM public.audit_events WHERE id = :id"
                        ), {"id": event_id})
                assert connection.execute(text(
                    "SELECT count(*) FROM public.audit_events WHERE id = :id"
                ), {"id": event_id}).scalar_one() == 1
                raise RuntimeError("rollback audit immutability test fixture")
    except RuntimeError as exc:
        if str(exc) != "rollback audit immutability test fixture":
            raise
    finally:
        engine.dispose()


def test_audit_security_definer_migration_restricts_function_execution():
    migration = ROOT / "migrations" / "versions" / "0100_restrict_audit_definer_execution.py"
    source = migration.read_text(encoding="utf-8")
    upgrade = source.split("def downgrade()", 1)[0]
    assert 'revision = "0100_restrict_audit_definer_execution"' in source
    assert 'down_revision = "0099_merge_current_feature_heads"' in source
    assert "onecore_guard_audit_event_mutation() FROM PUBLIC" in upgrade
    assert "onecore_is_root_superadmin() FROM PUBLIC" in upgrade
    assert "onecore_is_root_superadmin() TO onecore_api" in upgrade
    assert "FROM anon" in upgrade
    assert "FROM authenticated" in upgrade
    assert "TO PUBLIC" not in upgrade


@pytest.mark.skipif(not os.getenv("SUPABASE_DB_URL"), reason="PostgreSQL integration database is not configured")
def test_postgres_audit_security_definer_functions_are_not_publicly_executable():
    engine = create_engine(os.environ["SUPABASE_DB_URL"])
    try:
        with engine.connect() as connection:
            privileges = connection.execute(text("""
                SELECT
                    has_function_privilege('anon',
                        'public.onecore_guard_audit_event_mutation()', 'EXECUTE') AS anon_can_call_trigger,
                    has_function_privilege('authenticated',
                        'public.onecore_guard_audit_event_mutation()', 'EXECUTE') AS authenticated_can_call_trigger,
                    has_function_privilege('anon',
                        'public.onecore_is_root_superadmin()', 'EXECUTE') AS anon_can_call_predicate,
                    has_function_privilege('authenticated',
                        'public.onecore_is_root_superadmin()', 'EXECUTE') AS authenticated_can_call_predicate,
                    has_function_privilege('onecore_api',
                        'public.onecore_is_root_superadmin()', 'EXECUTE') AS api_can_call_predicate
            """)).mappings().one()
            assert privileges["anon_can_call_trigger"] is False
            assert privileges["authenticated_can_call_trigger"] is False
            assert privileges["anon_can_call_predicate"] is False
            assert privileges["authenticated_can_call_predicate"] is False
            assert privileges["api_can_call_predicate"] is True
    finally:
        engine.dispose()
