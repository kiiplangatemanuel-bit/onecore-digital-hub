"""Allow recipients to read published platform-wide notices through the API.

Revision ID: 0106_global_notice_recipient_read
Revises: 0105_pos_peripheral_delivery_retry_lease
"""
from alembic import op


revision = "0106_global_notice_recipient_read"
down_revision = "0105_pos_peripheral_delivery_retry_lease"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Global notices have organization_id NULL. The existing tenant-scope policy
    # intentionally protects tenant rows, but otherwise hides these notices from
    # ordinary organization users because onecore_api does not bypass RLS.
    # Permit only the trusted API role to read currently published global notices,
    # and enforce optional user/platform-role audience filters inside RLS.
    op.execute("""
        DROP POLICY IF EXISTS system_notice_global_published_read
        ON public.system_notices
    """)
    op.execute("""
        CREATE POLICY system_notice_global_published_read
        ON public.system_notices
        FOR SELECT TO onecore_api
        USING (
            organization_id IS NULL
            AND status = 'published'
            AND starts_at <= now()
            AND (expires_at IS NULL OR expires_at > now())
            AND NULLIF(current_setting('app.user_id', true), '') IS NOT NULL
            AND (
                (audience::jsonb -> 'user_ids') IS NULL
                OR (audience::jsonb -> 'user_ids') @>
                   jsonb_build_array(NULLIF(current_setting('app.user_id', true), '')::integer)
            )
            AND (
                (audience::jsonb -> 'platform_roles') IS NULL
                OR EXISTS (
                    SELECT 1
                    FROM public.users AS recipient
                    WHERE recipient.id =
                        NULLIF(current_setting('app.user_id', true), '')::integer
                      AND (audience::jsonb -> 'platform_roles') ? recipient.platform_role
                )
            )
        )
    """)


def downgrade() -> None:
    op.execute("""
        DROP POLICY IF EXISTS system_notice_global_published_read
        ON public.system_notices
    """)
