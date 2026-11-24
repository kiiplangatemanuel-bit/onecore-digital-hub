"""Persist immutable BOS commercial terms on each subscription.

Revision ID: 0147_subscription_commercial_snapshot
Revises: 0146_bos_commercial_catalogue
"""
from alembic import op
import sqlalchemy as sa

revision = "0147_subscription_commercial_snapshot"
down_revision = "0146_bos_commercial_catalogue"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "organization_subscriptions",
        sa.Column(
            "commercial_snapshot",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )
    # Existing subscriptions keep their historical amount/currency/interval.
    # This migration deliberately does not infer package versions from today's
    # catalogue: legacy contracts are marked as legacy snapshots.
    op.execute(
        sa.text(
            "UPDATE organization_subscriptions "
            "SET commercial_snapshot = :snapshot "
            "WHERE commercial_snapshot = :empty"
        ).bindparams(
            sa.bindparam("snapshot", type_=sa.JSON()),
            sa.bindparam("empty", type_=sa.JSON()),
        ),
        {"snapshot": {"schema_version": 1, "legacy": True},
         "empty": {}},
    )


def downgrade():
    op.drop_column("organization_subscriptions", "commercial_snapshot")
