"""Add versioned approval controls to BOS solution-category pricing.

Revision ID: 0151_versioned_price_approval
Revises: 0150_bos_commercial_catalogue
"""
from alembic import op
import sqlalchemy as sa

revision = "0151_versioned_price_approval"
down_revision = "0150_bos_commercial_catalogue"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("platform_solution_category_prices", sa.Column(
        "approval_status", sa.String(16), nullable=False, server_default="pending"))
    op.add_column("platform_solution_category_prices", sa.Column(
        "approved_by_user_id", sa.Integer(),
        sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True))
    op.add_column("platform_solution_category_prices", sa.Column(
        "approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("platform_solution_category_prices", sa.Column(
        "approval_reason", sa.String(500), nullable=False, server_default=""))
    # Existing current rows were already published by the previous catalogue
    # workflow. Preserve them as approved legacy versions during migration.
    op.execute("""
        UPDATE platform_solution_category_prices
        SET approval_status='approved',
            approved_by_user_id=created_by_user_id,
            approved_at=created_at,
            approval_reason=CASE
              WHEN change_reason <> '' THEN change_reason
              ELSE 'Legacy catalogue price grandfathered during approval-workflow migration'
            END
        WHERE is_current=true
    """)
    op.create_check_constraint(
        "ck_solution_category_price_approval_status",
        "platform_solution_category_prices",
        "approval_status IN ('pending','approved','rejected')",
    )
    op.create_check_constraint(
        "ck_solution_category_price_approval_actor",
        "platform_solution_category_prices",
        "(approval_status = 'approved' AND approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL) "
        "OR (approval_status <> 'approved' AND approved_by_user_id IS NULL AND approved_at IS NULL)",
    )
    op.create_index(
        "ix_solution_category_price_approval",
        "platform_solution_category_prices",
        ["category_id", "approval_status", "effective_from"],
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS platform_solution_category_prices_public_read ON public.platform_solution_category_prices")
        op.execute("""
            CREATE POLICY platform_solution_category_prices_public_read
            ON public.platform_solution_category_prices FOR SELECT USING (
                approval_status='approved' AND effective_from <= now()
                AND (effective_to IS NULL OR effective_to > now())
                AND EXISTS (SELECT 1 FROM public.platform_solution_categories c
                            WHERE c.id=category_id AND c.status='active')
            )
        """)


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS platform_solution_category_prices_public_read ON public.platform_solution_category_prices")
        op.execute("""
            CREATE POLICY platform_solution_category_prices_public_read
            ON public.platform_solution_category_prices FOR SELECT USING (
                is_current=true AND effective_from <= now()
                AND (effective_to IS NULL OR effective_to > now())
                AND EXISTS (SELECT 1 FROM public.platform_solution_categories c
                            WHERE c.id=category_id AND c.status='active')
            )
        """)
    op.drop_index("ix_solution_category_price_approval", table_name="platform_solution_category_prices")
    op.drop_constraint("ck_solution_category_price_approval_actor", "platform_solution_category_prices", type_="check")
    op.drop_constraint("ck_solution_category_price_approval_status", "platform_solution_category_prices", type_="check")
    op.drop_column("platform_solution_category_prices", "approval_reason")
    op.drop_column("platform_solution_category_prices", "approved_at")
    op.drop_column("platform_solution_category_prices", "approved_by_user_id")
    op.drop_column("platform_solution_category_prices", "approval_status")
