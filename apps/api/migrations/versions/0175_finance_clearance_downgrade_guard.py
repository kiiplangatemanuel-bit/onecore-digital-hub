"""Refuse downgrade while it would discard University lifecycle data.

Revision ID: 0175_finance_clearance_downgrade_guard
Revises: 0174_education_finance_clearance

This guard runs before earlier lifecycle migrations are downgraded. It blocks
the complete rollback if any data owned by revisions 0171-0173 would be
discarded: service requests, departmental/registry clearances, graduation
applications, transcripts (including HMAC and student acknowledgement), or
student curriculum assignments. Empty-schema round trips remain reversible.
"""
from alembic import op
import sqlalchemy as sa

revision = "0175_finance_clearance_downgrade_guard"
down_revision = "0174_education_finance_clearance"
branch_labels = None
depends_on = None


def upgrade():
    # Guard is enforced by the downgrade hook; no schema change is required.
    pass


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    protected_counts = {}

    protected_tables = (
        "education_finance_clearances",
        "education_student_service_requests",
        "education_departmental_clearances",
        "education_graduation_applications",
        "education_transcripts",
    )
    for table in protected_tables:
        if inspector.has_table(table):
            protected_counts[table] = bind.execute(
                sa.text(f'SELECT count(*) FROM "{table}"')
            ).scalar_one()

    if inspector.has_table("education_students") and "curriculum_id" in {
        column["name"] for column in inspector.get_columns("education_students")
    }:
        protected_counts["education_students.curriculum_id"] = bind.execute(
            sa.text(
                "SELECT count(*) FROM education_students "
                "WHERE curriculum_id IS NOT NULL"
            )
        ).scalar_one()

    if inspector.has_table("education_departments") and "head_user_id" in {
        column["name"] for column in inspector.get_columns("education_departments")
    }:
        protected_counts["education_departments.head_user_id"] = bind.execute(
            sa.text(
                "SELECT count(*) FROM education_departments "
                "WHERE head_user_id IS NOT NULL"
            )
        ).scalar_one()

    populated = {name: count for name, count in protected_counts.items() if count}
    if populated:
        detail = ", ".join(f"{name}={count}" for name, count in sorted(populated.items()))
        raise RuntimeError(
            "Unsafe downgrade blocked: this rollback would discard University "
            f"lifecycle data ({detail}). Export and explicitly migrate these "
            "records before attempting a destructive downgrade."
        )
