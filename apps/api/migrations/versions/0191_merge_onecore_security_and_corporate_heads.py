"""Merge the OneCore corporate/document and internal workflow migration heads.

This revision is intentionally schema-neutral. It makes both independently
maintained migration branches part of one release path so Alembic can upgrade
the database deterministically from the current two-head state.
"""
from alembic import op

revision = "0191_merge_onecore_security_and_corporate_heads"
down_revision = (
    "0165_doc_signing_lifecycle",
    "0185_onecore_internal_workflow_rls",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Merge revision only; all schema changes live in its parent revisions.
    pass


def downgrade() -> None:
    # Keep the graph merged on downgrade; parent revisions own schema rollback.
    pass
