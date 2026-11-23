"""Add tenant-scoped idempotency to finance journal creation.

Revision ID: 0148_accounting_journal_idempotency
Revises: 0147_workflow_notification_dead_letter
"""
from alembic import op
import sqlalchemy as sa

revision = "0148_accounting_journal_idempotency"
down_revision = "0147_workflow_notification_dead_letter"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("accounting_journals", sa.Column("idempotency_key", sa.String(length=100), nullable=True))
    op.add_column("accounting_journals", sa.Column("request_fingerprint", sa.String(length=64), nullable=True))
    op.create_unique_constraint(
        "uq_accounting_journal_org_idempotency",
        "accounting_journals",
        ["organization_id", "idempotency_key"],
    )


def downgrade():
    op.drop_constraint(
        "uq_accounting_journal_org_idempotency",
        "accounting_journals",
        type_="unique",
    )
    op.drop_column("accounting_journals", "request_fingerprint")
    op.drop_column("accounting_journals", "idempotency_key")
