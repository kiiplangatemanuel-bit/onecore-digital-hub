"""PostgreSQL catalog assertions for tenant isolation.

These tests run against the disposable PostgreSQL 16 service in CI after Alembic
has applied the full migration chain. SQLite unit tests cannot prove RLS behavior.
"""
import pytest
from sqlalchemy import text

from app.core.database import engine


@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="PostgreSQL catalog/RLS test")
def test_every_organization_owned_public_table_has_forced_rls_and_policy():
    with engine.connect() as connection:
        rows = connection.execute(text("""
            SELECT c.relname,
                   c.relrowsecurity AS rls_enabled,
                   c.relforcerowsecurity AS rls_forced,
                   EXISTS (
                       SELECT 1 FROM pg_policy p WHERE p.polrelid = c.oid
                   ) AS has_policy
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public'
              AND c.relkind IN ('r', 'p')
              AND EXISTS (
                  SELECT 1
                  FROM information_schema.columns col
                  WHERE col.table_schema = 'public'
                    AND col.table_name = c.relname
                    AND col.column_name = 'organization_id'
              )
            ORDER BY c.relname
        """)).mappings().all()

    assert rows, "Expected tenant-owned public tables after migrations"
    unsafe = [
        row["relname"] for row in rows
        if not row["rls_enabled"] or not row["rls_forced"] or not row["has_policy"]
    ]
    assert not unsafe, (
        "Every public table with organization_id must ENABLE and FORCE RLS "
        f"and have at least one policy; unsafe tables: {unsafe}"
    )



def test_account_global_identity_tables_are_backend_only_with_forced_rls():
    protected_tables = (
        "users", "organizations", "notice_dismissals", "email_verifications",
        "portal_authorization_codes", "password_reset_tokens", "user_mfa_factors",
        "mfa_recovery_codes", "mfa_challenges",
    )
    with engine.connect() as connection:
        rows = connection.execute(text("""
            SELECT c.relname,
                   c.relrowsecurity AS rls_enabled,
                   c.relforcerowsecurity AS rls_forced,
                   EXISTS (SELECT 1 FROM pg_policy p WHERE p.polrelid = c.oid) AS has_policy
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relname = ANY(:tables)
        """), {"tables": list(protected_tables)}).mappings().all()
        assert {row["relname"] for row in rows} == set(protected_tables)
        assert all(row["rls_enabled"] and row["rls_forced"] and row["has_policy"] for row in rows)

        public_grants = connection.execute(text("""
            SELECT table_name, grantee, privilege_type
            FROM information_schema.role_table_grants
            WHERE table_schema = 'public'
              AND grantee IN ('anon', 'authenticated')
        """)).mappings().all()
        assert public_grants == []

        assert connection.execute(text(
            "SELECT has_table_privilege('onecore_api', 'public.users', 'SELECT')"
        )).scalar_one() is True
        assert connection.execute(text(
            "SELECT has_table_privilege('anon', 'public.users', 'SELECT')"
        )).scalar_one() is False
        assert connection.execute(text(
            "SELECT has_function_privilege('anon', 'public.onecore_is_org_admin(integer)', 'EXECUTE')"
        )).scalar_one() is False
        assert connection.execute(text(
            "SELECT has_function_privilege('onecore_api', 'public.onecore_is_org_admin(integer)', 'EXECUTE')"
        )).scalar_one() is True

        alembic = connection.execute(text("""
            SELECT relrowsecurity, relforcerowsecurity
            FROM pg_class WHERE oid = 'public.alembic_version'::regclass
        """)).one()
        # Alembic bookkeeping is deliberately outside application RLS.
        # Access remains restricted to the migration/table owner.
        assert alembic[0] is False and alembic[1] is False
        assert connection.execute(text(
            "SELECT EXISTS (SELECT 1 FROM pg_policy WHERE polrelid = 'public.alembic_version'::regclass)"
        )).scalar_one() is False
        for role in ("anon", "authenticated", "onecore_api", "onecore_login",
                     "onecore_identity_email_worker"):
            assert connection.execute(text(
                "SELECT has_table_privilege(:role, 'public.alembic_version', 'SELECT')"
            ), {"role": role}).scalar_one() is False



@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="PostgreSQL catalog/RLS test")
def test_global_published_notices_are_visible_only_through_recipient_scoped_api_policy():
    with engine.connect() as connection:
        row = connection.execute(text("""
            SELECT p.polcmd, pg_get_expr(p.polqual, p.polrelid) AS policy_expression,
                   c.relrowsecurity, c.relforcerowsecurity,
                   has_table_privilege('onecore_api', 'public.system_notices', 'SELECT') AS api_can_select
            FROM pg_policy p
            JOIN pg_class c ON c.oid = p.polrelid
            WHERE p.polrelid = 'public.system_notices'::regclass
              AND p.polname = 'system_notice_global_published_read'
        """)).mappings().one_or_none()

    assert row is not None, "Expected the global notice recipient RLS policy"
    assert row["polcmd"] == "r"
    assert row["relrowsecurity"] is True and row["relforcerowsecurity"] is True
    assert row["api_can_select"] is True
    expression = row["policy_expression"] or ""
    assert "app.user_id" in expression
    assert "user_ids" in expression
    assert "platform_roles" in expression



@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="PostgreSQL catalog/RLS test")
def test_support_admin_and_two_way_reply_notifications_have_scoped_rls_policies():
    expected = {
        "support_ticket_support_admin_read",
        "support_ticket_support_admin_update",
        "support_message_support_admin_insert",
        "support_attachment_support_admin_update",
        "system_notice_support_user_reply_insert",
        "system_notice_support_staff_reply_insert",
        "audit_event_support_admin_insert",
    }
    with engine.connect() as connection:
        rows = connection.execute(text("""
            SELECT p.polname, p.polcmd, pg_get_expr(p.polqual, p.polrelid) AS using_expression,
                   pg_get_expr(p.polwithcheck, p.polrelid) AS check_expression
            FROM pg_policy p
            WHERE p.polname = ANY(:policy_names)
        """), {"policy_names": sorted(expected)}).mappings().all()

    assert {row["polname"] for row in rows} == expected
    expressions = " ".join(
        f"{row['using_expression'] or ''} {row['check_expression'] or ''}"
        for row in rows
    )
    assert "support_admin" in expressions
    assert "support_ticket_id" in expressions
    assert "user_ids" in expressions
    assert "platform_roles" in expressions



def test_supabase_data_api_roles_exist_in_postgres_ci():
    with engine.connect() as connection:
        roles = set(connection.execute(text("""
            SELECT rolname FROM pg_roles
            WHERE rolname IN ('anon', 'authenticated')
        """)).scalars().all())
    assert roles == {"anon", "authenticated"}



def test_platform_catalog_runtime_reads_and_admin_writes_have_rls_policies():
    with engine.connect() as connection:
        rows = connection.execute(text("""
            SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
                   EXISTS (SELECT 1 FROM pg_policy p WHERE p.polrelid = c.oid) AS has_policy
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname='public'
              AND c.relname IN ('platform_products','platform_modules','platform_global_configs','tenant_entitlements')
        """)).mappings().all()
        assert {row["relname"] for row in rows} == {
            "platform_products", "platform_modules", "platform_global_configs", "tenant_entitlements"
        }
        assert all(row["relrowsecurity"] and row["relforcerowsecurity"] and row["has_policy"] for row in rows)
        policies = set(connection.execute(text("""
            SELECT polname FROM pg_policy
            WHERE polrelid IN (
                'public.platform_products'::regclass,
                'public.platform_modules'::regclass,
                'public.tenant_entitlements'::regclass
            )
        """)).scalars().all())
        assert "platform_products_tenant_catalog_read" in policies
        assert "platform_modules_tenant_catalog_read" in policies
        assert "tenant_entitlements_own_tenant_read" in policies
        assert connection.execute(text(
            "SELECT has_table_privilege('onecore_api','public.platform_products','SELECT')"
        )).scalar_one() is True
        assert connection.execute(text(
            "SELECT has_table_privilege('onecore_api','public.tenant_entitlements','SELECT')"
        )).scalar_one() is True


@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="PostgreSQL catalog/RLS test")
def test_school_fee_daraja_intents_reuse_token_and_branch_rls_boundaries():
    with engine.connect() as connection:
        rows=connection.execute(text("""
            SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity,
                   bool_or(p.polname='provider_callback_tenant_scope') AS token_policy,
                   bool_or(p.polname='onecore_branch_scope_restrictive') AS branch_policy
            FROM pg_class c
            JOIN pg_namespace n ON n.oid=c.relnamespace
            LEFT JOIN pg_policy p ON p.polrelid=c.oid
            WHERE n.nspname='public' AND c.relname IN ('mpesa_payment_intents','mpesa_refund_intents')
            GROUP BY c.relname,c.relrowsecurity,c.relforcerowsecurity
        """)).mappings().all()
        columns=connection.execute(text("""
            SELECT table_name,column_name FROM information_schema.columns
            WHERE table_schema='public' AND
              ((table_name='mpesa_payment_intents' AND column_name='school_fee_payment_id')
               OR (table_name='mpesa_refund_intents' AND column_name='school_fee_refund_id'))
        """)).all()
    assert len(rows)==2
    assert all(x["relrowsecurity"] and x["relforcerowsecurity"] and x["token_policy"] and x["branch_policy"] for x in rows)
    assert {(x[0],x[1]) for x in columns}=={
        ("mpesa_payment_intents","school_fee_payment_id"),
        ("mpesa_refund_intents","school_fee_refund_id"),
    }


@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="PostgreSQL catalog/RLS test")
def test_every_branch_owned_table_has_restrictive_scope_predicates_for_reads_and_writes():
    with engine.connect() as connection:
        rows = connection.execute(text("""
            SELECT c.relname,
                   c.relrowsecurity AS rls_enabled,
                   c.relforcerowsecurity AS rls_forced,
                   p.polpermissive,
                   EXISTS (
                       SELECT 1 FROM unnest(p.polroles) AS roles(role_oid)
                       JOIN pg_roles r ON r.oid = roles.role_oid
                       WHERE r.rolname = 'onecore_api'
                   ) AS targets_api_role,
                   pg_get_expr(p.polqual, p.polrelid) AS using_expression,
                   pg_get_expr(p.polwithcheck, p.polrelid) AS check_expression
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_attribute a ON a.attrelid = c.oid
            LEFT JOIN pg_policy p
              ON p.polrelid = c.oid
             AND p.polname = 'onecore_branch_scope_restrictive'
            WHERE n.nspname = 'public'
              AND c.relkind IN ('r', 'p')
              AND a.attname = 'branch_id'
              AND a.attnum > 0
              AND NOT a.attisdropped
            ORDER BY c.relname
        """)).mappings().all()

    assert rows, "Expected branch-owned public tables after migrations"
    unsafe = []
    for row in rows:
        using = (row["using_expression"] or "").lower()
        check = (row["check_expression"] or "").lower()
        if (
            not row["rls_enabled"] or not row["rls_forced"]
            or row["polpermissive"] is not False
            or not row["targets_api_role"]
            or "branch_id" not in using or "app.branch_scope" not in using
            or "branch_id" not in check or "app.branch_scope" not in check
        ):
            unsafe.append(row["relname"])
    assert not unsafe, (
        "Every branch-owned table must FORCE RLS and have a restrictive onecore_api "
        "policy whose USING and WITH CHECK expressions enforce app.branch_scope; "
        f"unsafe tables: {unsafe}"
    )
