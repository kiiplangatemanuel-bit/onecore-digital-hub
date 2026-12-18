"""Persist Superadmin client implementation tasks and approvals.

Revision ID: 0184_client_implementation_workflow
Revises: 0183_healthcare_product_profile_types
"""
from alembic import op
import sqlalchemy as sa

revision = "0184_client_implementation_workflow"
down_revision = "0183_healthcare_product_profile_types"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_implementation_tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage_key", sa.String(length=40), nullable=False),
        sa.Column("task_key", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="not_started"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("evidence_reference", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("updated_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("approved_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('not_started','in_progress','blocked','completed','approved')",
            name="ck_client_impl_task_status",
        ),
        sa.UniqueConstraint("organization_id", "task_key", name="uq_client_impl_org_task"),
    )
    op.create_index("ix_client_implementation_tasks_organization_id", "client_implementation_tasks", ["organization_id"])
    op.create_index("ix_client_impl_org_stage", "client_implementation_tasks", ["organization_id", "stage_key"])


def downgrade() -> None:
    op.drop_index("ix_client_impl_org_stage", table_name="client_implementation_tasks")
    op.drop_index("ix_client_implementation_tasks_organization_id", table_name="client_implementation_tasks")
    op.drop_table("client_implementation_tasks")
