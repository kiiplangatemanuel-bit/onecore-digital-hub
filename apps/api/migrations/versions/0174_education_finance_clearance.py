"""Add a distinct finance sign-off stage to university clearance.

Revision ID: 0174_education_finance_clearance
Revises: 0173_student_curriculum
"""
from alembic import op

revision = "0174_education_finance_clearance"
down_revision = "0173_student_curriculum"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint(
        "ck_education_clearance_type",
        "education_departmental_clearances",
        type_="check",
    )
    op.create_check_constraint(
        "ck_education_clearance_type",
        "education_departmental_clearances",
        "clearance_type IN ('departmental','graduation','finance')",
    )


def downgrade():
    op.execute(
        "DELETE FROM education_departmental_clearances WHERE clearance_type = 'finance'"
    )
    op.drop_constraint(
        "ck_education_clearance_type",
        "education_departmental_clearances",
        type_="check",
    )
    op.create_check_constraint(
        "ck_education_clearance_type",
        "education_departmental_clearances",
        "clearance_type IN ('departmental','graduation')",
    )
