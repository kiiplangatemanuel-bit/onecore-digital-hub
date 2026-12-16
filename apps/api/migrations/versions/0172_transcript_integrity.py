"""Add transcript HMAC integrity and student verification acknowledgement.

Revision ID: 0172_transcript_integrity
Revises: 0172_education_graduation_acceptance_gates
"""
import hashlib
import hmac
import json

from app.core.config import settings
from alembic import op
import sqlalchemy as sa

revision = "0172_transcript_integrity"
down_revision = "0171_education_student_lifecycle"
branch_labels = None
depends_on = None


def _digest(snapshot):
    canonical = json.dumps(
        snapshot,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hmac.new(
        settings.secret_key.encode("utf-8"),
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def upgrade():
    op.add_column(
        "education_transcripts",
        sa.Column("snapshot_hmac_sha256", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "education_transcripts",
        sa.Column("student_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "education_transcripts",
        sa.Column(
            "student_verified_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, academic_snapshot FROM education_transcripts")
    ).all()
    for transcript_id, snapshot in rows:
        if isinstance(snapshot, str):
            snapshot = json.loads(snapshot)
        bind.execute(
            sa.text(
                "UPDATE education_transcripts "
                "SET snapshot_hmac_sha256 = :digest WHERE id = :id"
            ),
            {"digest": _digest(snapshot), "id": transcript_id},
        )

    op.alter_column(
        "education_transcripts",
        "snapshot_hmac_sha256",
        existing_type=sa.String(length=64),
        nullable=False,
    )
    op.create_check_constraint(
        "ck_education_transcript_snapshot_hmac_sha256",
        "education_transcripts",
        "length(snapshot_hmac_sha256) = 64",
    )


def downgrade():
    op.drop_constraint(
        "ck_education_transcript_snapshot_hmac_sha256",
        "education_transcripts",
        type_="check",
    )
    op.drop_column("education_transcripts", "student_verified_by")
    op.drop_column("education_transcripts", "student_verified_at")
    op.drop_column("education_transcripts", "snapshot_hmac_sha256")
}
