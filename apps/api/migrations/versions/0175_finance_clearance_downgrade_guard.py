"""Refuse a downgrade that would discard independent finance attestations.

Revision ID: 0175_finance_clearance_downgrade_guard
Revises: 0174_education_finance_clearance

The mainline 0172 migration creates education_finance_clearances. Its downgrade
drops that table. This guard runs first during a downgrade and blocks the
operation whenever records exist, preserving the attestations rather than
silently deleting them. Empty-table downgrade remains reversible.
"""
from alembic import op
import sqlalchemy as sa

revision = "0175_finance_clearance_downgrade_guard"
down_revision = "0174_education_finance_clearance"
branch_labels = None
depends_on = None


def upgrade():
    # Guard is enforced by the downgrade hook; no schema change is required.
    pass


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("education_finance_clearances"):
        return
    count = bind.execute(
        sa.text("SELECT count(*) FROM education_finance_clearances")
    ).scalar_one()
    if count:
        raise RuntimeError(
            "Unsafe downgrade blocked: education_finance_clearances contains "
            f"{count} finance attestation record(s). Export and explicitly "
            "migrate these records before attempting a destructive downgrade."
        )
