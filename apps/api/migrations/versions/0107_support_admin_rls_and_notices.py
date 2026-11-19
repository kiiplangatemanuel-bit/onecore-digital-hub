"""Grant support-admin access through narrow support RLS policies and notify participants.

Revision ID: 0107_support_admin_rls_and_notices
Revises: 0106_global_notice_recipient_read
"""
from alembic import op


revision = "0107_support_admin_rls_and_notices"
down_revision = "0106_global_notice_recipient_read"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The support_admin API permission set was ahead of the production RLS
    # allow-list. Add narrow policies for that exact role; do not broaden
    # organization membership or guest-token access.
    op.execute("""
        CREATE POLICY audit_event_support_admin_insert
        ON public.audit_events
        FOR INSERT TO onecore_api
        WITH CHECK (
            actor_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            AND action LIKE 'support.%'
            AND resource_type = 'support_ticket'
            AND EXISTS (
                SELECT 1 FROM public.users AS actor
                WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND actor.is_active = true
                  AND actor.platform_role = 'support_admin'
            )
            AND EXISTS (
                SELECT 1 FROM public.support_tickets AS ticket
                WHERE ticket.ticket_number = audit_events.resource_id
                  AND ticket.organization_id IS NOT DISTINCT FROM audit_events.organization_id
            )
        )
    """)
    op.execute("""
        CREATE POLICY support_ticket_support_admin_read
        ON public.support_tickets
        FOR SELECT TO onecore_api
        USING (EXISTS (
            SELECT 1 FROM public.users AS actor
            WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
              AND actor.is_active = true
              AND actor.platform_role = 'support_admin'
        ))
    """)
    op.execute("""
        CREATE POLICY support_ticket_support_admin_update
        ON public.support_tickets
        FOR UPDATE TO onecore_api
        USING (EXISTS (
            SELECT 1 FROM public.users AS actor
            WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
              AND actor.is_active = true
              AND actor.platform_role = 'support_admin'
        ))
        WITH CHECK (EXISTS (
            SELECT 1 FROM public.users AS actor
            WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
              AND actor.is_active = true
              AND actor.platform_role = 'support_admin'
        ))
    """)
    op.execute("""
        CREATE POLICY support_message_support_admin_insert
        ON public.support_messages
        FOR INSERT TO onecore_api
        WITH CHECK (
            is_staff = true
            AND author_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            AND EXISTS (
                SELECT 1 FROM public.users AS actor
                WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND actor.is_active = true
                  AND actor.platform_role = 'support_admin'
            )
        )
    """)
    op.execute("""
        CREATE POLICY support_attachment_support_admin_update
        ON public.support_attachments
        FOR UPDATE TO onecore_api
        USING (
            EXISTS (
                SELECT 1 FROM public.users AS actor
                WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND actor.is_active = true
                  AND actor.platform_role = 'support_admin'
            )
            AND EXISTS (
                SELECT 1 FROM public.support_tickets AS ticket
                WHERE ticket.id = support_attachments.ticket_id
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM public.users AS actor
                WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND actor.is_active = true
                  AND actor.platform_role = 'support_admin'
            )
            AND EXISTS (
                SELECT 1 FROM public.support_tickets AS ticket
                WHERE ticket.id = support_attachments.ticket_id
            )
        )
    """)
    # A customer reply may enqueue a notice only for the support team and only
    # when the same transaction contains that customer's authenticated reply.
    op.execute("""
        CREATE POLICY system_notice_support_user_reply_insert
        ON public.system_notices
        FOR INSERT TO onecore_api
        WITH CHECK (
            organization_id IS NULL
            AND status = 'published'
            AND created_by = NULLIF(current_setting('app.user_id', true), '')::integer
            AND (audience::jsonb -> 'user_ids') IS NULL
            AND (audience::jsonb -> 'platform_roles') @>
                '["root_superadmin", "support_admin"]'::jsonb
            AND EXISTS (
                SELECT 1
                FROM public.support_tickets AS ticket
                JOIN public.support_messages AS message
                  ON message.ticket_id = ticket.id
                WHERE ticket.id =
                    (audience::jsonb ->> 'support_ticket_id')::integer
                  AND message.author_user_id =
                    NULLIF(current_setting('app.user_id', true), '')::integer
                  AND message.is_staff = false
            )
        )
    """)
    # A staff reply may notify only the authenticated ticket creator, never an
    # arbitrary user chosen by the support operator.
    op.execute("""
        CREATE POLICY system_notice_support_staff_reply_insert
        ON public.system_notices
        FOR INSERT TO onecore_api
        WITH CHECK (
            organization_id IS NULL
            AND status = 'published'
            AND created_by = NULLIF(current_setting('app.user_id', true), '')::integer
            AND EXISTS (
                SELECT 1
                FROM public.support_tickets AS ticket
                JOIN public.support_messages AS message
                  ON message.ticket_id = ticket.id
                WHERE ticket.id =
                    (audience::jsonb ->> 'support_ticket_id')::integer
                  AND ticket.created_by_user_id IS NOT NULL
                  AND (audience::jsonb -> 'user_ids') =
                    jsonb_build_array(ticket.created_by_user_id)
                  AND (audience::jsonb -> 'platform_roles') IS NULL
                  AND message.author_user_id =
                    NULLIF(current_setting('app.user_id', true), '')::integer
                  AND message.is_staff = true
            )
        )
    """)


def downgrade() -> None:
    for table, policy in (
        ("system_notices", "system_notice_support_staff_reply_insert"),
        ("audit_events", "audit_event_support_admin_insert"),
        ("system_notices", "system_notice_support_user_reply_insert"),
        ("support_attachments", "support_attachment_support_admin_update"),
        ("support_messages", "support_message_support_admin_insert"),
        ("support_tickets", "support_ticket_support_admin_update"),
        ("support_tickets", "support_ticket_support_admin_read"),
    ):
        op.execute(f"DROP POLICY IF EXISTS {policy} ON public.{table}")
