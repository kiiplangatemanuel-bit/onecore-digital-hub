"""Compatibility revision after the finance-clearance table was restored in 0172.

Finance approvals live in education_finance_clearances, created by
0172_education_graduation_acceptance_gates. They are not departmental
clearance types. This revision intentionally performs no data mutation.

Revision ID: 0174_education_finance_clearance
Revises: 0173_student_curriculum
"""
revision = "0174_education_finance_clearance"
down_revision = "0173_student_curriculum"
branch_labels = None
depends_on = None


def upgrade():
    # Independent finance records are created by the preceding mainline 0172.
    pass


def downgrade():
    # Never delete or recast independent finance-clearance records here.
    pass
