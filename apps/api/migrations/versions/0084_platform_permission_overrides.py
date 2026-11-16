"""Persist audited per-user platform permission overrides."""
from alembic import op
import sqlalchemy as sa

revision = "0084_platform_permission_overrides"
down_revision = "0083_merge_workflow_sacco"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "platform_permission_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("permission", sa.String(length=120), nullable=False),
        sa.Column("effect", sa.String(length=12), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("granted_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "permission", name="uq_platform_permission_override_user_permission"),
        sa.CheckConstraint("effect IN ('grant', 'revoke')", name="ck_platform_permission_override_effect"),
    )
    op.create_index("ix_platform_permission_override_user", "platform_permission_overrides", ["user_id"])


def downgrade():
    op.drop_index("ix_platform_permission_override_user", table_name="platform_permission_overrides")
    op.drop_table("platform_permission_overrides")
