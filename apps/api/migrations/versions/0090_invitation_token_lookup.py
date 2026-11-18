"""Allow secure invitation-token lookup during invited account creation.

Revision ID: 0090_invitation_token_lookup
Revises: 0089_qa_tenant_marker
"""
from alembic import op

revision = "0090_invitation_token_lookup"
down_revision = "0089_qa_tenant_marker"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("""
        CREATE POLICY organization_invitation_token_lookup
        ON public.organization_invitations
        FOR SELECT TO onecore_api
        USING (token_hash = NULLIF(current_setting('app.invitation_token_hash', true), ''))
    """)
    op.execute("""
        CREATE POLICY organization_invitation_token_update
        ON public.organization_invitations
        FOR UPDATE TO onecore_api
        USING (token_hash = NULLIF(current_setting('app.invitation_token_hash', true), ''))
        WITH CHECK (token_hash = NULLIF(current_setting('app.invitation_token_hash', true), ''))
    """)
    op.execute("GRANT SELECT ON TABLE public.organization_invitations TO onecore_api")
    op.execute("GRANT UPDATE (accepted_at) ON TABLE public.organization_invitations TO onecore_api")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("DROP POLICY IF EXISTS organization_invitation_token_update ON public.organization_invitations")
    op.execute("DROP POLICY IF EXISTS organization_invitation_token_lookup ON public.organization_invitations")
