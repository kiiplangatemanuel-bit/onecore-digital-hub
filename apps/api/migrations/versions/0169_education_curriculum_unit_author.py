"""Record the author of curriculum unit assignments."""

from alembic import op
import sqlalchemy as sa

revision = "0169_education_curriculum_unit_author"
down_revision = "0168_education_finance_management"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "education_curriculum_units",
        sa.Column("created_by", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_education_curriculum_units_created_by_users",
        "education_curriculum_units",
        "users",
        ["created_by"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint(
        "fk_education_curriculum_units_created_by_users",
        "education_curriculum_units",
        type_="foreignkey",
    )
    op.drop_column("education_curriculum_units", "created_by")
