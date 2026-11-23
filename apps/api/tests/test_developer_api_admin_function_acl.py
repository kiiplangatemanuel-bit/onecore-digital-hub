import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text


def test_developer_admin_function_acl_migration_is_least_privilege():
    migration = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "0146_restrict_developer_api_admin_execute.py"
    )
    source = migration.read_text(encoding="utf-8")

    assert 'revision = "0146_restrict_developer_api_admin_execute"' in source
    assert 'down_revision = "0145_global_organization_knowledge"' in source
    assert "REVOKE EXECUTE ON FUNCTION public.onecore_is_developer_api_admin()" in source
    assert "FROM PUBLIC, anon, authenticated" in source
    assert "GRANT EXECUTE ON FUNCTION public.onecore_is_developer_api_admin()" in source
    assert "TO onecore_api" in source
    assert "Re-granting PUBLIC" in source


@pytest.mark.skipif(
    not os.getenv("ONECORE_POSTGRES_ACCEPTANCE_URL"),
    reason="Requires the disposable/staging PostgreSQL acceptance database",
)
def test_developer_admin_function_is_not_executable_by_public_api_roles():
    engine = create_engine(os.environ["ONECORE_POSTGRES_ACCEPTANCE_URL"])
    try:
        with engine.connect() as connection:
            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
            assert database_name in {"onecore_test", "onecore_staging"}, (
                "This acceptance test must only use disposable CI or isolated staging PostgreSQL"
            )

            result = connection.execute(
                text(
                    """
                    SELECT
                        p.prosecdef AS security_definer,
                        has_function_privilege('anon', p.oid, 'EXECUTE') AS anon_can_execute,
                        has_function_privilege('authenticated', p.oid, 'EXECUTE') AS authenticated_can_execute,
                        has_function_privilege('onecore_api', p.oid, 'EXECUTE') AS api_role_can_execute,
                        pg_has_role('onecore_login', 'onecore_api', 'MEMBER') AS login_can_assume_api_role
                    FROM pg_proc p
                    JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public'
                      AND p.proname = 'onecore_is_developer_api_admin'
                    """
                )
            ).mappings().one()

            assert result["security_definer"] is True
            assert result["anon_can_execute"] is False
            assert result["authenticated_can_execute"] is False
            assert result["api_role_can_execute"] is True
            assert result["login_can_assume_api_role"] is True
    finally:
        engine.dispose()
