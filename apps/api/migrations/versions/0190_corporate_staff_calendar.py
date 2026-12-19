"""Add private OneCore staff calendar entries."""
from alembic import op
import sqlalchemy as sa

revision = "0190_corporate_staff_calendar"
down_revision = "0189_corporate_quotations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "corporate_staff_schedule",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("assigned_to", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("schedule_type", sa.String(length=24), nullable=False, server_default="task"),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("location", sa.String(length=240), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="scheduled"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("schedule_type IN ('task', 'meeting', 'milestone', 'leave', 'reminder')", name="ck_corporate_schedule_type"),
        sa.CheckConstraint("status IN ('scheduled', 'completed', 'cancelled')", name="ck_corporate_schedule_status"),
    )
    op.create_index("ix_corporate_staff_schedule_assigned_to", "corporate_staff_schedule", ["assigned_to"])
    op.create_index("ix_corporate_staff_schedule_starts_at", "corporate_staff_schedule", ["starts_at"])


def downgrade():
    op.drop_index("ix_corporate_staff_schedule_starts_at", table_name="corporate_staff_schedule")
    op.drop_index("ix_corporate_staff_schedule_assigned_to", table_name="corporate_staff_schedule")
    op.drop_table("corporate_staff_schedule")
