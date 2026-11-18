"""Merge all currently independent POS, audit, module, HR and AI migration branches.

Revision ID: 0099_merge_current_feature_heads
Revises: 0098_module_development_status, 0098_hr_workforce_lifecycle, 0098_ai_shared_integration_layer
Create Date: 2026-11-17

The three feature migrations were already merged into main before this
stability repair began. Preserve their immutable revision history and join
their resulting heads here. This revision intentionally performs no DDL or
data mutation; subsequent migrations must descend from this single head.
"""
revision = "0099_merge_current_feature_heads"
down_revision = (
    "0098_module_development_status",
    "0098_hr_workforce_lifecycle",
    "0098_ai_shared_integration_layer",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    # Downgrade only re-exposes the three parent heads; it does not reverse
    # their schema or data changes.
    pass
