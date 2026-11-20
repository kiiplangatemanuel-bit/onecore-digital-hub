"""Remove second-approver requirement from Superadmin maintenance actions.

Revision ID: 0142_superadmin_maintenance_no_approval
Revises: 0141_merge_inventory_landed_costs_head
"""
from alembic import op
import sqlalchemy as sa

revision = "0142_superadmin_maintenance_no_approval"
down_revision = "0141_merge_inventory_landed_costs_head"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "platform_maintenance_windows",
        "requires_approval",
        existing_type=sa.Boolean(),
        existing_nullable=False,
        server_default=sa.false(),
    )
    bind = op.get_bind()
    bind.execute(sa.text("""
        UPDATE platform_maintenance_windows
        SET status = CASE
                WHEN status = 'pending_approval' AND starts_at <= CURRENT_TIMESTAMP THEN 'active'
                WHEN status = 'pending_approval' THEN 'scheduled'
                ELSE status
            END,
            requires_approval = FALSE,
            approved_by_user_id = NULL
        WHERE status = 'pending_approval' OR requires_approval = TRUE
    """))


def downgrade() -> None:
    # Approval history cannot be reconstructed safely. Keep the records
    # executable and avoid reintroducing a second-approver gate on rollback.
    pass
