"""Ensure token-scoped UPDATE policy exists for SELECT FOR UPDATE invitation locking.

Revision ID: 0091_invitation_token_lock_policy
Revises: 0090_invitation_token_lookup
"""
from alembic import op

revision = "0091_invitation_token_lock_policy"
down_revision = "0090_invitation_token_lookup"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("""
        DO $onecore$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_policies
                WHERE schemaname = 'public'
                  AND tablename = 'organization_invitations'
                  AND policyname = 'organization_invitation_token_update'
            ) THEN
                CREATE POLICY organization_invitation_token_update
                ON public.organization_invitations
                FOR UPDATE TO onecore_api
                USING (
                    token_hash = NULLIF(current_setting('app.invitation_token_hash', true), '')
                )
                WITH CHECK (
                    token_hash = NULLIF(current_setting('app.invitation_token_hash', true), '')
                );
            END IF;
        END
        $onecore$;
    """)
    op.execute("GRANT UPDATE (accepted_at) ON TABLE public.organization_invitations TO onecore_api")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("DROP POLICY IF EXISTS organization_invitation_token_update ON public.organization_invitations")
