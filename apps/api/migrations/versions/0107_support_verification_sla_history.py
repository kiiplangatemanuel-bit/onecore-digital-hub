"""Support ownership verification, SLA timestamps and ticket event history.

Revision ID: 0107_support_verification_sla_history
Revises: 0106_support_internal_notes
"""
import sqlalchemy as sa
from alembic import op

revision = "0107_support_verification_sla_history"
down_revision = "0106_support_internal_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    op.add_column("support_tickets", sa.Column("response_due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("first_response_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_support_tickets_response_due_at", "support_tickets", ["response_due_at"])
    op.create_index("ix_support_tickets_sla_due_at", "support_tickets", ["sla_due_at"])
    op.create_table(
        "support_ticket_verifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ticket_number", sa.String(32), nullable=False),
        sa.Column("guest_token_hash", sa.String(64), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(120), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_support_ticket_verifications_ticket_id", "support_ticket_verifications", ["ticket_id"])
    op.create_index("ix_support_ticket_verifications_email", "support_ticket_verifications", ["email"])
    op.create_index("ix_support_ticket_verifications_ticket_number", "support_ticket_verifications", ["ticket_number"])
    op.create_index("ix_support_ticket_verifications_token_hash", "support_ticket_verifications", ["token_hash"], unique=True)
    op.create_index("ix_support_ticket_verifications_expires_at", "support_ticket_verifications", ["expires_at"])
    op.create_table(
        "support_ticket_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("previous_value", sa.String(120), nullable=False, server_default=""),
        sa.Column("new_value", sa.String(120), nullable=False, server_default=""),
        sa.Column("reason", sa.String(1000), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_support_ticket_events_ticket_id", "support_ticket_events", ["ticket_id"])
    op.create_index("ix_support_ticket_events_event_type", "support_ticket_events", ["event_type"])
    if bind.dialect.name == "postgresql":
        for table in ("support_ticket_verifications", "support_ticket_events"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute("""
            CREATE POLICY support_verification_select ON support_ticket_verifications
            FOR SELECT USING (
                token_hash = NULLIF(current_setting('app.support_verification_token_hash', true), '')
                OR (ticket_number = NULLIF(current_setting('app.support_ticket_reference', true), '')
                    AND lower(email) = lower(NULLIF(current_setting('app.support_ticket_email', true), '')))
                OR EXISTS (SELECT 1 FROM users u WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                           AND u.is_active = true AND u.platform_role IN ('root_superadmin','platform_admin'))
            )
        """)
        op.execute("""
            CREATE POLICY support_verification_insert ON support_ticket_verifications
            FOR INSERT WITH CHECK (
                guest_token_hash = NULLIF(current_setting('app.support_guest_token_hash', true), '')
                OR EXISTS (SELECT 1 FROM users u WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                           AND u.is_active = true AND u.platform_role IN ('root_superadmin','platform_admin'))
            )
        """)
        op.execute("""
            CREATE POLICY support_verification_update ON support_ticket_verifications
            FOR UPDATE USING (
                token_hash = NULLIF(current_setting('app.support_verification_token_hash', true), '')
                OR (ticket_number = NULLIF(current_setting('app.support_ticket_reference', true), '')
                    AND lower(email) = lower(NULLIF(current_setting('app.support_ticket_email', true), '')))
                OR EXISTS (SELECT 1 FROM users u WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                           AND u.is_active = true AND u.platform_role IN ('root_superadmin','platform_admin'))
            ) WITH CHECK (true)
        """)
        op.execute("""
            CREATE POLICY support_ticket_events_select ON support_ticket_events
            FOR SELECT USING (
                EXISTS (SELECT 1 FROM users u WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                        AND u.is_active = true AND u.platform_role IN ('root_superadmin','platform_admin'))
            )
        """)
        op.execute("""
            CREATE POLICY support_ticket_events_insert ON support_ticket_events
            FOR INSERT WITH CHECK (
                actor_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                OR actor_user_id IS NULL
            )
        """)
        op.execute("""
            CREATE POLICY support_ticket_resend_select ON support_tickets
            FOR SELECT USING (
                created_by_user_id IS NULL
                AND ticket_number = NULLIF(current_setting('app.support_ticket_reference', true), '')
                AND lower(contact_email) = lower(NULLIF(current_setting('app.support_ticket_email', true), ''))
            )
        """)
        op.execute("""
            CREATE POLICY support_ticket_verify_select ON support_tickets
            FOR SELECT USING (
                EXISTS (SELECT 1 FROM support_ticket_verifications v
                        WHERE v.ticket_id = support_tickets.id
                        AND v.token_hash = NULLIF(current_setting('app.support_verification_token_hash', true), ''))
            )
        """)
        op.execute("""
            CREATE POLICY support_ticket_verify_update ON support_tickets
            FOR UPDATE USING (
                EXISTS (SELECT 1 FROM support_ticket_verifications v
                        WHERE v.ticket_id = support_tickets.id
                        AND v.token_hash = NULLIF(current_setting('app.support_verification_token_hash', true), ''))
            ) WITH CHECK (true)
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for policy, table in (
            ("support_ticket_resend_select", "support_tickets"),
            ("support_ticket_verify_update", "support_tickets"),
            ("support_ticket_verify_select", "support_tickets"),
            ("support_ticket_events_insert", "support_ticket_events"),
            ("support_ticket_events_select", "support_ticket_events"),
            ("support_verification_update", "support_ticket_verifications"),
            ("support_verification_insert", "support_ticket_verifications"),
            ("support_verification_select", "support_ticket_verifications"),
        ):
            op.execute(f"DROP POLICY IF EXISTS {policy} ON {table}")
        for table in ("support_ticket_verifications", "support_ticket_events"):
            op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_support_ticket_events_event_type", table_name="support_ticket_events")
    op.drop_index("ix_support_ticket_events_ticket_id", table_name="support_ticket_events")
    op.drop_table("support_ticket_events")
    op.drop_index("ix_support_ticket_verifications_expires_at", table_name="support_ticket_verifications")
    op.drop_index("ix_support_ticket_verifications_token_hash", table_name="support_ticket_verifications")
    op.drop_index("ix_support_ticket_verifications_ticket_number", table_name="support_ticket_verifications")
    op.drop_index("ix_support_ticket_verifications_email", table_name="support_ticket_verifications")
    op.drop_index("ix_support_ticket_verifications_ticket_id", table_name="support_ticket_verifications")
    op.drop_table("support_ticket_verifications")
    op.drop_index("ix_support_tickets_sla_due_at", table_name="support_tickets")
    op.drop_index("ix_support_tickets_response_due_at", table_name="support_tickets")
    op.drop_column("support_tickets", "closed_at")
    op.drop_column("support_tickets", "resolved_at")
    op.drop_column("support_tickets", "first_response_at")
    op.drop_column("support_tickets", "sla_due_at")
    op.drop_column("support_tickets", "response_due_at")
