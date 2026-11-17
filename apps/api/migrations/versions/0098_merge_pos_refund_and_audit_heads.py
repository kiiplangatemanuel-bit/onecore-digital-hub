"""Merge the POS refund branch-scope and immutable audit migration branches.

Revision ID: 0098_merge_pos_refund_and_audit_heads
Revises: 0097_pos_refund_branch_scope, 0097_immutable_audit_events
Create Date: 2026-11-17

This is a graph-only Alembic merge. Both parent migrations have already
performed their schema/security changes; this revision intentionally performs
no DDL or data mutation. It allows subsequent migrations to descend from one
canonical head without rewriting already-applied migration history.
"""
revision = "0098_merge_pos_refund_and_audit_heads"
down_revision = (
    "0097_pos_refund_branch_scope",
    "0097_immutable_audit_events",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    # Alembic downgrade re-exposes the two parent heads; it does not reverse
    # either parent's security changes.
    pass
