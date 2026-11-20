"""Inventory batch links and landed-cost capitalization workflow."""
from alembic import op
import sqlalchemy as sa

revision = "0110_inventory_landed_costs"
down_revision = "0109_procurement_amendments"
branch_labels = None
depends_on = None


def _tenant_rls(table):
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY tenant_scope_access ON {table}
        FOR ALL
        USING (
            EXISTS (
                SELECT 1 FROM memberships m
                WHERE m.organization_id = {table}.organization_id
                  AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND m.is_active = true
            )
            OR {table}.organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
            OR public.onecore_is_platform_admin()
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM memberships m
                WHERE m.organization_id = {table}.organization_id
                  AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND m.is_active = true
            )
            OR {table}.organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
            OR public.onecore_is_platform_admin()
        )
    """)


def upgrade():
    op.add_column("procurement_goods_receipt_lines", sa.Column(
        "inventory_batch_id", sa.Integer(),
        sa.ForeignKey("inventory_batches.id"), nullable=True,
    ))
    op.create_index(
        "ix_procurement_goods_receipt_lines_inventory_batch_id",
        "procurement_goods_receipt_lines", ["inventory_batch_id"],
    )
    # Existing inspected GRNs already use deterministic lot numbers. Backfill
    # their exact receipt-line -> batch relationship before landed-cost APIs ship.
    op.execute(sa.text("""
        UPDATE procurement_goods_receipt_lines AS grl
        SET inventory_batch_id = batch.id
        FROM procurement_goods_receipts AS gr, inventory_batches AS batch
        WHERE gr.id = grl.goods_receipt_id
          AND batch.organization_id = grl.organization_id
          AND batch.product_id = grl.product_id
          AND batch.lot_number =
              'GRN-' || CAST(gr.id AS VARCHAR) || '-LINE-' || CAST(grl.id AS VARCHAR)
          AND grl.inventory_batch_id IS NULL
    """))
    op.create_table(
        "procurement_landed_costs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("procurement_suppliers.id"), nullable=False),
        sa.Column("purchase_order_id", sa.Integer(), sa.ForeignKey("procurement_purchase_orders.id"), nullable=False),
        sa.Column("goods_receipt_id", sa.Integer(), sa.ForeignKey("procurement_goods_receipts.id"), nullable=False),
        sa.Column("accounting_invoice_id", sa.Integer(), sa.ForeignKey("accounting_invoices.id"), nullable=False, unique=True),
        sa.Column("reference", sa.String(100), nullable=False),
        sa.Column("invoice_number", sa.String(80), nullable=False),
        sa.Column("invoice_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
        sa.Column("allocation_basis", sa.String(16), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending_ap_approval"),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("capitalized_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("capitalized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_procurement_landed_cost_org_key", "procurement_landed_costs",
                    ["organization_id", "idempotency_key"], unique=True)
    op.create_index("ix_procurement_landed_cost_org_invoice", "procurement_landed_costs",
                    ["organization_id", "invoice_number"], unique=True)
    op.create_index("ix_procurement_landed_costs_organization_id", "procurement_landed_costs", ["organization_id"])
    op.create_index("ix_procurement_landed_costs_supplier_id", "procurement_landed_costs", ["supplier_id"])
    op.create_index("ix_procurement_landed_costs_purchase_order_id", "procurement_landed_costs", ["purchase_order_id"])
    op.create_index("ix_procurement_landed_costs_goods_receipt_id", "procurement_landed_costs", ["goods_receipt_id"])
    op.create_table(
        "procurement_landed_cost_allocations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("landed_cost_id", sa.Integer(), sa.ForeignKey("procurement_landed_costs.id"), nullable=False),
        sa.Column("goods_receipt_line_id", sa.Integer(), sa.ForeignKey("procurement_goods_receipt_lines.id"), nullable=False),
        sa.Column("inventory_batch_id", sa.Integer(), sa.ForeignKey("inventory_batches.id"), nullable=False),
        sa.Column("accepted_quantity", sa.Numeric(18, 3), nullable=False),
        sa.Column("allocation_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_procurement_landed_cost_allocation_line", "procurement_landed_cost_allocations",
                    ["landed_cost_id", "goods_receipt_line_id"], unique=True)
    op.create_index("ix_procurement_landed_cost_allocations_organization_id", "procurement_landed_cost_allocations", ["organization_id"])
    op.create_index("ix_procurement_landed_cost_allocations_landed_cost_id", "procurement_landed_cost_allocations", ["landed_cost_id"])
    op.create_index("ix_procurement_landed_cost_allocations_goods_receipt_line_id", "procurement_landed_cost_allocations", ["goods_receipt_line_id"])
    op.create_index("ix_procurement_landed_cost_allocations_inventory_batch_id", "procurement_landed_cost_allocations", ["inventory_batch_id"])
    if op.get_bind().dialect.name == "postgresql":
        _tenant_rls("procurement_landed_costs")
        _tenant_rls("procurement_landed_cost_allocations")


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        for table in ("procurement_landed_cost_allocations", "procurement_landed_costs"):
            op.execute(f"DROP POLICY IF EXISTS tenant_scope_access ON {table}")
            op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.drop_table("procurement_landed_cost_allocations")
    op.drop_table("procurement_landed_costs")
    op.drop_index("ix_procurement_goods_receipt_lines_inventory_batch_id", table_name="procurement_goods_receipt_lines")
    op.drop_column("procurement_goods_receipt_lines", "inventory_batch_id")
