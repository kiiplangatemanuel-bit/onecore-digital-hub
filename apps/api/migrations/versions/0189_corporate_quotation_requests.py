"""Add executive quotation intake and call history."""
from alembic import op
import sqlalchemy as sa

revision = "0189_corporate_quotation_requests"
down_revision = "0188_platform_staff_messaging"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "corporate_quotation_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(32), nullable=False, unique=True),
        sa.Column("client_name", sa.String(180), nullable=False),
        sa.Column("company_name", sa.String(200), nullable=False, server_default=""),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("phone", sa.String(40), nullable=False),
        sa.Column("project_title", sa.String(180), nullable=False),
        sa.Column("project_description", sa.Text(), nullable=False),
        sa.Column("budget_range", sa.String(100), nullable=False, server_default=""),
        sa.Column("preferred_call_time", sa.String(120), nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, server_default="submitted"),
        sa.Column("assigned_ceo_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_corporate_quotation_requests_reference", "corporate_quotation_requests", ["reference"], unique=True)
    op.create_index("ix_corporate_quotation_requests_email", "corporate_quotation_requests", ["email"])
    op.create_index("ix_corporate_quotation_requests_status", "corporate_quotation_requests", ["status"])
    op.create_index("ix_corporate_quotation_status_created", "corporate_quotation_requests", ["status", "created_at"])
    op.create_table(
        "corporate_quotation_activities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("quotation_id", sa.Integer(), sa.ForeignKey("corporate_quotation_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_corporate_quotation_activities_quotation_id", "corporate_quotation_activities", ["quotation_id"])

def downgrade():
    op.drop_index("ix_corporate_quotation_activities_quotation_id", table_name="corporate_quotation_activities")
    op.drop_table("corporate_quotation_activities")
    op.drop_index("ix_corporate_quotation_status_created", table_name="corporate_quotation_requests")
    op.drop_index("ix_corporate_quotation_requests_status", table_name="corporate_quotation_requests")
    op.drop_index("ix_corporate_quotation_requests_email", table_name="corporate_quotation_requests")
    op.drop_index("ix_corporate_quotation_requests_reference", table_name="corporate_quotation_requests")
    op.drop_table("corporate_quotation_requests")
