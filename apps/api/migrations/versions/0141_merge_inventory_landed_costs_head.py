"""Join the inventory landed-cost migration with the current platform head.

This merge revision has no schema operations; its parents retain their own
upgrade and downgrade behavior.
"""

revision = "0141_merge_inventory_landed_costs_head"
down_revision = (
    "0110_inventory_landed_costs",
    "0140_merge_platform_api_and_knowledge_heads",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
