"""Allow catalogue modules to be marked as in development.

Revision ID: 0098_module_development_status
Revises: 0097_pos_refund_branch_scope
Create Date: 2026-11-17
"""
from alembic import op

revision = "0098_module_development_status"
down_revision = "0097_pos_refund_branch_scope"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.drop_constraint("ck_platform_module_status", "platform_modules", type_="check")
    op.create_check_constraint(
        "ck_platform_module_status",
        "platform_modules",
        "status IN ('draft','development','active','beta','deprecated','disabled')",
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    # Refuse to remove a status value that may already be in use.
    from sqlalchemy import text
    in_use = bind.execute(text(
        "SELECT 1 FROM platform_modules WHERE status = 'development' LIMIT 1"
    )).first()
    if in_use:
        raise RuntimeError("Cannot downgrade while modules are marked development")
    op.drop_constraint("ck_platform_module_status", "platform_modules", type_="check")
    op.create_check_constraint(
        "ck_platform_module_status",
        "platform_modules",
        "status IN ('draft','active','beta','deprecated','disabled')",
    )
