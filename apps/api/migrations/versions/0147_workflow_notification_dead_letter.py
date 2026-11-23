"""Add explicit dead-letter state to workflow notification delivery.

Revision ID: 0147_workflow_notification_dead_letter
Revises: 0146_restrict_developer_api_admin_execute
"""
from alembic import op
import sqlalchemy as sa

revision = "0147_workflow_notification_dead_letter"
down_revision = "0146_restrict_developer_api_admin_execute"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "workflow_notification_deliveries",
        sa.Column("dead_letter_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.drop_constraint(
        "ck_workflow_delivery_status",
        "workflow_notification_deliveries",
        type_="check",
    )
    op.create_check_constraint(
        "ck_workflow_delivery_status",
        "workflow_notification_deliveries",
        "status IN ('pending', 'sending', 'accepted', 'delivered', 'failed', 'dead_letter', 'cancelled')",
    )
    op.create_index(
        "ix_workflow_delivery_dead_letter",
        "workflow_notification_deliveries",
        ["organization_id", "status", "dead_letter_at"],
    )
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "GRANT UPDATE (dead_letter_at) ON TABLE public.workflow_notification_deliveries "
            "TO onecore_api, onecore_identity_email_worker"
        )


def downgrade():
    op.execute(
        "UPDATE workflow_notification_deliveries SET status = 'failed' "
        "WHERE status = 'dead_letter'"
    )
    op.drop_index(
        "ix_workflow_delivery_dead_letter",
        table_name="workflow_notification_deliveries",
    )
    op.drop_constraint(
        "ck_workflow_delivery_status",
        "workflow_notification_deliveries",
        type_="check",
    )
    op.create_check_constraint(
        "ck_workflow_delivery_status",
        "workflow_notification_deliveries",
        "status IN ('pending', 'sending', 'accepted', 'delivered', 'failed', 'cancelled')",
    )
    op.drop_column("workflow_notification_deliveries", "dead_letter_at")
