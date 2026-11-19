"""Link scheduled delivery milestones to inspected goods-receipt evidence."""
from alembic import op
import sqlalchemy as sa

revision = "0108_procurement_delivery_receipt_evidence"
down_revision = "0107_procurement_delivery_milestones"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "procurement_delivery_milestones",
        sa.Column("goods_receipt_line_id", sa.Integer(),
                  sa.ForeignKey("procurement_goods_receipt_lines.id"), nullable=True),
    )
    op.add_column(
        "procurement_delivery_milestones",
        sa.Column("actual_received_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_procurement_delivery_milestone_grn_line",
        "procurement_delivery_milestones",
        ["goods_receipt_line_id"],
        unique=True,
    )


def downgrade():
    op.drop_index("ix_procurement_delivery_milestone_grn_line", table_name="procurement_delivery_milestones")
    op.drop_column("procurement_delivery_milestones", "actual_received_at")
    op.drop_column("procurement_delivery_milestones", "goods_receipt_line_id")
