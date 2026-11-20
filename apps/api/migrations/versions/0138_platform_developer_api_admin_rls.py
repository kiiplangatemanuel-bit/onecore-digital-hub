"""Allow authorized platform API administrators to govern developer keys under RLS.

The API dependency still enforces developers.read/manage before any platform query.
This additive policy does not disable RLS or grant access to tenant application data.
"""
from alembic import op

revision = "0138_platform_developer_api_admin_rls"
down_revision = "0137_developer_access_approval"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return

    # Use a narrowly scoped SECURITY DEFINER predicate so users-table RLS cannot
    # hide the authenticated administrator's platform role during policy checks.
    # The predicate reads only the current app.user_id and returns a boolean.
    op.execute("""
        CREATE OR REPLACE FUNCTION public.onecore_is_developer_api_admin()
        RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT EXISTS (
                SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.platform_role IN ('root_superadmin', 'developer_api_admin')
                  AND u.is_active = true
            )
        $$
    """)
    op.execute("GRANT EXECUTE ON FUNCTION public.onecore_is_developer_api_admin() TO PUBLIC")

    op.execute("""
        CREATE POLICY platform_developer_api_key_select
        ON developer_api_keys
        FOR SELECT
        USING (public.onecore_is_developer_api_admin())
    """)
    op.execute("""
        CREATE POLICY platform_developer_api_key_update
        ON developer_api_keys
        FOR UPDATE
        USING (public.onecore_is_developer_api_admin())
        WITH CHECK (public.onecore_is_developer_api_admin())
    """)
    op.execute("""
        CREATE POLICY platform_developer_api_key_usage_select
        ON developer_api_key_usages
        FOR SELECT
        USING (public.onecore_is_developer_api_admin())
    """)


def downgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("DROP POLICY IF EXISTS platform_developer_api_key_usage_select ON developer_api_key_usages")
    op.execute("DROP POLICY IF EXISTS platform_developer_api_key_update ON developer_api_keys")
    op.execute("DROP POLICY IF EXISTS platform_developer_api_key_select ON developer_api_keys")
    op.execute("DROP FUNCTION IF EXISTS public.onecore_is_developer_api_admin()")
