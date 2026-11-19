"""Grant the API runtime narrowly scoped support verification access.

Revision ID: 0131_support_verification_runtime_grants
Revises: 0130_public_support_audit_rls

The support ticket RLS policies added for public verification use EXISTS
subqueries against support_ticket_verifications. PostgreSQL checks the
runtime role's table privileges for those subqueries as well as the RLS
policy. The API role also creates, reads and consumes verification rows.
RLS remains authoritative for which rows can be read or changed.
"""
import sqlalchemy as sa
from alembic import op


revision = "0131_support_verification_runtime_grants"
down_revision = "0130_public_support_audit_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    api_role_exists = bind.execute(
        sa.text("SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api'")
    ).scalar_one_or_none()
    if not api_role_exists:
        return

    # Do not grant DELETE or bypass RLS. Verification row access continues to
    # be constrained by support_verification_select/insert/update policies.
    op.execute(
        "GRANT SELECT, INSERT, UPDATE "
        "ON TABLE public.support_ticket_verifications TO onecore_api"
    )
    op.execute(
        "GRANT USAGE, SELECT "
        "ON SEQUENCE public.support_ticket_verifications_id_seq TO onecore_api"
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    api_role_exists = bind.execute(
        sa.text("SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api'")
    ).scalar_one_or_none()
    if not api_role_exists:
        return

    op.execute(
        "REVOKE SELECT, INSERT, UPDATE "
        "ON TABLE public.support_ticket_verifications FROM onecore_api"
    )
    op.execute(
        "REVOKE USAGE, SELECT "
        "ON SEQUENCE public.support_ticket_verifications_id_seq FROM onecore_api"
    )
