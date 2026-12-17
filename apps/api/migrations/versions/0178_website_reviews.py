"""Create website_reviews and website_review_reports with forced PostgreSQL RLS and onecore_api grants.

Revision ID: 0178_website_reviews
Revises: 0177_onecore_api_core_session_grants
"""
from alembic import op
import sqlalchemy as sa


revision = "0178_website_reviews"
down_revision = "0177_onecore_api_core_session_grants"
branch_labels = None
depends_on = None


def _grant_sequence(bind, table_name: str) -> None:
    sequence = bind.execute(
        sa.text("SELECT pg_get_serial_sequence(:table_name, 'id')"),
        {"table_name": f"public.{table_name}"},
    ).scalar_one_or_none()
    if sequence:
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_api")


def upgrade() -> None:
    op.create_table(
        "website_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("service_category", sa.String(48), nullable=False),
        sa.Column("reviewer_display_name", sa.String(120), nullable=False),
        sa.Column("organization_name_snapshot", sa.String(200), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("feedback", sa.Text(), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("verification_basis", sa.String(160), nullable=False, server_default=""),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending_approval"),
        sa.Column("moderation_history", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column(
            "reviewed_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "service_category IN ('onecore_websites','website_design_development','erp_implementations','school_management','university_management','corporate_software','ict_consultancy_support')",
            name="ck_website_reviews_category",
        ),
        sa.CheckConstraint("rating >= 1 AND rating <= 5", name="ck_website_reviews_rating"),
        sa.CheckConstraint(
            "length(trim(feedback)) >= 15 AND length(feedback) <= 2000",
            name="ck_website_reviews_feedback_len",
        ),
        sa.CheckConstraint(
            "length(trim(reviewer_display_name)) >= 2",
            name="ck_website_reviews_reviewer_nonempty",
        ),
        sa.CheckConstraint(
            "length(trim(organization_name_snapshot)) >= 2",
            name="ck_website_reviews_org_nonempty",
        ),
        sa.CheckConstraint(
            "status IN ('pending_approval','approved','rejected','archived','removed')",
            name="ck_website_reviews_status",
        ),
    )
    op.create_index("ix_website_reviews_organization_id", "website_reviews", ["organization_id"])
    op.create_index("ix_website_reviews_user_id", "website_reviews", ["user_id"])
    op.create_index(
        "ix_website_reviews_public_feed",
        "website_reviews",
        ["status", "service_category", "published_at"],
    )
    op.create_index(
        "uq_website_reviews_active_org_user_service",
        "website_reviews",
        ["organization_id", "user_id", "service_category"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending_approval', 'approved')"),
        sqlite_where=sa.text("status IN ('pending_approval', 'approved')"),
    )

    op.create_table(
        "website_review_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "review_id",
            sa.Integer(),
            sa.ForeignKey("website_reviews.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reporter_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reporter_fingerprint", sa.String(64), nullable=False),
        sa.Column("reason", sa.String(40), nullable=False),
        sa.Column("details", sa.String(300), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column(
            "resolved_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_reason", sa.String(500), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "reason IN ('inaccurate_claim','personal_info','abusive_content','spam_duplicate','other')",
            name="ck_website_review_reports_reason",
        ),
        sa.CheckConstraint(
            "status IN ('open','dismissed','resolved')",
            name="ck_website_review_reports_status",
        ),
    )
    op.create_index("ix_website_review_reports_review_id", "website_review_reports", ["review_id"])
    op.create_index(
        "ix_website_review_reports_reporter_user_id",
        "website_review_reports",
        ["reporter_user_id"],
    )
    op.create_index(
        "ix_website_review_reports_review_status",
        "website_review_reports",
        ["review_id", "status"],
    )
    op.create_index(
        "uq_website_review_reports_open_fingerprint",
        "website_review_reports",
        ["review_id", "reporter_fingerprint"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
        sqlite_where=sa.text("status = 'open'"),
    )

    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # Privilege-checked SECURITY DEFINER helpers mirroring platform_role + overrides
    op.execute("""
        CREATE OR REPLACE FUNCTION public.onecore_can_read_website_reviews()
        RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT EXISTS (
                SELECT 1
                FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true
                  AND (
                      u.platform_role IN ('root_superadmin', 'platform_admin', 'cms_admin')
                      OR EXISTS (
                          SELECT 1
                          FROM public.platform_permission_overrides ppo
                          WHERE ppo.user_id = u.id
                            AND ppo.permission = 'notices.read'
                            AND ppo.effect = 'grant'
                      )
                  )
                  AND NOT EXISTS (
                      SELECT 1
                      FROM public.platform_permission_overrides ppo_rev
                      WHERE ppo_rev.user_id = u.id
                        AND ppo_rev.permission = 'notices.read'
                        AND ppo_rev.effect = 'revoke'
                        AND u.platform_role <> 'root_superadmin'
                  )
            )
        $$
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION public.onecore_can_moderate_website_reviews()
        RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT EXISTS (
                SELECT 1
                FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true
                  AND (
                      u.platform_role IN ('root_superadmin', 'platform_admin', 'cms_admin')
                      OR EXISTS (
                          SELECT 1
                          FROM public.platform_permission_overrides ppo
                          WHERE ppo.user_id = u.id
                            AND ppo.permission = 'notices.publish'
                            AND ppo.effect = 'grant'
                      )
                  )
                  AND NOT EXISTS (
                      SELECT 1
                      FROM public.platform_permission_overrides ppo_rev
                      WHERE ppo_rev.user_id = u.id
                        AND ppo_rev.permission = 'notices.publish'
                        AND ppo_rev.effect = 'revoke'
                        AND u.platform_role <> 'root_superadmin'
                  )
            )
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.onecore_can_read_website_reviews() FROM PUBLIC")
    op.execute("REVOKE ALL ON FUNCTION public.onecore_can_moderate_website_reviews() FROM PUBLIC")

    op.execute("REVOKE ALL ON TABLE public.website_reviews FROM PUBLIC")
    op.execute("REVOKE ALL ON TABLE public.website_review_reports FROM PUBLIC")

    op.execute("ALTER TABLE public.website_reviews ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.website_reviews FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.website_review_reports ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.website_review_reports FORCE ROW LEVEL SECURITY")

    op.execute("""
        CREATE POLICY website_reviews_select
        ON public.website_reviews
        FOR SELECT
        USING (
            status = 'approved'
            OR user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            OR (
                organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                AND EXISTS (
                    SELECT 1 FROM public.memberships m
                    WHERE m.organization_id = website_reviews.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
            )
            OR public.onecore_can_read_website_reviews()
        )
    """)
    op.execute("""
        CREATE POLICY website_reviews_insert
        ON public.website_reviews
        FOR INSERT
        WITH CHECK (
            status = 'pending_approval'
            AND reviewed_by_user_id IS NULL
            AND published_at IS NULL
            AND user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            AND EXISTS (
                SELECT 1
                FROM public.memberships m
                JOIN public.organizations o ON o.id = m.organization_id
                WHERE m.organization_id = website_reviews.organization_id
                  AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND m.is_active = true
                  AND o.is_active = true
            )
        )
    """)
    op.execute("""
        CREATE POLICY website_reviews_update
        ON public.website_reviews
        FOR UPDATE
        USING (public.onecore_can_moderate_website_reviews())
        WITH CHECK (public.onecore_can_moderate_website_reviews())
    """)

    op.execute("""
        CREATE POLICY website_review_reports_select
        ON public.website_review_reports
        FOR SELECT
        USING (
            public.onecore_can_read_website_reviews()
            OR reporter_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            OR reporter_fingerprint = NULLIF(current_setting('app.review_reporter_fingerprint', true), '')
        )
    """)
    op.execute("""
        CREATE POLICY website_review_reports_insert
        ON public.website_review_reports
        FOR INSERT
        WITH CHECK (
            status = 'open'
            AND resolved_by_user_id IS NULL
            AND resolved_at IS NULL
            AND reporter_fingerprint = NULLIF(current_setting('app.review_reporter_fingerprint', true), '')
            AND (
                reporter_user_id IS NULL
                OR reporter_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            )
            AND EXISTS (
                SELECT 1 FROM public.website_reviews r
                WHERE r.id = website_review_reports.review_id
                  AND r.status = 'approved'
            )
        )
    """)
    op.execute("""
        CREATE POLICY website_review_reports_update
        ON public.website_review_reports
        FOR UPDATE
        USING (public.onecore_can_moderate_website_reviews())
        WITH CHECK (public.onecore_can_moderate_website_reviews())
    """)

    # Allow website review moderation (including cms_admin) and public reporting
    # audit events without relaxing existing audit_events protections.
    op.execute("""
        CREATE POLICY audit_event_website_review_moderator_insert
        ON public.audit_events
        FOR INSERT
        WITH CHECK (
            action LIKE 'public_site.review.%'
            AND resource_type = 'website_review'
            AND actor_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            AND public.onecore_can_moderate_website_reviews()
            AND EXISTS (
                SELECT 1 FROM public.website_reviews r
                WHERE r.id::text = audit_events.resource_id
                  AND r.organization_id IS NOT DISTINCT FROM audit_events.organization_id
            )
        )
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION public.onecore_insert_website_review_report_audit(
            p_review_id integer,
            p_report_id integer,
            p_reporter_fingerprint text,
            p_actor_user_id integer,
            p_detail text
        )
        RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            v_org_id integer;
        BEGIN
            SELECT r.organization_id INTO v_org_id
            FROM public.website_reviews r
            JOIN public.website_review_reports rep ON rep.review_id = r.id
            WHERE r.id = p_review_id
              AND r.status = 'approved'
              AND rep.id = p_report_id
              AND rep.reporter_fingerprint = p_reporter_fingerprint
              AND rep.reporter_user_id IS NOT DISTINCT FROM p_actor_user_id;

            IF v_org_id IS NULL THEN
                RAISE EXCEPTION 'Website review report audit authorization failed'
                    USING ERRCODE = '42501';
            END IF;

            INSERT INTO public.audit_events (
                organization_id, actor_user_id, action, resource_type,
                resource_id, detail, created_at
            ) VALUES (
                v_org_id, p_actor_user_id, 'public_site.review.reported', 'website_review',
                p_review_id::text, COALESCE(p_detail, ''), now()
            );
        END;
        $$;
    """)
    op.execute("""
        ALTER FUNCTION public.onecore_insert_website_review_report_audit(integer, integer, text, integer, text)
        OWNER TO postgres
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION public.onecore_insert_website_review_report_audit(integer, integer, text, integer, text)
        FROM PUBLIC
    """)

    role_exists = bind.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api')")
    ).scalar_one()
    if role_exists:
        op.execute("GRANT EXECUTE ON FUNCTION public.onecore_can_read_website_reviews() TO onecore_api")
        op.execute("GRANT EXECUTE ON FUNCTION public.onecore_can_moderate_website_reviews() TO onecore_api")
        op.execute("GRANT EXECUTE ON FUNCTION public.onecore_insert_website_review_report_audit(integer, integer, text, integer, text) TO onecore_api")
        op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE public.website_reviews TO onecore_api")
        op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE public.website_review_reports TO onecore_api")
        _grant_sequence(bind, "website_reviews")
        _grant_sequence(bind, "website_review_reports")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS audit_event_website_review_moderator_insert ON public.audit_events")
        op.execute("DROP FUNCTION IF EXISTS public.onecore_insert_website_review_report_audit(integer, integer, text, integer, text)")
        for policy in (
            "website_review_reports_update",
            "website_review_reports_insert",
            "website_review_reports_select",
        ):
            op.execute(f"DROP POLICY IF EXISTS {policy} ON public.website_review_reports")
        for policy in (
            "website_reviews_update",
            "website_reviews_insert",
            "website_reviews_select",
        ):
            op.execute(f"DROP POLICY IF EXISTS {policy} ON public.website_reviews")
        op.execute("ALTER TABLE public.website_review_reports NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.website_review_reports DISABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.website_reviews NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.website_reviews DISABLE ROW LEVEL SECURITY")

        role_exists = bind.execute(
            sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api')")
        ).scalar_one()
        if role_exists:
            op.execute("REVOKE ALL ON TABLE public.website_review_reports FROM onecore_api")
            op.execute("REVOKE ALL ON TABLE public.website_reviews FROM onecore_api")
            op.execute("REVOKE ALL ON FUNCTION public.onecore_can_moderate_website_reviews() FROM onecore_api")
            op.execute("REVOKE ALL ON FUNCTION public.onecore_can_read_website_reviews() FROM onecore_api")

        op.execute("DROP FUNCTION IF EXISTS public.onecore_can_moderate_website_reviews()")
        op.execute("DROP FUNCTION IF EXISTS public.onecore_can_read_website_reviews()")

    op.drop_index("uq_website_review_reports_open_fingerprint", table_name="website_review_reports")
    op.drop_index("ix_website_review_reports_review_status", table_name="website_review_reports")
    op.drop_index("ix_website_review_reports_reporter_user_id", table_name="website_review_reports")
    op.drop_index("ix_website_review_reports_review_id", table_name="website_review_reports")
    op.drop_table("website_review_reports")

    op.drop_index("uq_website_reviews_active_org_user_service", table_name="website_reviews")
    op.drop_index("ix_website_reviews_public_feed", table_name="website_reviews")
    op.drop_index("ix_website_reviews_user_id", table_name="website_reviews")
    op.drop_index("ix_website_reviews_organization_id", table_name="website_reviews")
    op.drop_table("website_reviews")
