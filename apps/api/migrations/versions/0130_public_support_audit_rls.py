"""Allow a guest to write only the audit event for their own public support ticket.

Revision ID: 0130_public_support_audit_rls
Revises: 0129_hr_employee_department
"""
from alembic import op


revision = "0130_public_support_audit_rls"
down_revision = "0129_hr_employee_department"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    # Public visitors have no app.user_id. Permit exactly one audit action,
    # and bind it to the guest ticket already authorized by the transaction-
    # local support token hash. This does not grant general guest access to
    # audit_events or allow guests to audit organization-owned tickets.
    op.execute("""
        CREATE POLICY audit_event_public_support_ticket_insert
        ON public.audit_events
        FOR INSERT TO onecore_api
        WITH CHECK (
            organization_id IS NULL
            AND actor_user_id IS NULL
            AND action = 'support.ticket.created'
            AND resource_type = 'support_ticket'
            AND EXISTS (
                SELECT 1
                FROM public.support_tickets AS ticket
                WHERE ticket.ticket_number = audit_events.resource_id
                  AND ticket.organization_id IS NULL
                  AND ticket.created_by_user_id IS NULL
                  AND ticket.guest_token_hash =
                      NULLIF(current_setting('app.support_guest_token_hash', true), '')
            )
        )
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute(
        "DROP POLICY IF EXISTS audit_event_public_support_ticket_insert ON public.audit_events"
    )
