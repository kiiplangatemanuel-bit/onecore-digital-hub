"""Grant the API role least-privilege access to support workflow tables.

Revision ID: 0131_support_api_table_privileges
Revises: 0130_public_support_audit_rls
"""
from alembic import op
import sqlalchemy as sa


revision = "0131_support_api_table_privileges"
down_revision = "0130_public_support_audit_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    roles = set(bind.execute(sa.text("""
        SELECT rolname FROM pg_roles
        WHERE rolname IN ('onecore_api', 'onecore_ci_runtime')
    """)).scalars().all())
    if "onecore_api" not in roles:
        raise RuntimeError("onecore_api role must exist before support API grants are applied")
    role_list = ", ".join('"' + role.replace('"', '""') + '"' for role in sorted(roles))

    # These tables were added after the original support ticket grants. The
    # API uses them for public verification, ticket history, notifications and
    # attachment metadata. Existing RLS policies remain authoritative.
    op.execute(f"""
        GRANT SELECT, INSERT, UPDATE
            ON TABLE public.support_ticket_verifications,
                     public.support_notifications,
                     public.support_attachments
            TO {role_list};
        GRANT SELECT, INSERT
            ON TABLE public.support_ticket_events
            TO {role_list};
        GRANT USAGE, SELECT
            ON SEQUENCE public.support_ticket_verifications_id_seq,
                          public.support_notifications_id_seq,
                          public.support_attachments_id_seq,
                          public.support_ticket_events_id_seq
            TO {role_list};
    """)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    roles = set(bind.execute(sa.text("""
        SELECT rolname FROM pg_roles
        WHERE rolname IN ('onecore_api', 'onecore_ci_runtime')
    """)).scalars().all())
    if not roles:
        return
    role_list = ", ".join('"' + role.replace('"', '""') + '"' for role in sorted(roles))
    op.execute(f"""
        REVOKE SELECT, INSERT, UPDATE
            ON TABLE public.support_ticket_verifications,
                     public.support_notifications,
                     public.support_attachments
            FROM {role_list};
        REVOKE SELECT, INSERT
            ON TABLE public.support_ticket_events
            FROM {role_list};
        REVOKE USAGE, SELECT
            ON SEQUENCE public.support_ticket_verifications_id_seq,
                          public.support_notifications_id_seq,
                          public.support_attachments_id_seq,
                          public.support_ticket_events_id_seq
            FROM {role_list};
    """)
