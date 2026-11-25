"""Store organization integration credentials as authenticated ciphertext.

Revision ID: 0159_org_integration_credentials_ciphertext
Revises: 0158_merge_sacco_workforce_healthcare_heads
"""
from alembic import op
import sqlalchemy as sa

revision = "0159_org_integration_credentials_ciphertext"
down_revision = "0158_merge_sacco_workforce_healthcare_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "organization_integrations",
        sa.Column("credentials_ciphertext", sa.Text(), nullable=True),
    )


def downgrade():
    op.drop_column("organization_integrations", "credentials_ciphertext")
