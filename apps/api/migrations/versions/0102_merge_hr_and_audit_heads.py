"""Merge HR interview/onboarding and audit hardening migration heads.

Revision ID: 0102_merge_hr_and_audit_heads
Revises: 0101_hr_interview_conflicts, 0100_restrict_audit_definer_execution
"""
revision = "0102_merge_hr_and_audit_heads"
down_revision = ("0101_hr_interview_conflicts", "0100_restrict_audit_definer_execution")
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
