"""Restrict public execution of audit SECURITY DEFINER functions.

Revision ID: 0100_restrict_audit_definer_execution
Revises: 0099_merge_current_feature_heads
"""
from alembic import op


revision = "0100_restrict_audit_definer_execution"
down_revision = "0099_merge_current_feature_heads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # The trigger function is invoked by PostgreSQL's trigger machinery; it is
    # not a public RPC. Remove the default PUBLIC EXECUTE privilege.
    op.execute(
        "REVOKE EXECUTE ON FUNCTION public.onecore_guard_audit_event_mutation() FROM PUBLIC"
    )
    op.execute(
        "REVOKE EXECUTE ON FUNCTION public.onecore_is_root_superadmin() FROM PUBLIC"
    )

    # Remove any explicit grants left by older environments as well. Supabase
    # provides these roles, while plain CI PostgreSQL may not.
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                EXECUTE 'REVOKE EXECUTE ON FUNCTION public.onecore_guard_audit_event_mutation() FROM anon';
                EXECUTE 'REVOKE EXECUTE ON FUNCTION public.onecore_is_root_superadmin() FROM anon';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                EXECUTE 'REVOKE EXECUTE ON FUNCTION public.onecore_guard_audit_event_mutation() FROM authenticated';
                EXECUTE 'REVOKE EXECUTE ON FUNCTION public.onecore_is_root_superadmin() FROM authenticated';
            END IF;
        END
        $$;
    """)

    # RLS policies call this predicate as the API's transaction-local role.
    # No browser-facing role receives EXECUTE.
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.onecore_is_root_superadmin() TO onecore_api"
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # Restore the historical public grants only when explicitly downgrading.
    # Normal upgrades must keep these SECURITY DEFINER functions private.
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.onecore_guard_audit_event_mutation() TO PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.onecore_is_root_superadmin() TO PUBLIC"
    )
