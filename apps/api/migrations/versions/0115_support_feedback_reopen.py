"""Add support requester feedback and controlled reopening metadata.

Revision ID: 0115_support_feedback_reopen
Revises: 0114_support_notifications
"""
import sqlalchemy as sa
from alembic import op

revision = "0115_support_feedback_reopen"
down_revision = "0114_support_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("support_tickets", sa.Column("resolution_confirmed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("feedback_rating", sa.Integer(), nullable=True))
    op.add_column("support_tickets", sa.Column("feedback_comment", sa.String(length=2000), server_default="", nullable=False))
    if op.get_bind().dialect.name == "postgresql":
        op.create_check_constraint("ck_support_ticket_feedback_rating", "support_tickets",
            "feedback_rating IS NULL OR feedback_rating BETWEEN 1 AND 5")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint("ck_support_ticket_feedback_rating", "support_tickets", type_="check")
    op.drop_column("support_tickets", "feedback_comment")
    op.drop_column("support_tickets", "feedback_rating")
    op.drop_column("support_tickets", "resolution_confirmed_at")
