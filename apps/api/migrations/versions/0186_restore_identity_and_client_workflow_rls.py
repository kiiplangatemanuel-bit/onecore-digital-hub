"""Restore required account-global and tenant RLS controls after schema drift.

Revision ID: 0186_restore_identity_and_client_workflow_rls
Revises: 0185_portal_workflow_runtime_grants
"""
from alembic import op

revision = "0186_restore_identity_and_client_workflow_rls"
down_revision = "0185_portal_workflow_runtime_grants"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # Account-global identity and MFA tables are backend-only. Keep forced RLS
    # and scope the permissive policy exclusively to the trusted API role.
    backend_tables = (
        "users",
        "organizations",
        "mfa_challenges",
        "mfa_recovery_codes",
    )
    for table in backend_tables:
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS onecore_backend_only ON public.{table}")
        op.execute(f"""
            CREATE POLICY onecore_backend_only ON public.{table}
            FOR ALL TO onecore_api
            USING (true)
            WITH CHECK (true)
        """)
        op.execute(
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{table} TO onecore_api"
        )
        sequence = bind.exec_driver_sql(
            f"SELECT pg_get_serial_sequence('public.{table}', 'id')"
        ).scalar_one_or_none()
        if sequence:
            op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_api")

    # Client implementation tasks are tenant-owned. Preserve organization
    # isolation and the platform-admin escape hatch used by Superadmin.
    op.execute(
        "ALTER TABLE public.client_implementation_tasks ENABLE ROW LEVEL SECURITY"
    )
    op.execute(
        "ALTER TABLE public.client_implementation_tasks FORCE ROW LEVEL SECURITY"
    )
    op.execute(
        "DROP POLICY IF EXISTS tenant_scope_access ON public.client_implementation_tasks"
    )
    op.execute("""
        CREATE POLICY tenant_scope_access ON public.client_implementation_tasks
        FOR ALL
        USING (
            (
                organization_id IS NOT NULL
                AND EXISTS (
                    SELECT 1 FROM public.memberships m
                    WHERE m.organization_id = client_implementation_tasks.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
            )
            OR organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
            OR public.onecore_is_platform_admin()
        )
        WITH CHECK (
            (
                organization_id IS NOT NULL
                AND EXISTS (
                    SELECT 1 FROM public.memberships m
                    WHERE m.organization_id = client_implementation_tasks.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
            )
            OR organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
            OR public.onecore_is_platform_admin()
        )
    """)
    op.execute("""
        GRANT SELECT, INSERT, UPDATE, DELETE
        ON TABLE public.client_implementation_tasks TO onecore_api
    """)
    sequence = bind.exec_driver_sql(
        "SELECT pg_get_serial_sequence('public.client_implementation_tasks', 'id')"
    ).scalar_one_or_none()
    if sequence:
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_api")


def downgrade():
    # Security controls are intentionally not removed by an automatic downgrade.
    pass
