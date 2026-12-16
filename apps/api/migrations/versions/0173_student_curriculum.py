"""Bind each student to the curriculum version used for their programme.

Revision ID: 0173_student_curriculum
Revises: 0172_merge_graduation_transcript_integrity
"""
from alembic import op
import sqlalchemy as sa

revision = "0173_student_curriculum"
down_revision = "0172_merge_graduation_transcript_integrity"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "education_students",
        sa.Column("curriculum_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_education_students_curriculum_id_education_curricula",
        "education_students",
        "education_curricula",
        ["curriculum_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_education_students_curriculum_id",
        "education_students",
        ["curriculum_id"],
    )

    bind = op.get_bind()
    rows = bind.execute(sa.text("""
        SELECT s.id, c.id
        FROM education_students AS s
        JOIN education_curricula AS c
          ON c.organization_id = s.organization_id
         AND c.programme_id = s.programme_id
         AND c.level = s.current_level
         AND c.is_active = true
         AND (c.branch_id IS NULL OR c.branch_id = s.branch_id)
        ORDER BY s.id, c.id
    """)).all()
    candidates = {}
    for student_id, curriculum_id in rows:
        candidates.setdefault(student_id, []).append(curriculum_id)
    for student_id, curriculum_ids in candidates.items():
        # Only auto-assign when the correct curriculum is unambiguous.
        if len(curriculum_ids) == 1:
            bind.execute(
                sa.text("UPDATE education_students SET curriculum_id = :curriculum_id WHERE id = :student_id"),
                {"curriculum_id": curriculum_ids[0], "student_id": student_id},
            )


def downgrade():
    op.drop_index("ix_education_students_curriculum_id", table_name="education_students")
    op.drop_constraint(
        "fk_education_students_curriculum_id_education_curricula",
        "education_students",
        type_="foreignkey",
    )
    op.drop_column("education_students", "curriculum_id")
