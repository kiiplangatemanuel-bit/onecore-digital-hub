"""Versioned purchase-order amendments with supplier acknowledgement."""
from alembic import op
import sqlalchemy as sa

revision = "0060_procurement_amendments"
down_revision = "0059_tenant_domain_row_level_security"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "procurement_purchase_order_amendments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("purchase_order_id", sa.Integer(), sa.ForeignKey("procurement_purchase_orders.id"), nullable=False),
        sa.Column("amendment_number", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("changes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending_supplier_acknowledgement"),
        sa.Column("supplier_response_note", sa.String(500), nullable=False, server_default=""),
        sa.Column("supplier_responded_at", sa.DateTime(timezone=True)),
        sa.Column("supplier_responded_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_procurement_po_amendment_number",
        "procurement_purchase_order_amendments",
        ["organization_id", "purchase_order_id", "amendment_number"],
        unique=True,
    )
    op.create_index(
        "ix_procurement_purchase_order_amendments_organization_id",
        "procurement_purchase_order_amendments",
        ["organization_id"],
    )
    op.create_index(
        "ix_procurement_purchase_order_amendments_purchase_order_id",
        "procurement_purchase_order_amendments",
        ["purchase_order_id"],
    )
    # The previous tenant-RLS discovery migration has already run by the time
    # this new tenant-owned table is created; attach the same forced policy here.
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE procurement_purchase_order_amendments ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE procurement_purchase_order_amendments FORCE ROW LEVEL SECURITY")
        op.execute("""
            CREATE POLICY tenant_scope_access ON procurement_purchase_order_amendments
            FOR ALL
            USING (
                EXISTS (
                    SELECT 1 FROM memberships m
                    WHERE m.organization_id = procurement_purchase_order_amendments.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
                OR procurement_purchase_order_amendments.organization_id =
                   NULLIF(current_setting('app.organization_id', true), '')::integer
                OR public.onecore_is_platform_admin()
            )
            WITH CHECK (
                EXISTS (
                    SELECT 1 FROM memberships m
                    WHERE m.organization_id = procurement_purchase_order_amendments.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
                OR procurement_purchase_order_amendments.organization_id =
                   NULLIF(current_setting('app.organization_id', true), '')::integer
                OR public.onecore_is_platform_admin()
            )
        """)


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS tenant_scope_access ON procurement_purchase_order_amendments")
        op.execute("ALTER TABLE procurement_purchase_order_amendments NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE procurement_purchase_order_amendments DISABLE ROW LEVEL SECURITY")
    op.drop_table("procurement_purchase_order_amendments")
