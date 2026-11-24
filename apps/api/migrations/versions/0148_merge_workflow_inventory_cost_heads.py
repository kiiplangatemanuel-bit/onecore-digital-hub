"""Merge the workflow and inventory cost allocation migration heads.

This is a graph-only merge. Both parent migrations are already represented in
some deployed databases, so this revision deliberately performs no DDL.
"""
revision = "0148_merge_workflow_inventory_cost_heads"
down_revision = (
    "0148_inventory_adjustment_transfer_costs",
    "0147_workflow_notification_dead_letter",
)
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
