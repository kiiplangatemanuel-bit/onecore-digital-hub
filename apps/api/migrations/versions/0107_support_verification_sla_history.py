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
    op.add_column("support_tickets", sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("first_response_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_support_tickets_sla_due_at", "support_tickets", ["sla_due_at"])
    op.create_table(
        "support_ticket_verifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(120), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("token_hash", name="uq_support_ticket_verification_token_hash"),
    )
    op.create_index("ix_support_ticket_verifications_ticket_id", "support_ticket_verifications", ["ticket_id"])
    op.create_index("ix_support_ticket_verifications_email", "support_ticket_verifications", ["email"])
    op.create_index("ix_support_ticket_verifications_token_hash", "support_ticket_verifications", ["token_hash"])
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


def downgrade() -> None:
    op.drop_index("ix_support_ticket_events_event_type", table_name="support_ticket_events")
    op.drop_index("ix_support_ticket_events_ticket_id", table_name="support_ticket_events")
    op.drop_table("support_ticket_events")
    op.drop_index("ix_support_ticket_verifications_expires_at", table_name="support_ticket_verifications")
    op.drop_index("ix_support_ticket_verifications_token_hash", table_name="support_ticket_verifications")
    op.drop_index("ix_support_ticket_verifications_email", table_name="support_ticket_verifications")
    op.drop_index("ix_support_ticket_verifications_ticket_id", table_name="support_ticket_verifications")
    op.drop_table("support_ticket_verifications")
    op.drop_index("ix_support_tickets_sla_due_at", table_name="support_tickets")
    op.drop_column("support_tickets", "closed_at")
    op.drop_column("support_tickets", "resolved_at")
    op.drop_column("support_tickets", "first_response_at")
    op.drop_column("support_tickets", "sla_due_at")
