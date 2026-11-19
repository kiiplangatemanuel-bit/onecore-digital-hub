"""Add evidence-backed employee tax profile data.

Revision ID: 0125_hr_employee_tax_profile
Revises: 0124_procurement_settlement_bank_evidence
"""
from alembic import op
import sqlalchemy as sa


revision = "0125_hr_employee_tax_profile"
down_revision = "0124_procurement_settlement_bank_evidence"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "hr_employees",
        sa.Column("tax_profile", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
    )


def downgrade():
    op.drop_column("hr_employees", "tax_profile")
