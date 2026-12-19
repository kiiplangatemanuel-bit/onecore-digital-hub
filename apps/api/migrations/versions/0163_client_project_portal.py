"""Add scoped client project representatives and published progress."""
from alembic import op
import sqlalchemy as sa

revision = "0163_client_project_portal"
down_revision = "0162_staff_solution_groups"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "corporate_project_client_contacts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("corporate_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("full_name", sa.String(180), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("phone", sa.String(40), nullable=False, server_default=""),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="invited"),
        sa.Column("invitation_token_hash", sa.String(64), nullable=True, unique=True),
        sa.Column("invitation_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invited_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "email", name="uq_corporate_project_client_email"),
        sa.CheckConstraint("status IN ('invited','active','suspended','revoked')", name="ck_corporate_project_client_status"),
    )
    op.create_index("ix_corporate_project_client_contacts_project_id", "corporate_project_client_contacts", ["project_id"])
    op.create_index("ix_corporate_project_client_contacts_email", "corporate_project_client_contacts", ["email"])
    op.create_index("ix_corporate_project_client_contacts_user_id", "corporate_project_client_contacts", ["user_id"])
    op.create_index("ix_corporate_project_client_contacts_status", "corporate_project_client_contacts", ["status"])
    op.create_table(
        "corporate_project_milestones",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("corporate_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="planned"),
        sa.Column("progress_percent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('planned','in_progress','blocked','completed')", name="ck_corporate_project_milestone_status"),
        sa.CheckConstraint("progress_percent BETWEEN 0 AND 100", name="ck_corporate_project_milestone_progress"),
    )
    op.create_index("ix_corporate_project_milestones_project_id", "corporate_project_milestones", ["project_id"])
    op.create_index("ix_corporate_project_milestones_status", "corporate_project_milestones", ["status"])
    op.create_table(
        "corporate_project_progress_updates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("corporate_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("progress_percent", sa.Integer(), nullable=False),
        sa.Column("visibility", sa.String(16), nullable=False, server_default="internal"),
        sa.Column("published_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("progress_percent BETWEEN 0 AND 100", name="ck_corporate_project_update_progress"),
        sa.CheckConstraint("visibility IN ('internal','approved')", name="ck_corporate_project_update_visibility"),
    )
    op.create_index("ix_corporate_project_progress_updates_project_id", "corporate_project_progress_updates", ["project_id"])
    op.create_index("ix_corporate_project_progress_updates_visibility", "corporate_project_progress_updates", ["visibility"])

def downgrade():
    op.drop_table("corporate_project_progress_updates")
    op.drop_table("corporate_project_milestones")
    op.drop_table("corporate_project_client_contacts")
