"""Add evidence-backed employee tax profile data.

Revision ID: 0106_hr_employee_tax_profile
Revises: 0105_pos_peripheral_delivery_retry_lease
"""
from alembic import op
import sqlalchemy as sa


revision = "0106_hr_employee_tax_profile"
down_revision = "0105_pos_peripheral_delivery_retry_lease"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "hr_employees",
        sa.Column("tax_profile", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
    )


def downgrade():
    op.drop_column("hr_employees", "tax_profile")
