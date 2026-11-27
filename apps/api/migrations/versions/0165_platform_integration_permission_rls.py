"""Align shared integration credential RLS with the API permission model.

Revision ID: 0165_platform_integration_permission_rls
Revises: 0164_document_lifecycle_email_purpose
"""
from alembic import op

revision = "0165_platform_integration_permission_rls"
down_revision = "0164_document_lifecycle_email_purpose"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return

    # The API routes independently enforce integrations.read/manage using the
    # live platform permission map and persisted per-user overrides. RLS must
    # also admit the dedicated Developer/API Admin role or its authorized API
    # calls fail after passing application authorization.
    op.execute("DROP POLICY IF EXISTS platform_integration_credentials_admin ON public.platform_integration_credentials")
    op.execute("""
        CREATE POLICY platform_integration_credentials_admin
        ON public.platform_integration_credentials
        FOR ALL
        USING (
            EXISTS (
                SELECT 1
                FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true
                  AND u.platform_role IN ('root_superadmin', 'platform_admin', 'developer_api_admin')
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1
                FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true
                  AND u.platform_role IN ('root_superadmin', 'platform_admin', 'developer_api_admin')
            )
        )
    """)


def downgrade():
    if op.get_bind().dialect.name != "postgresql":
        return

    op.execute("DROP POLICY IF EXISTS platform_integration_credentials_admin ON public.platform_integration_credentials")
    op.execute("""
        CREATE POLICY platform_integration_credentials_admin
        ON public.platform_integration_credentials
        FOR ALL
        USING (
            EXISTS (
                SELECT 1
                FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true
                  AND u.platform_role IN ('root_superadmin', 'platform_admin')
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1
                FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true
                  AND u.platform_role IN ('root_superadmin', 'platform_admin')
            )
        )
    """)
