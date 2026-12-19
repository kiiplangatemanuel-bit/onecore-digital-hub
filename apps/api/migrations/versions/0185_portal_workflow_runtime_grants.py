"""Grant the runtime API role privileges on portal workflow records.

Revision ID: 0185_portal_workflow_runtime_grants
Revises: 0184_client_implementation_workflow
"""
from alembic import op
import sqlalchemy as sa


revision = "0185_portal_workflow_runtime_grants"
down_revision = "0184_client_implementation_workflow"
branch_labels = None
depends_on = None


def _runtime_role_exists(bind):
    return bind.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api')")
    ).scalar_one()


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql" or not _runtime_role_exists(bind):
        return

    # SQL privileges are separate from RLS. Keep the existing forced RLS
    # policies intact; the runtime role still sees only rows allowed by them.
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE "
        "ON TABLE public.portal_workflow_records TO onecore_api"
    )
    sequence = bind.execute(
        sa.text("SELECT pg_get_serial_sequence('public.portal_workflow_records', 'id')")
    ).scalar_one_or_none()
    if sequence:
        # The sequence name is returned by PostgreSQL for this owned column.
        quoted_sequence = bind.dialect.identifier_preparer.quote(sequence.split(".")[-1])
        op.execute(
            f"GRANT USAGE, SELECT ON SEQUENCE public.{quoted_sequence} TO onecore_api"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql" or not _runtime_role_exists(bind):
        return
    op.execute(
        "REVOKE ALL PRIVILEGES ON TABLE public.portal_workflow_records FROM onecore_api"
    )
    sequence = bind.execute(
        sa.text("SELECT pg_get_serial_sequence('public.portal_workflow_records', 'id')")
    ).scalar_one_or_none()
    if sequence:
        quoted_sequence = bind.dialect.identifier_preparer.quote(sequence.split(".")[-1])
        op.execute(
            f"REVOKE ALL PRIVILEGES ON SEQUENCE public.{quoted_sequence} FROM onecore_api"
        )
