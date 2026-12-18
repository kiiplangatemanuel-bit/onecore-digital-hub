"""Support forced rotation of institution-issued tertiary student passwords.

Revision ID: 0182_tertiary_student_temporary_passwords
Revises: 0181_school_student_identity
"""
from alembic import op
import sqlalchemy as sa


revision = "0182_tertiary_student_temporary_passwords"
down_revision = "0181_school_student_identity"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade():
    op.drop_column("users", "must_change_password")
