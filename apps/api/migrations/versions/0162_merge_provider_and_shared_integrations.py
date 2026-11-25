"""Merge provider-configuration and shared-integration migration heads.

Revision ID: 0162_merge_provider_and_shared_integrations
Revises: 0160_integration_awaiting_configuration, 0161_shared_integrations_branding
"""
revision = "0162_merge_provider_and_shared_integrations"
down_revision = (
    "0160_integration_awaiting_configuration",
    "0161_shared_integrations_branding",
)
branch_labels = None
depends_on = None


def upgrade():
    # Both parent revisions are schema changes already applied by Alembic.
    pass


def downgrade():
    # A merge-only revision has no independent schema operation to reverse.
    pass
