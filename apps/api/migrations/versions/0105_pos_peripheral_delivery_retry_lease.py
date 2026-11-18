"""Add retry leases and attempt tracking for POS peripheral commands.

Revision ID: 0105_pos_peripheral_delivery_retry_lease
Revises: 0104_hr_job_offers
"""
import sqlalchemy as sa
from alembic import op


revision = "0105_pos_peripheral_delivery_retry_lease"
down_revision = "0104_hr_job_offers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "pos_peripheral_commands",
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "pos_peripheral_commands",
        sa.Column("delivery_attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.create_index(
        "ix_pos_peripheral_commands_delivery_poll",
        "pos_peripheral_commands",
        ["organization_id", "branch_id", "device_id", "status", "delivered_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_pos_peripheral_commands_delivery_poll", table_name="pos_peripheral_commands")
    op.drop_column("pos_peripheral_commands", "delivery_attempts")
    op.drop_column("pos_peripheral_commands", "delivered_at")
