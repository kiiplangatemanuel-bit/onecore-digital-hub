"""Add the tenant-scoped transcript lookup index as a forward migration.

Revision ID: 0176_transcript_composite_index
Revises: 0175_finance_clearance_downgrade_guard
"""
from alembic import op
import sqlalchemy as sa

revision = "0176_transcript_composite_index"
down_revision = "0175_finance_clearance_downgrade_guard"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_index(
        "education_transcripts",
        "ix_education_transcript_org_student",
    ):
        op.create_index(
            "ix_education_transcript_org_student",
            "education_transcripts",
            ["organization_id", "student_id"],
            unique=False,
        )


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_index(
        "education_transcripts",
        "ix_education_transcript_org_student",
    ):
        op.drop_index(
            "ix_education_transcript_org_student",
            table_name="education_transcripts",
        )
