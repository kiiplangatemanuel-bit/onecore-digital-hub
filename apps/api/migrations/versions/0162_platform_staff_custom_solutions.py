"""Platform staff invitations and custom solution groups.

Revision ID: 0162_platform_staff_custom_solutions
Revises: 0160_hr_offer_and_employee_onboarding, 0161_shared_integrations_branding
"""
from alembic import op
import sqlalchemy as sa

revision = "0162_platform_staff_custom_solutions"
down_revision = ("0160_hr_offer_and_employee_onboarding", "0161_shared_integrations_branding")
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "platform_staff_invitations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("platform_role", sa.String(length=40), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("token_hash", name="uq_platform_staff_invitation_token_hash"),
        sa.CheckConstraint("status IN ('pending','accepted','revoked','expired')", name="ck_platform_staff_invitation_status"),
    )
    op.create_index("ix_platform_staff_invitation_email", "platform_staff_invitations", ["email"])
    op.create_index("ix_platform_staff_invitation_email_status", "platform_staff_invitations", ["email", "status"])
    op.add_column("platform_solution_categories", sa.Column("is_custom", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_solution_category_custom_status", "platform_solution_categories", ["is_custom", "status"])


def downgrade():
    op.drop_index("ix_solution_category_custom_status", table_name="platform_solution_categories")
    op.drop_column("platform_solution_categories", "is_custom")
    op.drop_index("ix_platform_staff_invitation_email_status", table_name="platform_staff_invitations")
    op.drop_index("ix_platform_staff_invitation_email", table_name="platform_staff_invitations")
    op.drop_table("platform_staff_invitations")
