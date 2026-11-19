"""Add approved planned offboarding dates for final payroll proration.

Revision ID: 0127_hr_planned_termination
Revises: 0126_hr_employee_workdays
"""
import sqlalchemy as sa
from alembic import op


revision = "0127_hr_planned_termination"
down_revision = "0126_hr_employee_workdays"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "hr_employees",
        sa.Column("planned_termination_date", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "hr_employees",
        sa.Column("planned_termination_status", sa.String(length=24), nullable=True),
    )


def downgrade():
    op.drop_column("hr_employees", "planned_termination_status")
    op.drop_column("hr_employees", "planned_termination_date")
