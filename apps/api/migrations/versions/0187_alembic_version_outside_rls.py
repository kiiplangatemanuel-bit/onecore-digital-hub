"""Keep Alembic migration bookkeeping outside application RLS.

Revision ID: 0187_alembic_version_outside_rls
Revises: 0186_restore_identity_and_client_workflow_rls
"""
from alembic import op

revision = "0187_alembic_version_outside_rls"
down_revision = "0186_restore_identity_and_client_workflow_rls"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # Alembic must update this metadata table while the API runtime role remains
    # NOBYPASSRLS. This is migration bookkeeping, not application data.
    op.execute("ALTER TABLE public.alembic_version NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.alembic_version DISABLE ROW LEVEL SECURITY")

    # Keep the table private to its owner/migration connection. Removing RLS
    # must not expose migration history to API or Supabase browser roles.
    op.execute("""
        REVOKE ALL ON TABLE public.alembic_version
        FROM PUBLIC, anon, authenticated, onecore_api,
             onecore_login, onecore_identity_email_worker
    """)


def downgrade():
    # Deliberately retain the safe migration-metadata exception on downgrade.
    pass
