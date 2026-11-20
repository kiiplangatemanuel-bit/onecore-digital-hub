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

    # current_user has already been authenticated and bound to app.user_id.
    # The API additionally checks developers.read/manage including per-user
    # permission overrides. These policies only open the two API-key tables.
    op.execute("""
        CREATE POLICY platform_developer_api_key_select
        ON developer_api_keys
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1 FROM users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.platform_role IN ('root_superadmin', 'developer_api_admin')
                  AND u.is_active = true
            )
        )
    """)
    op.execute("""
        CREATE POLICY platform_developer_api_key_update
        ON developer_api_keys
        FOR UPDATE
        USING (
            EXISTS (
                SELECT 1 FROM users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.platform_role IN ('root_superadmin', 'developer_api_admin')
                  AND u.is_active = true
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.platform_role IN ('root_superadmin', 'developer_api_admin')
                  AND u.is_active = true
            )
        )
    """)
    op.execute("""
        CREATE POLICY platform_developer_api_key_usage_select
        ON developer_api_key_usages
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1 FROM users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.platform_role IN ('root_superadmin', 'developer_api_admin')
                  AND u.is_active = true
            )
        )
    """)


def downgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("DROP POLICY IF EXISTS platform_developer_api_key_usage_select ON developer_api_key_usages")
    op.execute("DROP POLICY IF EXISTS platform_developer_api_key_update ON developer_api_keys")
    op.execute("DROP POLICY IF EXISTS platform_developer_api_key_select ON developer_api_keys")
