"""Add an organization-controlled MFA requirement.

Revision ID: 0132_organization_mfa_policy
Revises: 0131_support_api_grants
"""
from alembic import op
import sqlalchemy as sa

revision = "0132_organization_mfa_policy"
down_revision = "0131_support_api_grants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("mfa_required", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("organizations", "mfa_required")
