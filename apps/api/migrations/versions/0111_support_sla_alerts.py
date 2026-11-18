"""Add scheduled support SLA warning and breach markers.

Revision ID: 0111_support_sla_alerts
Revises: 0110_support_module_branch_scope
"""
import sqlalchemy as sa
from alembic import op

revision = "0111_support_sla_alerts"
down_revision = "0110_support_module_branch_scope"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("support_tickets", sa.Column("response_sla_warning_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("response_sla_breached_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("resolution_sla_warning_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("support_tickets", sa.Column("resolution_sla_breached_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_support_tickets_response_sla_due", "support_tickets", ["response_due_at", "response_sla_warning_at", "response_sla_breached_at"])
    op.create_index("ix_support_tickets_resolution_sla_due", "support_tickets", ["sla_due_at", "resolution_sla_warning_at", "resolution_sla_breached_at"])


def downgrade() -> None:
    op.drop_index("ix_support_tickets_resolution_sla_due", table_name="support_tickets")
    op.drop_index("ix_support_tickets_response_sla_due", table_name="support_tickets")
    op.drop_column("support_tickets", "resolution_sla_breached_at")
    op.drop_column("support_tickets", "resolution_sla_warning_at")
    op.drop_column("support_tickets", "response_sla_breached_at")
    op.drop_column("support_tickets", "response_sla_warning_at")
