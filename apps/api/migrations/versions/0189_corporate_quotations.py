"""Persist client project quotation requests and call outcomes."""
from alembic import op
import sqlalchemy as sa

revision = "0189_corporate_quotations"
down_revision = "0188_platform_staff_messaging"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "corporate_quotations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(length=24), nullable=False, unique=True),
        sa.Column("project_name", sa.String(length=180), nullable=False),
        sa.Column("project_description", sa.Text(), nullable=False),
        sa.Column("client_name", sa.String(length=180), nullable=False),
        sa.Column("client_email", sa.String(length=320), nullable=False),
        sa.Column("client_phone", sa.String(length=40), nullable=False),
        sa.Column("preferred_call_time", sa.String(length=180), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="new"),
        sa.Column("call_status", sa.String(length=32), nullable=False, server_default="not_called"),
        sa.Column("call_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("next_call_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_called_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("handled_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('new', 'contacting', 'contacted', 'closed')", name="ck_corporate_quotation_status"),
        sa.CheckConstraint("call_status IN ('not_called', 'called', 'no_answer', 'left_message', 'follow_up')", name="ck_corporate_quotation_call_status"),
    )
    op.create_index("ix_corporate_quotations_reference", "corporate_quotations", ["reference"], unique=True)
    op.create_index("ix_corporate_quotations_client_email", "corporate_quotations", ["client_email"])
    op.create_index("ix_corporate_quotations_client_phone", "corporate_quotations", ["client_phone"])
    op.create_index("ix_corporate_quotations_status", "corporate_quotations", ["status"])
    op.create_index("ix_corporate_quotations_created_at", "corporate_quotations", ["created_at"])


def downgrade():
    op.drop_index("ix_corporate_quotations_created_at", table_name="corporate_quotations")
    op.drop_index("ix_corporate_quotations_status", table_name="corporate_quotations")
    op.drop_index("ix_corporate_quotations_client_phone", table_name="corporate_quotations")
    op.drop_index("ix_corporate_quotations_client_email", table_name="corporate_quotations")
    op.drop_index("ix_corporate_quotations_reference", table_name="corporate_quotations")
    op.drop_table("corporate_quotations")
