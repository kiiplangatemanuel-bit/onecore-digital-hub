"""Add employee reporting manager relationship.

Revision ID: 0109_hr_employee_manager
Revises: 0108_hr_planned_termination
"""
import sqlalchemy as sa
from alembic import op


revision = "0109_hr_employee_manager"
down_revision = "0108_hr_planned_termination"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "hr_employees",
        sa.Column("manager_employee_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_hr_employees_manager_employee_id",
        "hr_employees",
        ["manager_employee_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_hr_employees_manager_employee_id",
        "hr_employees",
        "hr_employees",
        ["manager_employee_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint("fk_hr_employees_manager_employee_id", "hr_employees", type_="foreignkey")
    op.drop_index("ix_hr_employees_manager_employee_id", table_name="hr_employees")
    op.drop_column("hr_employees", "manager_employee_id")
