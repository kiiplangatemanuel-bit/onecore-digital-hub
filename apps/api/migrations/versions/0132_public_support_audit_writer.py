"""Write public support audit events through a narrowly scoped definer function.

Revision ID: 0132_public_support_audit_writer
Revises: 0131_support_notification_branch_rls
"""
from alembic import op


revision = "0132_public_support_audit_writer"
down_revision = "0131_support_notification_branch_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    op.execute("""
        CREATE OR REPLACE FUNCTION public.onecore_insert_public_support_audit(
            p_ticket_number text,
            p_guest_token_hash text
        )
        RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        BEGIN
            IF p_ticket_number IS NULL OR p_guest_token_hash IS NULL
               OR length(p_guest_token_hash) < 32
               OR NOT EXISTS (
                    SELECT 1
                    FROM public.support_tickets t
                    WHERE t.ticket_number = p_ticket_number
                      AND t.guest_token_hash = p_guest_token_hash
                      AND t.created_by_user_id IS NULL
                      AND t.organization_id IS NULL
               ) THEN
                RAISE EXCEPTION 'Public support audit authorization failed'
                    USING ERRCODE = '42501';
            END IF;

            INSERT INTO public.audit_events (
                organization_id, actor_user_id, action, resource_type,
                resource_id, detail, created_at
            ) VALUES (
                NULL, NULL, 'support.ticket.created', 'support_ticket',
                p_ticket_number, '', now()
            );
        END;
        $$;
    """)
    op.execute("""
        ALTER FUNCTION public.onecore_insert_public_support_audit(text, text)
        OWNER TO postgres
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION public.onecore_insert_public_support_audit(text, text)
        FROM PUBLIC
    """)
    op.execute("""
        GRANT EXECUTE ON FUNCTION public.onecore_insert_public_support_audit(text, text)
        TO onecore_api
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
        DROP FUNCTION IF EXISTS public.onecore_insert_public_support_audit(text, text)
    """)
