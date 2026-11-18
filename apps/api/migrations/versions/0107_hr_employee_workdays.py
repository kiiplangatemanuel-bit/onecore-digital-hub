"""Add contractual monthly workdays for overtime calculations.

Revision ID: 0107_hr_employee_workdays
Revises: 0106_hr_employee_tax_profile
"""
import sqlalchemy as sa
from alembic import op


revision = "0107_hr_employee_workdays"
down_revision = "0106_hr_employee_tax_profile"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "hr_employees",
        sa.Column("scheduled_workdays_per_month", sa.Numeric(5, 2), nullable=True),
    )


def downgrade():
    op.drop_column("hr_employees", "scheduled_workdays_per_month")
