"""Make support notification branch checks independent of parent-ticket RLS.

Revision ID: 0131_support_notification_branch_rls
Revises: 0130_public_support_audit_rls
"""
from alembic import op


revision = "0131_support_notification_branch_rls"
down_revision = "0130_public_support_audit_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    # The notification policy must inspect its parent ticket even for public
    # guest submissions, where the request has no app.user_id. A normal
    # subquery is subject to support_tickets RLS and can therefore hide the
    # just-created parent row. This narrowly-scoped SECURITY DEFINER predicate
    # reads only the ticket's branch_id and returns a boolean; it never exposes
    # ticket data. Its owner is the migration role, which bypasses table RLS.
    op.execute("""
        CREATE OR REPLACE FUNCTION public.onecore_support_ticket_branch_allowed(
            p_ticket_id bigint
        )
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $function$
            SELECT COALESCE((
                SELECT
                    t.branch_id IS NULL
                    OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
                    OR (
                        NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                        AND t.branch_id::text = ANY(
                            string_to_array(current_setting('app.branch_scope', true), ',')
                        )
                    )
                FROM public.support_tickets AS t
                WHERE t.id = p_ticket_id
            ), false)
        $function$
    """)
    op.execute("""
        ALTER FUNCTION public.onecore_support_ticket_branch_allowed(bigint)
        OWNER TO postgres
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION public.onecore_support_ticket_branch_allowed(bigint)
        FROM PUBLIC
    """)
    op.execute("""
        GRANT EXECUTE ON FUNCTION public.onecore_support_ticket_branch_allowed(bigint)
        TO onecore_api
    """)


    op.execute("""
        CREATE OR REPLACE FUNCTION public.onecore_support_notification_recipient_allowed(
            p_ticket_id bigint,
            p_recipient_user_id bigint
        )
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $function$
            SELECT EXISTS (
                SELECT 1
                FROM public.users AS recipient
                WHERE recipient.id = p_recipient_user_id
                  AND recipient.is_active = true
                  AND (
                    recipient.platform_role IN ('root_superadmin', 'platform_admin', 'support_admin')
                    OR EXISTS (
                        SELECT 1
                        FROM public.support_tickets AS ticket
                        WHERE ticket.id = p_ticket_id
                          AND (
                            ticket.created_by_user_id = p_recipient_user_id
                            OR ticket.assigned_to_user_id = p_recipient_user_id
                          )
                    )
                  )
            )
        $function$
    """)
    op.execute("""
        ALTER FUNCTION public.onecore_support_notification_recipient_allowed(bigint, bigint)
        OWNER TO postgres
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION public.onecore_support_notification_recipient_allowed(bigint, bigint)
        FROM PUBLIC
    """)
    op.execute("""
        GRANT EXECUTE ON FUNCTION public.onecore_support_notification_recipient_allowed(bigint, bigint)
        TO onecore_api
    """)
    op.execute("""
        DROP POLICY IF EXISTS support_notification_insert
        ON public.support_notifications
    """)
    op.execute("""
        DROP POLICY IF EXISTS support_notification_api_staff_insert
        ON public.support_notifications
    """)
    # Production may already contain this policy from a manually applied
    # hotfix; make the Alembic upgrade safe to rerun in that state.
    op.execute("""
        DROP POLICY IF EXISTS support_notification_api_insert
        ON public.support_notifications
    """)
    op.execute("""
        CREATE POLICY support_notification_api_insert
        ON public.support_notifications
        FOR INSERT
        TO onecore_api
        WITH CHECK (
            public.onecore_support_notification_recipient_allowed(ticket_id, recipient_user_id)
        )
    """)

    op.execute("""
        DROP POLICY IF EXISTS onecore_branch_scope_restrictive
        ON public.support_notifications
    """)
    op.execute("""
        CREATE POLICY onecore_branch_scope_restrictive
        ON public.support_notifications
        AS RESTRICTIVE
        FOR ALL
        TO onecore_api
        USING (public.onecore_support_ticket_branch_allowed(ticket_id))
        WITH CHECK (public.onecore_support_ticket_branch_allowed(ticket_id))
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    op.execute("""
        DROP POLICY IF EXISTS onecore_branch_scope_restrictive
        ON public.support_notifications
    """)
    op.execute("""
        CREATE POLICY onecore_branch_scope_restrictive
        ON public.support_notifications
        AS RESTRICTIVE
        FOR ALL
        TO onecore_api
        USING (
            EXISTS (
                SELECT 1
                FROM public.support_tickets AS t
                WHERE t.id = support_notifications.ticket_id
                  AND (
                    t.branch_id IS NULL
                    OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
                    OR (
                        NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                        AND t.branch_id::text = ANY(
                            string_to_array(current_setting('app.branch_scope', true), ',')
                        )
                    )
                  )
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1
                FROM public.support_tickets AS t
                WHERE t.id = support_notifications.ticket_id
                  AND (
                    t.branch_id IS NULL
                    OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
                    OR (
                        NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                        AND t.branch_id::text = ANY(
                            string_to_array(current_setting('app.branch_scope', true), ',')
                        )
                    )
                  )
            )
        )
    """)
    # Remove the policy that calls the SECURITY DEFINER function before
    # dropping that function. Restore the original insert policy from 0114 so
    # the downgrade returns the schema to its pre-0131 authorization state.
    op.execute("""
        DROP POLICY IF EXISTS support_notification_api_insert
        ON public.support_notifications
    """)
    op.execute("""
        CREATE POLICY support_notification_insert ON public.support_notifications
        FOR INSERT WITH CHECK (
            EXISTS (SELECT 1 FROM public.users u WHERE u.id = recipient_user_id AND u.is_active = true
                    AND u.platform_role IN ('root_superadmin','platform_admin'))
            OR EXISTS (SELECT 1 FROM public.support_tickets t
                       WHERE t.id = ticket_id AND t.created_by_user_id = recipient_user_id)
        )
    """)
    op.execute("""
        DROP FUNCTION IF EXISTS public.onecore_support_notification_recipient_allowed(bigint, bigint)
    """)
    op.execute("""
        DROP FUNCTION IF EXISTS public.onecore_support_ticket_branch_allowed(bigint)
    """)
