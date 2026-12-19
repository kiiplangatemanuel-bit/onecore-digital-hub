"""Authorize OneCore internal workflows and CEO executive operations under RLS.

Revision ID: 0185_onecore_internal_workflow_rls
Revises: 0184_client_implementation_workflow
"""
from alembic import op

revision = "0185_onecore_internal_workflow_rls"
down_revision = "0184_client_implementation_workflow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    # Internal client/product/quotation/delivery records are company-private.
    # Legal drafts are private; published documents remain publicly readable
    # through the existing published-content policy.
    op.execute("""
        CREATE POLICY portal_workflow_onecore_admin_select
        ON portal_workflow_records
        FOR SELECT USING (
            (
                portal_key = 'onecore_delivery'
                AND organization_id IS NULL
                AND visibility = 'private'
                AND EXISTS (
                    SELECT 1 FROM users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.platform_role IN ('root_superadmin', 'platform_admin', 'ceo', 'client_delivery_manager')
                      AND u.is_active = true
                )
            )
            OR (
                portal_key = 'legal'
                AND organization_id IS NULL
                AND EXISTS (
                    SELECT 1 FROM users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.platform_role IN ('root_superadmin', 'ceo')
                      AND u.is_active = true
                )
            )
            OR (
                portal_key = 'careers'
                AND organization_id IS NULL
                AND EXISTS (
                    SELECT 1 FROM users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.platform_role IN ('root_superadmin', 'ceo', 'recruitment_admin')
                      AND u.is_active = true
                )
            )
        )
    """)

    op.execute("""
        CREATE POLICY portal_workflow_assigned_developer_select
        ON portal_workflow_records
        FOR SELECT USING (
            portal_key = 'onecore_delivery'
            AND record_type = 'delivery'
            AND organization_id IS NULL
            AND visibility = 'private'
            AND payload ->> 'assigned_developer_user_id' = current_setting('app.user_id', true)
            AND EXISTS (
                SELECT 1 FROM users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.platform_role = 'product_developer'
                  AND u.is_active = true
            )
        )
    """)

    op.execute("""
        CREATE POLICY portal_workflow_assigned_developer_update
        ON portal_workflow_records
        FOR UPDATE
        USING (
            portal_key = 'onecore_delivery'
            AND record_type = 'delivery'
            AND organization_id IS NULL
            AND visibility = 'private'
            AND payload ->> 'assigned_developer_user_id' = current_setting('app.user_id', true)
            AND EXISTS (
                SELECT 1 FROM users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.platform_role = 'product_developer'
                  AND u.is_active = true
            )
        )
        WITH CHECK (
            portal_key = 'onecore_delivery'
            AND record_type = 'delivery'
            AND organization_id IS NULL
            AND visibility = 'private'
            AND payload ->> 'assigned_developer_user_id' = current_setting('app.user_id', true)
            AND EXISTS (
                SELECT 1 FROM users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.platform_role = 'product_developer'
                  AND u.is_active = true
            )
        )
    """)

    op.execute("""
        CREATE POLICY portal_workflow_onecore_admin_insert
        ON portal_workflow_records
        FOR INSERT WITH CHECK (
            owner_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            AND organization_id IS NULL
            AND (
                (
                    portal_key = 'onecore_delivery'
                    AND visibility = 'private'
                    AND EXISTS (
                        SELECT 1 FROM users u
                        WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                          AND u.platform_role IN ('root_superadmin', 'platform_admin', 'ceo', 'client_delivery_manager')
                          AND u.is_active = true
                    )
                )
                OR (
                    portal_key = 'legal'
                    AND visibility IN ('private', 'public')
                    AND EXISTS (
                        SELECT 1 FROM users u
                        WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                          AND u.platform_role IN ('root_superadmin', 'ceo')
                          AND u.is_active = true
                    )
                )
                OR (
                    portal_key = 'careers'
                    AND record_type = 'vacancy'
                    AND organization_id IS NULL
                    AND visibility = 'private'
                    AND status = 'draft'
                    AND EXISTS (
                        SELECT 1 FROM users u
                        WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                          AND u.platform_role IN ('root_superadmin', 'ceo', 'recruitment_admin')
                          AND u.is_active = true
                    )
                )
                OR (
                    portal_key = 'careers'
                    AND record_type IN ('vacancy', 'company_information')
                    AND organization_id IS NULL
                    AND visibility = 'public'
                    AND status = 'published'
                    AND EXISTS (
                        SELECT 1 FROM users u
                        WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                          AND u.platform_role IN ('root_superadmin', 'ceo', 'recruitment_admin')
                          AND u.is_active = true
                    )
                )
            )
        )
    """)

    op.execute("""
        CREATE POLICY portal_workflow_recruitment_publish
        ON portal_workflow_records
        FOR INSERT WITH CHECK (
            owner_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            AND portal_key = 'careers'
            AND record_type IN ('vacancy', 'company_information')
            AND organization_id IS NULL
            AND visibility = 'public'
            AND status = 'published'
            AND EXISTS (
                SELECT 1 FROM users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.platform_role = 'recruitment_admin'
                  AND u.is_active = true
            )
        )
    """)

    op.execute("""
        CREATE POLICY portal_workflow_onecore_admin_update
        ON portal_workflow_records
        FOR UPDATE
        USING (
            (
                portal_key = 'onecore_delivery'
                AND organization_id IS NULL
                AND visibility = 'private'
                AND EXISTS (
                    SELECT 1 FROM users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.platform_role IN ('root_superadmin', 'platform_admin', 'ceo', 'client_delivery_manager')
                      AND u.is_active = true
                )
            )
            OR (
                portal_key = 'legal'
                AND organization_id IS NULL
                AND EXISTS (
                    SELECT 1 FROM users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.platform_role IN ('root_superadmin', 'ceo')
                      AND u.is_active = true
                )
            )
            OR (
                portal_key = 'careers'
                AND organization_id IS NULL
                AND EXISTS (
                    SELECT 1 FROM users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.platform_role IN ('root_superadmin', 'ceo', 'recruitment_admin')
                      AND u.is_active = true
                )
            )
        )
        WITH CHECK (
            (
                portal_key = 'onecore_delivery'
                AND organization_id IS NULL
                AND visibility = 'private'
                AND EXISTS (
                    SELECT 1 FROM users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.platform_role IN ('root_superadmin', 'platform_admin', 'ceo', 'client_delivery_manager')
                      AND u.is_active = true
                )
            )
            OR (
                portal_key = 'legal'
                AND organization_id IS NULL
                AND visibility IN ('private', 'public')
                AND EXISTS (
                    SELECT 1 FROM users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.platform_role IN ('root_superadmin', 'ceo')
                      AND u.is_active = true
                )
            )
            OR (
                portal_key = 'careers'
                AND organization_id IS NULL
                AND EXISTS (
                    SELECT 1 FROM users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.platform_role IN ('root_superadmin', 'ceo', 'recruitment_admin')
                      AND u.is_active = true
                )
            )
        )
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("DROP POLICY IF EXISTS portal_workflow_assigned_developer_update ON portal_workflow_records")
    op.execute("DROP POLICY IF EXISTS portal_workflow_assigned_developer_select ON portal_workflow_records")
    op.execute("DROP POLICY IF EXISTS portal_workflow_onecore_admin_update ON portal_workflow_records")
    op.execute("DROP POLICY IF EXISTS portal_workflow_recruitment_publish ON portal_workflow_records")
    op.execute("DROP POLICY IF EXISTS portal_workflow_onecore_admin_insert ON portal_workflow_records")
    op.execute("DROP POLICY IF EXISTS portal_workflow_onecore_admin_select ON portal_workflow_records")
