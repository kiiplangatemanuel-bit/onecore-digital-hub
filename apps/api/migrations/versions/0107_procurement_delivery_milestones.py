"""Supplier-acknowledged purchase-order delivery milestones."""
from alembic import op
import sqlalchemy as sa

revision = "0107_procurement_delivery_milestones"
down_revision = "0106_procurement_amendments"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "procurement_delivery_milestones",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("purchase_order_id", sa.Integer(), sa.ForeignKey("procurement_purchase_orders.id"), nullable=False),
        sa.Column("purchase_order_line_id", sa.Integer(), sa.ForeignKey("procurement_purchase_order_lines.id"), nullable=False),
        sa.Column("milestone_number", sa.Integer(), nullable=False),
        sa.Column("quantity_expected", sa.Numeric(18, 3), nullable=False),
        sa.Column("expected_delivery_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="awaiting_supplier_acknowledgement"),
        sa.Column("supplier_note", sa.String(500), nullable=False, server_default=""),
        sa.Column("supplier_acknowledged_at", sa.DateTime(timezone=True)),
        sa.Column("supplier_acknowledged_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_procurement_delivery_milestone_number",
        "procurement_delivery_milestones",
        ["organization_id", "purchase_order_id", "milestone_number"],
        unique=True,
    )
    op.create_index(
        "ix_procurement_delivery_milestone_org_po",
        "procurement_delivery_milestones",
        ["organization_id", "purchase_order_id"],
    )
    op.create_index(
        "ix_procurement_delivery_milestones_organization_id",
        "procurement_delivery_milestones",
        ["organization_id"],
    )
    op.create_index(
        "ix_procurement_delivery_milestones_purchase_order_id",
        "procurement_delivery_milestones",
        ["purchase_order_id"],
    )
    op.create_index(
        "ix_procurement_delivery_milestones_purchase_order_line_id",
        "procurement_delivery_milestones",
        ["purchase_order_line_id"],
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE procurement_delivery_milestones ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE procurement_delivery_milestones FORCE ROW LEVEL SECURITY")
        op.execute("""
            CREATE POLICY tenant_scope_access ON procurement_delivery_milestones
            FOR ALL
            USING (
                EXISTS (
                    SELECT 1 FROM memberships m
                    WHERE m.organization_id = procurement_delivery_milestones.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
                OR procurement_delivery_milestones.organization_id =
                   NULLIF(current_setting('app.organization_id', true), '')::integer
                OR public.onecore_is_platform_admin()
            )
            WITH CHECK (
                EXISTS (
                    SELECT 1 FROM memberships m
                    WHERE m.organization_id = procurement_delivery_milestones.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
                OR procurement_delivery_milestones.organization_id =
                   NULLIF(current_setting('app.organization_id', true), '')::integer
                OR public.onecore_is_platform_admin()
            )
        """)


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS tenant_scope_access ON procurement_delivery_milestones")
        op.execute("ALTER TABLE procurement_delivery_milestones NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE procurement_delivery_milestones DISABLE ROW LEVEL SECURITY")
    op.drop_table("procurement_delivery_milestones")
