"""Add private internal notes to support conversations.

Revision ID: 0106_support_internal_notes
Revises: 0105_pos_peripheral_delivery_retry_lease
"""
import sqlalchemy as sa
from alembic import op

revision = "0106_support_internal_notes"
down_revision = "0105_pos_peripheral_delivery_retry_lease"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "support_messages",
        sa.Column("is_internal", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_index(
        "ix_support_message_ticket_internal_created",
        "support_messages",
        ["ticket_id", "is_internal", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_support_message_ticket_internal_created", table_name="support_messages")
    op.drop_column("support_messages", "is_internal")
