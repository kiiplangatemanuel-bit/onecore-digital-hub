"""Add rotating refresh token hash and lifetime columns to user_sessions."""
from alembic import op
import sqlalchemy as sa


revision = "0176_session_refresh_rotation"
down_revision = "0175_finance_clearance_downgrade_guard"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("user_sessions", sa.Column("refresh_token_hash", sa.String(64), nullable=True))
    op.add_column("user_sessions", sa.Column("previous_refresh_token_hash", sa.String(64), nullable=True))
    op.add_column("user_sessions", sa.Column("refresh_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("user_sessions", sa.Column("refresh_rotated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "uq_user_sessions_refresh_token_hash",
        "user_sessions",
        ["refresh_token_hash"],
        unique=True,
        postgresql_where=sa.text("refresh_token_hash IS NOT NULL"),
        sqlite_where=sa.text("refresh_token_hash IS NOT NULL"),
    )


def downgrade():
    op.drop_index("uq_user_sessions_refresh_token_hash", table_name="user_sessions")
    op.drop_column("user_sessions", "refresh_rotated_at")
    op.drop_column("user_sessions", "refresh_expires_at")
    op.drop_column("user_sessions", "previous_refresh_token_hash")
    op.drop_column("user_sessions", "refresh_token_hash")
