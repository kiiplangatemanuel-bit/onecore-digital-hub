"""Merge existing mainline migration heads before procurement amendment workflows."""
revision = "0108_merge_current_heads"
down_revision = ("0107_support_admin_rls_and_notices", "0106_subscription_change_requests")
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
