"""Grant onecore_api core session, membership, branch, audit insert, M-Pesa, and developer RLS-guarded privileges.

Revision ID: 0177_onecore_api_core_session_grants
Revises: 0176_session_refresh_rotation
"""
from alembic import op
import sqlalchemy as sa


revision = "0177_onecore_api_core_session_grants"
down_revision = "0176_session_refresh_rotation"
branch_labels = None
depends_on = None

_RW_TABLES = (
    "memberships",
    "branches",
    "records",
    "developer_api_keys",
    "developer_api_key_usages",
    "developer_webhook_endpoints",
    "developer_webhook_deliveries",
)

_RIU_TABLES = (
    "mpesa_payment_intents",
    "mpesa_refund_intents",
)


def _grant_sequence(bind, table_name: str) -> None:
    sequence = bind.execute(
        sa.text("SELECT pg_get_serial_sequence(:table_name, 'id')"),
        {"table_name": f"public.{table_name}"},
    ).scalar_one_or_none()
    if sequence:
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_api")


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    role_exists = bind.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api')")
    ).scalar_one()
    if not role_exists:
        return

    for table in _RW_TABLES:
        op.execute(
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{table} TO onecore_api"
        )
        _grant_sequence(bind, table)

    for table in _RIU_TABLES:
        op.execute(
            f"GRANT SELECT, INSERT, UPDATE ON TABLE public.{table} TO onecore_api"
        )
        _grant_sequence(bind, table)

    # Audit events remain strictly append-only; never grant UPDATE, DELETE, or TRUNCATE.
    op.execute("GRANT SELECT, INSERT ON TABLE public.audit_events TO onecore_api")
    _grant_sequence(bind, "audit_events")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    role_exists = bind.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api')")
    ).scalar_one()
    if not role_exists:
        return

    for table in (*_RW_TABLES, *_RIU_TABLES, "audit_events"):
        op.execute(f"REVOKE ALL ON TABLE public.{table} FROM onecore_api")
