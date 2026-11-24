"""Add inventory adjustment, write-off and transfer cost evidence."""
from alembic import op
import sqlalchemy as sa

revision = "0148_inventory_adjustment_transfer_costs"
down_revision = "0147_inventory_cost_allocations"
branch_labels = None
depends_on = None


def upgrade():
    for name in ("writeoff_expense_account_id", "inventory_adjustment_account_id",
                 "inventory_in_transit_account_id"):
        op.add_column("pos_accounting_mappings", sa.Column(
            name, sa.Integer(), sa.ForeignKey("accounting_accounts.id"), nullable=True
        ))

    op.create_table(
        "inventory_transfer_cost_allocations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("transfer_id", sa.Integer(), sa.ForeignKey("inventory_transfers.id"), nullable=False),
        sa.Column("transfer_line_id", sa.Integer(), sa.ForeignKey("inventory_transfer_lines.id"), nullable=False),
        sa.Column("source_batch_id", sa.Integer(), sa.ForeignKey("inventory_batches.id"), nullable=False),
        sa.Column("destination_batch_id", sa.Integer(), sa.ForeignKey("inventory_batches.id"), nullable=True),
        sa.Column("quantity", sa.Numeric(18, 3), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("cost_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("dispatch_journal_id", sa.Integer(), sa.ForeignKey("accounting_journals.id"), nullable=True),
        sa.Column("receipt_journal_id", sa.Integer(), sa.ForeignKey("accounting_journals.id"), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="in_transit"),
        sa.Column("idempotency_key", sa.String(140), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_inventory_transfer_cost_quantity_positive"),
        sa.CheckConstraint("unit_cost >= 0 AND cost_amount >= 0", name="ck_inventory_transfer_cost_nonnegative"),
        sa.CheckConstraint("status IN ('in_transit', 'received')", name="ck_inventory_transfer_cost_status"),
    )
    op.create_index("uq_inventory_transfer_cost_org_key", "inventory_transfer_cost_allocations",
                    ["organization_id", "idempotency_key"], unique=True)
    op.create_index("ix_inventory_transfer_cost_transfer", "inventory_transfer_cost_allocations",
                    ["organization_id", "transfer_id", "status"])
    op.create_table(
        "inventory_adjustment_cost_allocations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
        sa.Column("stocktake_id", sa.Integer(), sa.ForeignKey("inventory_stocktakes.id"), nullable=True),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("inventory_batches.id"), nullable=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("inventory_products.id"), nullable=False),
        sa.Column("adjustment_type", sa.String(16), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 3), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("cost_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("journal_id", sa.Integer(), sa.ForeignKey("accounting_journals.id"), nullable=False),
        sa.Column("idempotency_key", sa.String(140), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_inventory_adjustment_quantity_positive"),
        sa.CheckConstraint("unit_cost >= 0 AND cost_amount >= 0", name="ck_inventory_adjustment_cost_nonnegative"),
        sa.CheckConstraint("adjustment_type IN ('stocktake_gain', 'stocktake_loss', 'writeoff')",
                           name="ck_inventory_adjustment_type"),
    )
    op.create_index("uq_inventory_adjustment_org_key", "inventory_adjustment_cost_allocations",
                    ["organization_id", "idempotency_key"], unique=True)
    op.create_index("ix_inventory_adjustment_stocktake", "inventory_adjustment_cost_allocations",
                    ["organization_id", "stocktake_id"])

    for col in ("organization_id", "transfer_id", "transfer_line_id", "source_batch_id"):
        op.create_index(f"ix_inventory_transfer_cost_allocations_{col}",
                        "inventory_transfer_cost_allocations", [col])
    for col in ("organization_id", "branch_id", "stocktake_id", "batch_id", "product_id", "journal_id"):
        op.create_index(f"ix_inventory_adjustment_cost_allocations_{col}",
                        "inventory_adjustment_cost_allocations", [col])
    if op.get_bind().dialect.name == "postgresql":
        for table in ("inventory_transfer_cost_allocations", "inventory_adjustment_cost_allocations"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"""
                CREATE POLICY tenant_scope_access ON {table}
                FOR ALL
                USING (
                    EXISTS (SELECT 1 FROM memberships m
                        WHERE m.organization_id = {table}.organization_id
                        AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                        AND m.is_active = true)
                    OR {table}.organization_id =
                        NULLIF(current_setting('app.organization_id', true), '')::integer
                    OR public.onecore_is_platform_admin()
                )
                WITH CHECK (
                    EXISTS (SELECT 1 FROM memberships m
                        WHERE m.organization_id = {table}.organization_id
                        AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                        AND m.is_active = true)
                    OR {table}.organization_id =
                        NULLIF(current_setting('app.organization_id', true), '')::integer
                    OR public.onecore_is_platform_admin()
                )
            """)


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        for table in ("inventory_transfer_cost_allocations", "inventory_adjustment_cost_allocations"):
            op.execute(f"DROP POLICY IF EXISTS tenant_scope_access ON {table}")
            op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    for col in ("organization_id", "branch_id", "stocktake_id", "batch_id", "product_id", "journal_id"):
        op.drop_index(f"ix_inventory_adjustment_cost_allocations_{col}",
                      table_name="inventory_adjustment_cost_allocations")
    for col in ("organization_id", "transfer_id", "transfer_line_id", "source_batch_id"):
        op.drop_index(f"ix_inventory_transfer_cost_allocations_{col}",
                      table_name="inventory_transfer_cost_allocations")
    op.drop_index("ix_inventory_adjustment_stocktake", table_name="inventory_adjustment_cost_allocations")
    op.drop_index("uq_inventory_adjustment_org_key", table_name="inventory_adjustment_cost_allocations")
    op.drop_table("inventory_adjustment_cost_allocations")
    op.drop_index("ix_inventory_transfer_cost_transfer", table_name="inventory_transfer_cost_allocations")
    op.drop_index("uq_inventory_transfer_cost_org_key", table_name="inventory_transfer_cost_allocations")
    op.drop_table("inventory_transfer_cost_allocations")
    for name in ("inventory_in_transit_account_id", "inventory_adjustment_account_id",
                 "writeoff_expense_account_id"):
        op.drop_column("pos_accounting_mappings", name)
