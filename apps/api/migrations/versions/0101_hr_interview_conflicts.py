"""Add conflict-of-interest controls to interview panelists.

Revision ID: 0101_hr_interview_conflicts
Revises: 0100_hr_onboarding_tasks
"""
from alembic import op
import sqlalchemy as sa

revision = "0101_hr_interview_conflicts"
down_revision = "0100_hr_onboarding_tasks"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "hr_interview_panelists",
        sa.Column("conflict_of_interest", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "hr_interview_panelists",
        sa.Column("conflict_reason", sa.String(length=500), nullable=False, server_default=""),
    )


def downgrade():
    op.drop_column("hr_interview_panelists", "conflict_reason")
    op.drop_column("hr_interview_panelists", "conflict_of_interest")
