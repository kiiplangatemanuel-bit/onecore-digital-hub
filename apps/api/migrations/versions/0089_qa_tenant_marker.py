"""Mark explicitly provisioned QA tenants for restricted lifecycle controls.

Revision ID: 0089_qa_tenant_marker
Revises: 0088_seed_product_module_entitlements
"""
from alembic import op
import sqlalchemy as sa

revision = "0089_qa_tenant_marker"
down_revision = "0088_seed_product_module_entitlements"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "organizations",
        sa.Column("is_test_tenant", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(
        "ix_organizations_is_test_tenant",
        "organizations",
        ["is_test_tenant"],
        unique=False,
    )


def downgrade():
    op.drop_index("ix_organizations_is_test_tenant", table_name="organizations")
    op.drop_column("organizations", "is_test_tenant")
