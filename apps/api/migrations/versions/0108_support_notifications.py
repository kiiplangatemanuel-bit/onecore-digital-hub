"""Persist support inbox notifications.

Revision ID: 0108_support_notifications
Revises: 0107_support_verification_sla_history
"""
import sqlalchemy as sa
from alembic import op

revision = "0108_support_notifications"
down_revision = "0107_support_verification_sla_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "support_notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("notification_type", sa.String(48), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("message", sa.String(1000), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_support_notifications_ticket_id", "support_notifications", ["ticket_id"])
    op.create_index("ix_support_notifications_recipient_user_id", "support_notifications", ["recipient_user_id"])
    op.create_index("ix_support_notifications_notification_type", "support_notifications", ["notification_type"])
    op.create_index("ix_support_notification_recipient_read_created", "support_notifications", ["recipient_user_id", "read_at", "created_at"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE support_notifications ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE support_notifications FORCE ROW LEVEL SECURITY")
        op.execute("""
            CREATE POLICY support_notification_select ON support_notifications
            FOR SELECT USING (
                recipient_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                AND EXISTS (SELECT 1 FROM users u WHERE u.id = recipient_user_id AND u.is_active = true)
            )
        """)
        op.execute("""
            CREATE POLICY support_notification_update ON support_notifications
            FOR UPDATE USING (
                recipient_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            ) WITH CHECK (
                recipient_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            )
        """)
        op.execute("""
            CREATE POLICY support_notification_insert ON support_notifications
            FOR INSERT WITH CHECK (
                EXISTS (SELECT 1 FROM users u WHERE u.id = recipient_user_id AND u.is_active = true
                        AND u.platform_role IN ('root_superadmin','platform_admin'))
                OR EXISTS (SELECT 1 FROM support_tickets t
                           WHERE t.id = ticket_id AND t.created_by_user_id = recipient_user_id)
            )
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for policy in ("support_notification_insert", "support_notification_update", "support_notification_select"):
            op.execute(f"DROP POLICY IF EXISTS {policy} ON support_notifications")
        op.execute("ALTER TABLE support_notifications NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE support_notifications DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_support_notification_recipient_read_created", table_name="support_notifications")
    op.drop_index("ix_support_notifications_notification_type", table_name="support_notifications")
    op.drop_index("ix_support_notifications_recipient_user_id", table_name="support_notifications")
    op.drop_index("ix_support_notifications_ticket_id", table_name="support_notifications")
    op.drop_table("support_notifications")
