"""Persist immutable POS inventory cost allocations and COGS account mapping."""
from alembic import op
import sqlalchemy as sa

revision = "0147_inventory_cost_allocations"
down_revision = "0146_restrict_developer_api_admin_execute"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("pos_accounting_mappings", sa.Column(
        "inventory_asset_account_id", sa.Integer(),
        sa.ForeignKey("accounting_accounts.id"), nullable=True))
    op.add_column("pos_accounting_mappings", sa.Column(
        "cogs_expense_account_id", sa.Integer(),
        sa.ForeignKey("accounting_accounts.id"), nullable=True))
    op.create_table(
        "inventory_cost_allocations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
        sa.Column("sale_id", sa.Integer(), sa.ForeignKey("pos_sales.id"), nullable=False),
        sa.Column("sale_line_id", sa.Integer(), sa.ForeignKey("pos_sale_lines.id"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("inventory_batches.id"), nullable=False),
        sa.Column("allocation_type", sa.String(12), nullable=False, server_default="sale"),
        sa.Column("return_id", sa.Integer(), sa.ForeignKey("pos_returns.id"), nullable=True),
        sa.Column("original_allocation_id", sa.Integer(), sa.ForeignKey("inventory_cost_allocations.id"), nullable=True),
        sa.Column("quantity", sa.Numeric(18, 3), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("cost_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("journal_id", sa.Integer(), sa.ForeignKey("accounting_journals.id"), nullable=False),
        sa.Column("idempotency_key", sa.String(140), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_inventory_cost_allocation_quantity_positive"),
        sa.CheckConstraint("unit_cost >= 0 AND cost_amount >= 0", name="ck_inventory_cost_allocation_cost_nonnegative"),
        sa.CheckConstraint("allocation_type IN ('sale', 'return')", name="ck_inventory_cost_allocation_type"),
        sa.CheckConstraint("(allocation_type = 'sale' AND return_id IS NULL AND original_allocation_id IS NULL) OR (allocation_type = 'return' AND return_id IS NOT NULL AND original_allocation_id IS NOT NULL)", name="ck_inventory_cost_allocation_return_link"),
    )
    op.create_index("uq_inventory_cost_allocation_org_key", "inventory_cost_allocations",
                    ["organization_id", "idempotency_key"], unique=True)
    op.create_index("ix_inventory_cost_allocation_sale_line", "inventory_cost_allocations",
                    ["organization_id", "sale_line_id", "allocation_type"])
    for col in ("organization_id", "branch_id", "sale_id", "sale_line_id", "batch_id",
                "return_id", "original_allocation_id", "journal_id"):
        op.create_index(f"ix_inventory_cost_allocations_{col}", "inventory_cost_allocations", [col])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE inventory_cost_allocations ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE inventory_cost_allocations FORCE ROW LEVEL SECURITY")
        op.execute("""
            CREATE POLICY tenant_scope_access ON inventory_cost_allocations
            FOR ALL
            USING (
                EXISTS (SELECT 1 FROM memberships m
                    WHERE m.organization_id = inventory_cost_allocations.organization_id
                    AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                    AND m.is_active = true)
                OR inventory_cost_allocations.organization_id =
                    NULLIF(current_setting('app.organization_id', true), '')::integer
                OR public.onecore_is_platform_admin()
            )
            WITH CHECK (
                EXISTS (SELECT 1 FROM memberships m
                    WHERE m.organization_id = inventory_cost_allocations.organization_id
                    AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                    AND m.is_active = true)
                OR inventory_cost_allocations.organization_id =
                    NULLIF(current_setting('app.organization_id', true), '')::integer
                OR public.onecore_is_platform_admin()
            )
        """)


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS tenant_scope_access ON inventory_cost_allocations")
        op.execute("ALTER TABLE inventory_cost_allocations NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE inventory_cost_allocations DISABLE ROW LEVEL SECURITY")
    for col in ("organization_id", "branch_id", "sale_id", "sale_line_id", "batch_id",
                "return_id", "original_allocation_id", "journal_id"):
        op.drop_index(f"ix_inventory_cost_allocations_{col}", table_name="inventory_cost_allocations")
    op.drop_index("ix_inventory_cost_allocation_sale_line", table_name="inventory_cost_allocations")
    op.drop_index("uq_inventory_cost_allocation_org_key", table_name="inventory_cost_allocations")
    op.drop_table("inventory_cost_allocations")
    op.drop_column("pos_accounting_mappings", "cogs_expense_account_id")
    op.drop_column("pos_accounting_mappings", "inventory_asset_account_id")
