"""Converge all platform feature migrations onto one canonical Alembic head.

Revision ID: 0099_merge_platform_feature_heads
Revises: 0098_merge_pos_refund_and_audit_heads,
         0098_module_development_status,
         0098_hr_workforce_lifecycle,
         0098_ai_shared_integration_layer

This is a graph-only merge. The feature revisions are retained unchanged so
existing databases that may already have recorded them are not rewritten.
"""
revision = "0099_merge_platform_feature_heads"
down_revision = (
    "0098_merge_pos_refund_and_audit_heads",
    "0098_module_development_status",
    "0098_hr_workforce_lifecycle",
    "0098_ai_shared_integration_layer",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    # No schema or data changes; this revision joins the existing branches.
    pass


def downgrade() -> None:
    # Graph-only merge; Alembic downgrades each parent branch independently.
    pass
