"""Restrict the developer-admin SECURITY DEFINER predicate to the API role.

The predicate is used by RLS policies on developer API key administration.
It must not be callable through the public Supabase Data API roles.
"""
from alembic import op

revision = "0146_restrict_developer_api_admin_execute"
down_revision = "0145_global_organization_knowledge"
branch_labels = None
depends_on = None


def _apply_restricted_grants() -> None:
    op.execute(
        "REVOKE EXECUTE ON FUNCTION public.onecore_is_developer_api_admin() "
        "FROM PUBLIC, anon, authenticated"
    )
    # The API login is a member of onecore_api; its transaction-local role
    # switch makes the predicate available during RLS evaluation.
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.onecore_is_developer_api_admin() "
        "TO onecore_api"
    )


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    _apply_restricted_grants()


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    # Keep this security hardening on downgrade. Re-granting PUBLIC would
    # reopen an externally callable SECURITY DEFINER RPC.
    _apply_restricted_grants()
