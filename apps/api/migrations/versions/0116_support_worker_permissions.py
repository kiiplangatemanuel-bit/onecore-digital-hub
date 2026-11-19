"""Grant the existing worker narrow support queue access and align support-admin RLS.

Revision ID: 0116_support_worker_permissions
Revises: 0115_accounting_journal_reversals
"""
import sqlalchemy as sa
from alembic import op

revision = "0116_support_worker_permissions"
down_revision = "0115_accounting_journal_reversals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    api_roles = set(bind.execute(sa.text(
        "SELECT rolname FROM pg_roles WHERE rolname = 'onecore_api'"
    )).scalars().all())
    if api_roles:
        op.execute("""
            CREATE POLICY support_ticket_select_support_admin
            ON public.support_tickets FOR SELECT TO onecore_api
            USING (EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role = 'support_admin'))
        """)
        op.execute("""
            CREATE POLICY support_ticket_update_support_admin
            ON public.support_tickets FOR UPDATE TO onecore_api
            USING (EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role = 'support_admin'))
            WITH CHECK (EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role = 'support_admin'))
        """)
        op.execute("""
            CREATE POLICY support_message_insert_support_admin
            ON public.support_messages FOR INSERT TO onecore_api
            WITH CHECK (
                is_staff = true
                AND author_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                AND EXISTS (SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.is_active = true AND u.platform_role = 'support_admin')
                AND EXISTS (SELECT 1 FROM public.support_tickets t WHERE t.id = ticket_id)
            )
        """)
        op.execute("""
            CREATE POLICY support_verification_select_support_admin
            ON public.support_ticket_verifications FOR SELECT TO onecore_api
            USING (EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role = 'support_admin'))
        """)
        op.execute("""
            CREATE POLICY support_verification_insert_support_admin
            ON public.support_ticket_verifications FOR INSERT TO onecore_api
            WITH CHECK (EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role = 'support_admin'))
        """)
        op.execute("""
            CREATE POLICY support_verification_update_support_admin
            ON public.support_ticket_verifications FOR UPDATE TO onecore_api
            USING (EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role = 'support_admin'))
            WITH CHECK (
                EXISTS (SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.is_active = true AND u.platform_role = 'support_admin')
                AND EXISTS (SELECT 1 FROM public.support_tickets t WHERE t.id = ticket_id)
            )
        """)
        op.execute("""
            CREATE POLICY support_sla_policy_support_admin
            ON public.support_sla_policies FOR ALL TO onecore_api
            USING (EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role = 'support_admin'))
            WITH CHECK (EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role = 'support_admin'))
        """)
        op.execute("""
            CREATE POLICY support_sla_event_select_support_admin
            ON public.support_sla_events FOR SELECT TO onecore_api
            USING (EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role = 'support_admin'))
        """)
        op.execute("""
            CREATE POLICY support_ticket_events_select_support_admin
            ON public.support_ticket_events FOR SELECT TO onecore_api
            USING (EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role = 'support_admin'))
        """)
        op.execute("""
            CREATE POLICY support_email_outbox_select_support_admin
            ON public.support_email_outbox FOR SELECT TO onecore_api
            USING (EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role = 'support_admin'))
        """)
        op.execute("""
            CREATE POLICY support_email_outbox_update_support_admin
            ON public.support_email_outbox FOR UPDATE TO onecore_api
            USING (EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role = 'support_admin'))
            WITH CHECK (
                EXISTS (SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.is_active = true AND u.platform_role = 'support_admin')
                AND EXISTS (SELECT 1 FROM public.support_tickets t WHERE t.id = ticket_id)
            )
        """)
        op.execute("""
            CREATE POLICY support_email_outbox_insert_support_admin
            ON public.support_email_outbox FOR INSERT TO onecore_api
            WITH CHECK (
                EXISTS (SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.is_active = true AND u.platform_role = 'support_admin')
                AND EXISTS (SELECT 1 FROM public.support_tickets t WHERE t.id = ticket_id)
            )
        """)
        op.execute("""
            CREATE POLICY support_attachment_insert_support_admin
            ON public.support_attachments FOR INSERT TO onecore_api
            WITH CHECK (
                uploaded_by_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                AND EXISTS (SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.is_active = true AND u.platform_role = 'support_admin')
                AND EXISTS (SELECT 1 FROM public.support_tickets t WHERE t.id = ticket_id)
            )
        """)
        op.execute("""
            CREATE POLICY support_attachment_update_support_admin
            ON public.support_attachments FOR UPDATE TO onecore_api
            USING (
                EXISTS (SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.is_active = true AND u.platform_role = 'support_admin')
                AND EXISTS (SELECT 1 FROM public.support_tickets t WHERE t.id = ticket_id)
            )
            WITH CHECK (
                EXISTS (SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.is_active = true AND u.platform_role = 'support_admin')
                AND EXISTS (SELECT 1 FROM public.support_tickets t WHERE t.id = ticket_id)
            )
        """)
        op.execute("""
            CREATE POLICY support_notification_api_staff_insert
            ON public.support_notifications FOR INSERT TO onecore_api
            WITH CHECK (
                EXISTS (SELECT 1 FROM public.users recipient
                    WHERE recipient.id = recipient_user_id AND recipient.is_active = true
                      AND recipient.platform_role IN ('root_superadmin', 'platform_admin', 'support_admin'))
                OR EXISTS (SELECT 1 FROM public.support_tickets ticket
                    WHERE ticket.id = ticket_id
                      AND (ticket.created_by_user_id = recipient_user_id
                           OR ticket.assigned_to_user_id = recipient_user_id))
            )
        """)

    worker_roles = set(bind.execute(sa.text(
        "SELECT rolname FROM pg_roles WHERE rolname = 'onecore_identity_email_worker'"
    )).scalars().all())
    if worker_roles:
        op.execute("""
            GRANT SELECT (id, organization_id, branch_id, ticket_number, subject, contact_email,
                          guest_token_hash, status, assigned_to_user_id, created_by_user_id,
                          first_response_at, response_due_at, sla_due_at, updated_at,
                          response_sla_warning_at, response_sla_breached_at,
                          resolution_sla_warning_at, resolution_sla_breached_at)
                ON TABLE public.support_tickets TO onecore_identity_email_worker;
            GRANT UPDATE (status, updated_at, response_sla_warning_at, response_sla_breached_at,
                          resolution_sla_warning_at, resolution_sla_breached_at)
                ON TABLE public.support_tickets TO onecore_identity_email_worker;
            GRANT SELECT (id, ticket_id, ticket_number, email, token_hash, guest_token_hash,
                          last_sent_at, last_error)
                ON TABLE public.support_ticket_verifications TO onecore_identity_email_worker;
            GRANT UPDATE (last_sent_at, last_error)
                ON TABLE public.support_ticket_verifications TO onecore_identity_email_worker;
            GRANT SELECT ON TABLE public.support_email_outbox TO onecore_identity_email_worker;
            GRANT UPDATE (status, attempts, next_attempt_at, last_error, provider_message_id, sent_at)
                ON TABLE public.support_email_outbox TO onecore_identity_email_worker;
            GRANT INSERT ON TABLE public.support_ticket_events TO onecore_identity_email_worker;
            GRANT INSERT ON TABLE public.support_notifications TO onecore_identity_email_worker;
            GRANT USAGE, SELECT ON SEQUENCE public.support_ticket_events_id_seq
                TO onecore_identity_email_worker;
            GRANT USAGE, SELECT ON SEQUENCE public.support_notifications_id_seq
                TO onecore_identity_email_worker;
            GRANT SELECT (id, is_active, platform_role)
                ON TABLE public.users TO onecore_identity_email_worker;
            GRANT SELECT (id, user_id, organization_id, is_active, role)
                ON TABLE public.memberships TO onecore_identity_email_worker;
        """)
        op.execute("""
            CREATE POLICY support_notification_worker_insert
            ON public.support_notifications FOR INSERT TO onecore_identity_email_worker
            WITH CHECK (
                EXISTS (SELECT 1 FROM public.users recipient
                    WHERE recipient.id = recipient_user_id AND recipient.is_active = true)
                AND (
                    EXISTS (SELECT 1 FROM public.support_tickets ticket
                        WHERE ticket.id = ticket_id
                          AND (ticket.created_by_user_id = recipient_user_id
                               OR ticket.assigned_to_user_id = recipient_user_id))
                    OR EXISTS (SELECT 1 FROM public.users recipient
                        WHERE recipient.id = recipient_user_id
                          AND recipient.platform_role IN ('root_superadmin', 'platform_admin', 'support_admin'))
                )
            )
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for policy, table in (
        ("support_notification_api_staff_insert", "support_notifications"),
        ("support_notification_worker_insert", "support_notifications"),
        ("support_attachment_update_support_admin", "support_attachments"),
        ("support_attachment_insert_support_admin", "support_attachments"),
        ("support_email_outbox_insert_support_admin", "support_email_outbox"),
        ("support_email_outbox_update_support_admin", "support_email_outbox"),
        ("support_email_outbox_select_support_admin", "support_email_outbox"),
        ("support_ticket_events_select_support_admin", "support_ticket_events"),
        ("support_sla_event_select_support_admin", "support_sla_events"),
        ("support_sla_policy_support_admin", "support_sla_policies"),
        ("support_verification_update_support_admin", "support_ticket_verifications"),
        ("support_verification_insert_support_admin", "support_ticket_verifications"),
        ("support_verification_select_support_admin", "support_ticket_verifications"),
        ("support_message_insert_support_admin", "support_messages"),
        ("support_ticket_update_support_admin", "support_tickets"),
        ("support_ticket_select_support_admin", "support_tickets"),
    ):
        op.execute(f"DROP POLICY IF EXISTS {policy} ON public.{table}")

    worker_roles = set(op.get_bind().execute(sa.text(
        "SELECT rolname FROM pg_roles WHERE rolname = 'onecore_identity_email_worker'"
    )).scalars().all())
    if worker_roles:
        op.execute("""
            REVOKE INSERT ON TABLE public.support_notifications FROM onecore_identity_email_worker;
            REVOKE INSERT ON TABLE public.support_ticket_events FROM onecore_identity_email_worker;
            REVOKE UPDATE (status, attempts, next_attempt_at, last_error, provider_message_id, sent_at)
                ON TABLE public.support_email_outbox FROM onecore_identity_email_worker;
            REVOKE SELECT ON TABLE public.support_email_outbox FROM onecore_identity_email_worker;
            REVOKE UPDATE (last_sent_at, last_error) ON TABLE public.support_ticket_verifications
                FROM onecore_identity_email_worker;
            REVOKE SELECT (id, ticket_id, ticket_number, email, token_hash, guest_token_hash,
                           last_sent_at, last_error)
                ON TABLE public.support_ticket_verifications FROM onecore_identity_email_worker;
            REVOKE UPDATE (status, updated_at, response_sla_warning_at, response_sla_breached_at,
                           resolution_sla_warning_at, resolution_sla_breached_at)
                ON TABLE public.support_tickets FROM onecore_identity_email_worker;
            REVOKE SELECT (id, organization_id, branch_id, ticket_number, subject, contact_email,
                           guest_token_hash, status, assigned_to_user_id, created_by_user_id,
                           first_response_at, response_due_at, sla_due_at, updated_at,
                           response_sla_warning_at, response_sla_breached_at,
                           resolution_sla_warning_at, resolution_sla_breached_at)
                ON TABLE public.support_tickets FROM onecore_identity_email_worker;
            REVOKE SELECT (id, is_active, platform_role)
                ON TABLE public.users FROM onecore_identity_email_worker;
            REVOKE SELECT (id, user_id, organization_id, is_active, role)
                ON TABLE public.memberships FROM onecore_identity_email_worker;
            REVOKE USAGE, SELECT ON SEQUENCE public.support_ticket_events_id_seq
                FROM onecore_identity_email_worker;
            REVOKE USAGE, SELECT ON SEQUENCE public.support_notifications_id_seq
                FROM onecore_identity_email_worker;
        """)
