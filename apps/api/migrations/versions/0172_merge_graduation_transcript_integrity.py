"""Join graduation acceptance and transcript-integrity migration branches.

Revision ID: 0172_merge_graduation_transcript_integrity
Revises: 0172_education_graduation_acceptance_gates, 0172_transcript_integrity

Both sibling revisions are retained: the mainline revision owns registry and
independent finance-clearance schema; the transcript revision owns HMAC and
student acknowledgement fields. This merge adds no schema objects.
"""
revision = "0172_merge_graduation_transcript_integrity"
down_revision = (
    "0172_education_graduation_acceptance_gates",
    "0172_transcript_integrity",
)
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
