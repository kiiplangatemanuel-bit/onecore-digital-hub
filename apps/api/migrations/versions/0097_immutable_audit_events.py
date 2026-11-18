"""Protect audit history from mutation; allow only Root Superadmin deletion with a tombstone.

Revision ID: 0097_immutable_audit_events
Revises: 0096_pos_refund_provider_reference_unique
"""
from alembic import op

revision = "0097_immutable_audit_events"
down_revision = "0096_pos_refund_provider_reference_unique"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("""
        CREATE OR REPLACE FUNCTION public.onecore_is_root_superadmin()
        RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT EXISTS (
                SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true
                  AND u.platform_role = 'root_superadmin'
            )
        $$
    """)
    op.execute("GRANT EXECUTE ON FUNCTION public.onecore_is_root_superadmin() TO PUBLIC")
    op.execute("""
        CREATE OR REPLACE FUNCTION public.onecore_guard_audit_event_mutation()
        RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                RAISE EXCEPTION 'audit_events are immutable; updates are forbidden'
                    USING ERRCODE = '42501';
            END IF;
            IF TG_OP = 'DELETE' THEN
                IF current_setting('app.audit_admin_delete', true) IS DISTINCT FROM 'on'
                   OR NOT public.onecore_is_root_superadmin() THEN
                    RAISE EXCEPTION 'audit_events may only be deleted by Root Superadmin through the audited administration workflow'
                        USING ERRCODE = '42501';
                END IF;
                RETURN OLD;
            END IF;
            RETURN NEW;
        END
        $$
    """)
    op.execute("""
        CREATE POLICY audit_event_delete_root ON public.audit_events
        FOR DELETE USING (
            public.onecore_is_root_superadmin()
            AND current_setting('app.audit_admin_delete', true) = 'on'
        )
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_events_immutable
        BEFORE UPDATE OR DELETE ON public.audit_events
        FOR EACH ROW EXECUTE FUNCTION public.onecore_guard_audit_event_mutation()
    """)
    op.execute("""
        REVOKE UPDATE, DELETE, TRUNCATE ON TABLE public.audit_events FROM PUBLIC
    """)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("DROP TRIGGER IF EXISTS trg_audit_events_immutable ON public.audit_events")
    op.execute("DROP POLICY IF EXISTS audit_event_delete_root ON public.audit_events")
    op.execute("DROP FUNCTION IF EXISTS public.onecore_guard_audit_event_mutation()")
    op.execute("DROP FUNCTION IF EXISTS public.onecore_is_root_superadmin()")
