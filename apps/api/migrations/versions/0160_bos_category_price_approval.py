"""Add maker-checker approval metadata to versioned BOS category prices.

Unapproved legacy rows remain unpublished until explicitly reviewed and approved.
"""
from alembic import op
import sqlalchemy as sa

revision = "0160_bos_category_price_approval"
down_revision = "0159_bos_category_core_requirements"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("platform_solution_category_prices", sa.Column(
        "approval_status", sa.String(length=24), nullable=False, server_default="draft"))
    op.add_column("platform_solution_category_prices", sa.Column(
        "approved_by_user_id", sa.Integer(), nullable=True))
    op.add_column("platform_solution_category_prices", sa.Column(
        "approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("platform_solution_category_prices", sa.Column(
        "approval_reason", sa.String(length=500), nullable=False, server_default=""))
    op.create_foreign_key(
        "fk_solution_category_price_approved_by_user",
        "platform_solution_category_prices", "users",
        ["approved_by_user_id"], ["id"], ondelete="RESTRICT")
    op.create_check_constraint(
        "ck_solution_category_price_approval_status",
        "platform_solution_category_prices",
        "approval_status IN ('draft','pending_approval','approved','rejected')")


def downgrade():
    op.drop_constraint("ck_solution_category_price_approval_status", "platform_solution_category_prices", type_="check")
    op.drop_constraint("fk_solution_category_price_approved_by_user", "platform_solution_category_prices", type_="foreignkey")
    op.drop_column("platform_solution_category_prices", "approval_reason")
    op.drop_column("platform_solution_category_prices", "approved_at")
    op.drop_column("platform_solution_category_prices", "approved_by_user_id")
    op.drop_column("platform_solution_category_prices", "approval_status")
