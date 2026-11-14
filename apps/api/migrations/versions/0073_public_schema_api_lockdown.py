"""Lock down Supabase public-schema access to the trusted OneCore API role."""
from alembic import op
import sqlalchemy as sa

revision = "0073_public_schema_api_lockdown"
down_revision = "0072_managed_file_versions"
branch_labels = None
depends_on = None

# Account-global tables used by the FastAPI identity and authorization layer.
# These are not tenant tables; access is restricted to the trusted backend role.
_BACKEND_TABLES = (
    "users",
    "organizations",
    "notice_dismissals",
    "email_verifications",
    "portal_authorization_codes",
    "password_reset_tokens",
    "user_mfa_factors",
    "mfa_recovery_codes",
    "mfa_challenges",
)


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # OneCore's browser talks only to FastAPI. Supabase Data API roles must not
    # receive direct access to the public-schema application database.
    op.execute(
        "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, anon, authenticated"
    )
    op.execute(
        "REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC, anon, authenticated"
    )
    op.execute(
        "REVOKE CREATE ON SCHEMA public FROM PUBLIC, anon, authenticated"
    )

    for table in _BACKEND_TABLES:
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
        # Idempotent for a security hotfix applied before the Alembic release.
        op.execute(f"DROP POLICY IF EXISTS onecore_backend_only ON public.{table}")
        op.execute(f"""
            CREATE POLICY onecore_backend_only ON public.{table}
            FOR ALL TO onecore_api
            USING (true)
            WITH CHECK (true)
        """)
        # These tables are account-global, and the API role needs explicit
        # table/sequence rights after broad Data API grants are revoked.
        op.execute(
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{table} TO onecore_api"
        )
        sequence = bind.execute(
            sa.text("SELECT pg_get_serial_sequence(:table_name, 'id')"),
            {"table_name": f"public.{table}"},
        ).scalar_one_or_none()
        if sequence:
            op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_api")

    # Preserve the encrypted outbox's column-level API updates. The API
    # can enqueue and cancel its own messages, but cannot mark them delivered,
    # change retry state, or delete messages. The worker owns delivery updates.
    op.execute("REVOKE ALL ON TABLE public.identity_email_deliveries FROM onecore_api")
    op.execute("GRANT SELECT, INSERT ON TABLE public.identity_email_deliveries TO onecore_api")
    op.execute(
        "GRANT UPDATE (status, last_error, updated_at) "
        "ON TABLE public.identity_email_deliveries TO onecore_api"
    )
    op.execute(
        "GRANT USAGE, SELECT ON SEQUENCE public.identity_email_deliveries_id_seq TO onecore_api"
    )
    op.execute(
        "GRANT SELECT, UPDATE ON TABLE public.identity_email_deliveries "
        "TO onecore_identity_email_worker"
    )

    # Alembic's bookkeeping table is migration-owner-only and must not be
    # visible to the Data API or the runtime API role.
    op.execute("ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.alembic_version FORCE ROW LEVEL SECURITY")

    # SECURITY DEFINER helpers are called by the trusted API role from RLS
    # policies/triggers. Remove default PostgREST EXECUTE access and grant only
    # the backend role. Pin search_path to avoid object-shadowing attacks.
    op.execute(
        "REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC, anon, authenticated"
    )
    op.execute("GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO onecore_api")
    op.execute("""
        DO $$
        DECLARE
            item record;
        BEGIN
            FOR item IN
                SELECT p.oid::regprocedure AS signature
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'public' AND p.prosecdef
            LOOP
                EXECUTE format(
                    'ALTER FUNCTION %s SET search_path = pg_catalog, public',
                    item.signature
                );
                EXECUTE format(
                    'GRANT EXECUTE ON FUNCTION %s TO onecore_api',
                    item.signature
                );
            END LOOP;
        END
        $$;
    """)

    # Pin the remaining public trigger helpers flagged by the Supabase
    # advisor, even though they are SECURITY INVOKER functions.
    for function_name in (
        "onecore_guard_sacco_loan_disbursement",
        "onecore_require_verified_sacco_disbursement",
        "onecore_reject_sacco_ledger_mutation",
    ):
        op.execute(
            f"ALTER FUNCTION public.{function_name}() SET search_path = pg_catalog, public"
        )

    # New tables/functions created by future Alembic revisions must not inherit
    # Supabase's broad default API grants.
    op.execute("""
        DO $$
        DECLARE
            owner_name name := current_user;
        BEGIN
            EXECUTE format(
                'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public '
                'REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated',
                owner_name
            );
            EXECUTE format(
                'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public '
                'REVOKE ALL ON SEQUENCES FROM PUBLIC, anon, authenticated',
                owner_name
            );
            EXECUTE format(
                'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public '
                'REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC, anon, authenticated',
                owner_name
            );
        END
        $$;
    """)


def downgrade():
    # Intentionally do not restore broad anon/authenticated grants. Reopening
    # direct access to identity and tenant data is not a safe automatic rollback.
    pass
