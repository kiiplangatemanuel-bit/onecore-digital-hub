"""Support verified student account links for school learners.

Revision ID: 0181_school_student_identity
Revises: 0180_transcript_composite_index
"""
from alembic import op
import sqlalchemy as sa


revision = "0181_school_student_identity"
down_revision = "0180_transcript_composite_index"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "school_learners",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_school_learners_user_id", "school_learners", ["user_id"])
    op.create_index(
        "ix_school_learner_org_user",
        "school_learners",
        ["organization_id", "user_id"],
        unique=True,
    )
    op.add_column(
        "organization_invitations",
        sa.Column("learner_id", sa.Integer(), sa.ForeignKey("school_learners.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index(
        "ix_organization_invitations_learner_id",
        "organization_invitations",
        ["learner_id"],
    )


def downgrade():
    op.drop_index("ix_organization_invitations_learner_id", table_name="organization_invitations")
    op.drop_column("organization_invitations", "learner_id")
    op.drop_index("ix_school_learner_org_user", table_name="school_learners")
    op.drop_index("ix_school_learners_user_id", table_name="school_learners")
    op.drop_column("school_learners", "user_id")
