"""Link HR employees to tenant department records.

Revision ID: 0110_hr_employee_department
Revises: 0109_hr_employee_manager
"""
import sqlalchemy as sa
from alembic import op


revision = "0110_hr_employee_department"
down_revision = "0109_hr_employee_manager"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "hr_employees",
        sa.Column("department_record_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_hr_employees_department_record_id",
        "hr_employees",
        ["department_record_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_hr_employees_department_record_id",
        "hr_employees",
        "records",
        ["department_record_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint("fk_hr_employees_department_record_id", "hr_employees", type_="foreignkey")
    op.drop_index("ix_hr_employees_department_record_id", table_name="hr_employees")
    op.drop_column("hr_employees", "department_record_id")
