"""Unit, security, and live PostgreSQL 17 RLS tests for public website reviews."""
from datetime import datetime, timedelta, timezone
import json
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api import website_reviews as reviews_api
from app.core.database import Base, engine as app_engine
from app.core.identity_models import PlatformPermissionOverride
from app.core.models import (
    AuditEvent,
    CustomDomain,
    Membership,
    Organization,
    Record,
    SupportTicket,
    User,
)
from app.core.platform_catalog_models import PlatformModule, PlatformProduct, TenantEntitlement
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.platform_security import LoginRateLimiter
from app.core.security import current_user, set_verified_organization_context, set_verified_user_context
from app.core.website_review_models import WebsiteReview, WebsiteReviewReport


def _sqlite_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[
            User.__table__,
            Organization.__table__,
            Membership.__table__,
            Record.__table__,
            CustomDomain.__table__,
            SupportTicket.__table__,
            SubscriptionPlan.__table__,
            OrganizationSubscription.__table__,
            PlatformProduct.__table__,
            PlatformModule.__table__,
            TenantEntitlement.__table__,
            PlatformPermissionOverride.__table__,
            AuditEvent.__table__,
            WebsiteReview.__table__,
            WebsiteReviewReport.__table__,
        ],
    )
    return engine


def _build_test_app(db: Session, active_user_box: dict):
    app = FastAPI()
    app.state.public_write_rate_limiter = LoginRateLimiter(max_attempts=50, window_seconds=300)
    app.include_router(reviews_api.router)
    app.dependency_overrides[reviews_api.get_db] = lambda: db
    app.dependency_overrides[current_user] = lambda: active_user_box["value"]
    return app


def _seed_org_with_subscription(
    db: Session,
    *,
    user_email: str = "customer@example.test",
    org_name: str = "Greenhill Academy",
    industry: str = "school",
    modules: list[str] | None = None,
    with_subscription: bool = True,
):
    user = User(email=user_email, full_name="Bursar", password_hash="unused", platform_role="customer")
    org = Organization(name=org_name, slug=f"org-{uuid.uuid4().hex[:8]}", industry=industry)
    db.add_all([user, org])
    db.flush()
    membership = Membership(user_id=user.id, organization_id=org.id, role="org_admin", branch_scope="*")
    db.add(membership)
    if with_subscription:
        plan = SubscriptionPlan(
            code=f"plan-{uuid.uuid4().hex[:8]}",
            name="Education Plan",
            amount=1500,
            currency="KES",
            interval="monthly",
            entitlements={"modules": modules if modules is not None else ["school", "finance"]},
            is_active=True,
        )
        db.add(plan)
        db.flush()
        sub = OrganizationSubscription(
            organization_id=org.id,
            plan_id=plan.id,
            status="active",
            amount=1500,
            currency="KES",
            billing_interval="monthly",
            starts_at=datetime.now(timezone.utc) - timedelta(days=5),
            ends_at=datetime.now(timezone.utc) + timedelta(days=25),
            created_by=user.id,
        )
        db.add(sub)
    db.commit()
    return user, org


def test_review_submission_verification_moderation_edit_and_public_projection():
    engine = _sqlite_db()
    with Session(engine) as db:
        customer, org = _seed_org_with_subscription(db, modules=["school", "finance"])
        cms_admin = User(email="cms@example.test", full_name="CMS Moderator", password_hash="unused", platform_role="cms_admin")
        denied_admin = User(email="support@example.test", full_name="Support Admin", password_hash="unused", platform_role="support_admin")
        outsider = User(email="outsider@example.test", full_name="Outsider", password_hash="unused", platform_role="customer")
        shell_user, shell_org = _seed_org_with_subscription(
            db, user_email="shell@example.test", org_name="No Service Org", with_subscription=False
        )
        db.add_all([cms_admin, denied_admin, outsider])
        db.commit()

        active_user = {"value": shell_user}
        app = _build_test_app(db, active_user)
        client = TestClient(app)
        try:
            # Organization without any subscription/entitlement/engagement is blocked (403)
            no_service = client.post(
                "/api/v1/public-site/reviews",
                json={
                    "organization_id": shell_org.id,
                    "organization_name": shell_org.name,
                    "reviewer_display_name": "Shell Rep",
                    "service_category": "school_management",
                    "rating": 5,
                    "feedback": "Trying to review without any active OneCore service relationship.",
                },
            )
            assert no_service.status_code == 403

            # Cross-org IDOR rejected (403)
            active_user["value"] = outsider
            idor = client.post(
                "/api/v1/public-site/reviews",
                json={
                    "organization_id": org.id,
                    "organization_name": org.name,
                    "reviewer_display_name": "Fake Member",
                    "service_category": "school_management",
                    "rating": 5,
                    "feedback": "Trying to review another organization without membership.",
                },
            )
            assert idor.status_code == 403

            # Valid verified submission -> pending_approval + verified=True
            active_user["value"] = customer
            created = client.post(
                "/api/v1/public-site/reviews",
                json={
                    "organization_id": org.id,
                    "organization_name": "Spoofed Name Ignored",
                    "reviewer_display_name": "School Bursar",
                    "service_category": "school_management",
                    "rating": 5,
                    "feedback": "Streamlined fee billing, parent statements and term reconciliation.",
                },
            )
            assert created.status_code == 201
            body = created.json()
            assert body["status"] == "pending_approval"
            assert body["verified"] is True
            review_id = body["id"]

            # Public feed hides pending_approval reviews
            assert client.get("/api/v1/public-site/reviews").json() == {
                "items": [],
                "total": 0,
                "has_more": False,
            }

            # Duplicate active review rejected (409)
            duplicate = client.post(
                "/api/v1/public-site/reviews",
                json={
                    "organization_id": org.id,
                    "organization_name": org.name,
                    "reviewer_display_name": "School Bursar",
                    "service_category": "school_management",
                    "rating": 4,
                    "feedback": "Submitting a duplicate review for the same service category.",
                },
            )
            assert duplicate.status_code == 409

            # Active customer reviewing unrelated service gets honest verified=False
            unverified_cat = client.post(
                "/api/v1/public-site/reviews",
                json={
                    "organization_id": org.id,
                    "organization_name": org.name,
                    "reviewer_display_name": "School Bursar",
                    "service_category": "website_design_development",
                    "rating": 4,
                    "feedback": "Custom consultancy review without an active website module.",
                },
            )
            assert unverified_cat.status_code == 201
            assert unverified_cat.json()["verified"] is False

            # Unauthorized role blocked from admin review endpoints (403)
            active_user["value"] = denied_admin
            assert client.get("/api/v1/admin/public-site/reviews").status_code == 403
            assert (
                client.post(
                    f"/api/v1/admin/public-site/reviews/{review_id}/moderate",
                    json={"action": "approve", "reason": "Unauthorized approval attempt"},
                ).status_code
                == 403
            )

            # CMS moderator edits with mandatory reason + audit diff, then approves
            active_user["value"] = cms_admin
            edited = client.patch(
                f"/api/v1/admin/public-site/reviews/{review_id}",
                json={
                    "reviewer_name": "School Finance Office",
                    "reason": "Standardized institutional attribution",
                },
            )
            assert edited.status_code == 200
            assert edited.json()["reviewer_name"] == "School Finance Office"
            assert edited.json()["organization_name"] == "Greenhill Academy"
            assert len(edited.json()["approval_history"]) == 1
            assert edited.json()["approval_history"][0]["decision"] == "edited"

            approved = client.post(
                f"/api/v1/admin/public-site/reviews/{review_id}/moderate",
                json={"action": "approve", "reason": "Verified customer entitlement"},
            )
            assert approved.status_code == 200
            assert approved.json()["status"] == "approved"
            assert len(approved.json()["approval_history"]) == 2

            # Public feed shows only approved review with zero PII or moderation internals
            public_feed = client.get("/api/v1/public-site/reviews?category=school_management").json()
            assert public_feed["total"] == 1
            assert public_feed["has_more"] is False
            pub_item = public_feed["items"][0]
            assert pub_item["reviewer_name"] == "School Finance Office"
            assert pub_item["organization_name"] == "Greenhill Academy"
            assert pub_item["verified"] is True
            assert pub_item["verification_label"] == "Verified Customer"
            for secret_key in ("user_id", "organization_id", "moderation_history", "approval_history", "email"):
                assert secret_key not in pub_item

            # Public report & duplicate report prevention & clear reports
            rep1 = client.post(
                f"/api/v1/public-site/reviews/{review_id}/report",
                json={"reason": "inaccurate_claim", "details": "Needs clarification"},
            )
            assert rep1.status_code == 200
            assert rep1.json()["reported"] is True
            rep_dup = client.post(
                f"/api/v1/public-site/reviews/{review_id}/report",
                json={"reason": "inaccurate_claim", "details": "Repeat report"},
            )
            assert rep_dup.status_code == 409

            reported_queue = client.get("/api/v1/admin/public-site/reviews?status=reported").json()
            assert len(reported_queue) == 1
            assert reported_queue[0]["report_count"] == 1
            assert "reporter_fingerprint" not in json.dumps(reported_queue[0])

            dismissed = client.post(
                f"/api/v1/admin/public-site/reviews/{review_id}/moderate",
                json={"action": "dismiss_reports", "reason": "Verified against customer invoice"},
            )
            assert dismissed.status_code == 200
            assert dismissed.json()["report_count"] == 0

            # Reject -> Restore -> Remove lifecycle
            rejected = client.post(
                f"/api/v1/admin/public-site/reviews/{review_id}/moderate",
                json={"action": "reject", "reason": "Temporary hold for re-verification"},
            )
            assert rejected.status_code == 200
            assert rejected.json()["status"] == "rejected"
            assert client.get("/api/v1/public-site/reviews").json()["total"] == 0

            restored = client.post(
                f"/api/v1/admin/public-site/reviews/{review_id}/moderate",
                json={"action": "restore", "reason": "Re-submitted for approval queue"},
            )
            assert restored.status_code == 200
            assert restored.json()["status"] == "pending_approval"

            removed = client.post(
                f"/api/v1/admin/public-site/reviews/{review_id}/moderate",
                json={"action": "remove", "reason": "Withdrawn at organization request"},
            )
            assert removed.status_code == 200
            assert removed.json()["status"] == "removed"

            # Audit events recorded for full lifecycle
            actions = [
                ev.action
                for ev in db.query(AuditEvent)
                .filter_by(resource_type="website_review", resource_id=str(review_id))
                .order_by(AuditEvent.id.asc())
                .all()
            ]
            assert actions == [
                "public_site.review.submitted",
                "public_site.review.edited",
                "public_site.review.approved",
                "public_site.review.reported",
                "public_site.review.reports_dismissed",
                "public_site.review.rejected",
                "public_site.review.restored",
                "public_site.review.removed",
            ]
        finally:
            app.dependency_overrides.clear()
            client.close()
    engine.dispose()


def test_review_xss_pii_input_validation_and_rate_limiting():
    engine = _sqlite_db()
    with Session(engine) as db:
        customer, org = _seed_org_with_subscription(db, modules=["finance"])
        active_user = {"value": customer}
        app = _build_test_app(db, active_user)
        client = TestClient(app)
        try:
            # XSS / script rejection
            xss = client.post(
                "/api/v1/public-site/reviews",
                json={
                    "organization_id": org.id,
                    "organization_name": org.name,
                    "reviewer_display_name": "Finance Director",
                    "service_category": "erp_implementations",
                    "rating": 5,
                    "feedback": "<script>alert('xss')</script> Great ERP rollout across branches.",
                },
            )
            assert xss.status_code == 422

            # Email in public reviewer display name rejected
            email_pii = client.post(
                "/api/v1/public-site/reviews",
                json={
                    "organization_id": org.id,
                    "organization_name": org.name,
                    "reviewer_display_name": "jane.doe@greenhill.ac.ke",
                    "service_category": "erp_implementations",
                    "rating": 5,
                    "feedback": "Reliable accounting and procurement controls across branches.",
                },
            )
            assert email_pii.status_code == 422

            # Invalid category rejected
            bad_cat = client.post(
                "/api/v1/public-site/reviews",
                json={
                    "organization_id": org.id,
                    "organization_name": org.name,
                    "reviewer_display_name": "Finance Director",
                    "service_category": "developers",
                    "rating": 5,
                    "feedback": "Trying an unsupported legacy category name.",
                },
            )
            assert bad_cat.status_code == 422

            # Rate limiting enforced (429)
            app.state.public_write_rate_limiter = LoginRateLimiter(max_attempts=1, window_seconds=300)
            ok = client.post(
                "/api/v1/public-site/reviews",
                json={
                    "organization_id": org.id,
                    "organization_name": org.name,
                    "reviewer_display_name": "Finance Director",
                    "service_category": "erp_implementations",
                    "rating": 5,
                    "feedback": "Reliable accounting and procurement controls across branches.",
                },
            )
            assert ok.status_code == 201
            limited = client.post(
                "/api/v1/public-site/reviews",
                json={
                    "organization_id": org.id,
                    "organization_name": org.name,
                    "reviewer_display_name": "Finance Director",
                    "service_category": "corporate_software",
                    "rating": 5,
                    "feedback": "Second request hits rate limit window cleanly.",
                },
            )
            assert limited.status_code == 429
        finally:
            app.dependency_overrides.clear()
            client.close()
    engine.dispose()


@pytest.mark.skipif(app_engine.dialect.name != "postgresql", reason="Live PostgreSQL 17 RLS test")
def test_postgres_rls_and_onecore_api_role_boundaries_for_website_reviews():
    with Session(app_engine) as setup_db:
        suffix = uuid.uuid4().hex[:8]
        user = User(
            email=f"pg-reviewer-{suffix}@example.test",
            full_name="PG Reviewer",
            password_hash="unused",
            platform_role="customer",
        )
        outsider = User(
            email=f"pg-outsider-{suffix}@example.test",
            full_name="PG Outsider",
            password_hash="unused",
            platform_role="customer",
        )
        cms = User(
            email=f"pg-cms-{suffix}@example.test",
            full_name="PG CMS",
            password_hash="unused",
            platform_role="cms_admin",
        )
        org = Organization(name=f"PG Review Org {suffix}", slug=f"pg-rev-{suffix}", industry="school")
        setup_db.add_all([user, outsider, cms, org])
        setup_db.flush()
        setup_db.add(Membership(user_id=user.id, organization_id=org.id, role="org_admin", branch_scope="*"))
        pending = WebsiteReview(
            organization_id=org.id,
            user_id=user.id,
            service_category="school_management",
            reviewer_display_name="PG Bursar",
            organization_name_snapshot=org.name,
            rating=5,
            feedback="Pending approval review stored in PostgreSQL.",
            verified=True,
            verification_basis="Test verified",
            status="pending_approval",
            moderation_history=[],
        )
        approved = WebsiteReview(
            organization_id=org.id,
            user_id=outsider.id,
            service_category="erp_implementations",
            reviewer_display_name="PG ERP Lead",
            organization_name_snapshot=org.name,
            rating=5,
            feedback="Approved public review visible through RLS.",
            verified=True,
            verification_basis="Test verified",
            status="approved",
            moderation_history=[],
            reviewed_by_user_id=cms.id,
            reviewed_at=datetime.now(timezone.utc),
            published_at=datetime.now(timezone.utc),
        )
        setup_db.add_all([pending, approved])
        setup_db.commit()
        user_id, outsider_id, cms_id, org_id = user.id, outsider.id, cms.id, org.id
        pending_id, approved_id = pending.id, approved.id

    try:
        # 1. Verify catalog, grants and non-superuser privileges
        with app_engine.connect() as conn:
            for grantee in ("anon", "authenticated"):
                assert conn.execute(
                    text("SELECT has_table_privilege(:r, 'public.website_reviews', 'SELECT')"),
                    {"r": grantee},
                ).scalar_one() is False
                assert conn.execute(
                    text("SELECT has_table_privilege(:r, 'public.website_review_reports', 'SELECT')"),
                    {"r": grantee},
                ).scalar_one() is False
                assert conn.execute(
                    text("SELECT has_function_privilege(:r, 'public.onecore_can_moderate_website_reviews()', 'EXECUTE')"),
                    {"r": grantee},
                ).scalar_one() is False

            assert conn.execute(
                text("SELECT has_table_privilege('onecore_api', 'public.website_reviews', 'DELETE')")
            ).scalar_one() is False

        # 2. Enforce FORCED RLS under onecore_api NOBYPASSRLS
        with Session(app_engine) as api_db:
            api_db.execute(text("SET LOCAL ROLE onecore_api"))
            # Anonymous caller sees only approved, NOT pending
            visible_ids = set(
                api_db.execute(
                    text("SELECT id FROM public.website_reviews WHERE id IN (:a, :b)"),
                    {"a": pending_id, "b": approved_id},
                ).scalars().all()
            )
            assert approved_id in visible_ids
            assert pending_id not in visible_ids

            # Non-moderator cannot update review row under RLS
            updated = api_db.execute(
                text("UPDATE public.website_reviews SET status = 'approved' WHERE id = :pid"),
                {"pid": pending_id},
            ).rowcount
            assert updated == 0

            # Spoofing pre-approved review on INSERT is blocked by WITH CHECK policy
            with pytest.raises(ProgrammingError):
                api_db.execute(
                    text(
                        "INSERT INTO public.website_reviews "
                        "(organization_id, user_id, service_category, reviewer_display_name, "
                        "organization_name_snapshot, rating, feedback, status, moderation_history) "
                        "VALUES (:org_id, :uid, 'erp_implementations', 'Spoofed', 'Org', 5, "
                        "'Bypassing moderation approval check!', 'approved', '[]'::json)"
                    ),
                    {"org_id": org_id, "uid": user_id},
                )
            api_db.rollback()

            # Anonymous visitor reporting an approved review succeeds cleanly via app.review_reporter_fingerprint + audit writer
            api_db.execute(text("SET LOCAL ROLE onecore_api"))
            fp = "a" * 64
            api_db.execute(text("SELECT set_config('app.review_reporter_fingerprint', :fp, true)"), {"fp": fp})
            rep_id = api_db.execute(
                text(
                    "INSERT INTO public.website_review_reports "
                    "(review_id, reporter_user_id, reporter_fingerprint, reason, details, status) "
                    "VALUES (:rid, NULL, :fp, 'inaccurate_claim', 'PG RLS check', 'open') RETURNING id"
                ),
                {"rid": approved_id, "fp": fp},
            ).scalar_one()
            api_db.execute(
                text(
                    "SELECT public.onecore_insert_website_review_report_audit(:rid, :repid, :fp, NULL, 'pg-rls')"
                ),
                {"rid": approved_id, "repid": rep_id, "fp": fp},
            )
            api_db.commit()

        # 3. Verify another unprivileged session cannot read that report row, while cms_admin can moderate + audit
        with Session(app_engine) as mod_db:
            mod_db.execute(text("SET LOCAL ROLE onecore_api"))
            mod_db.execute(text("SELECT set_config('app.user_id', :uid, true)"), {"uid": str(outsider_id)})
            assert mod_db.execute(
                text("SELECT count(*) FROM public.website_review_reports WHERE review_id = :rid"),
                {"rid": approved_id},
            ).scalar_one() == 0

            mod_db.execute(text("SELECT set_config('app.user_id', :uid, true)"), {"uid": str(cms_id)})
            assert mod_db.execute(
                text("SELECT count(*) FROM public.website_review_reports WHERE review_id = :rid"),
                {"rid": approved_id},
            ).scalar_one() == 1
            mod_count = mod_db.execute(
                text("UPDATE public.website_reviews SET status = 'approved' WHERE id = :pid"),
                {"pid": pending_id},
            ).rowcount
            assert mod_count == 1
            mod_db.execute(
                text(
                    "INSERT INTO public.audit_events "
                    "(organization_id, actor_user_id, action, resource_type, resource_id, detail) "
                    "VALUES (:org_id, :uid, 'public_site.review.approved', 'website_review', :rid, 'PG cms_admin audit')"
                ),
                {"org_id": org_id, "uid": cms_id, "rid": str(pending_id)},
            )
            mod_db.commit()
    finally:
        with app_engine.begin() as cleanup_conn:
            cleanup_conn.execute(text("SET LOCAL app.audit_admin_delete = 'on'"))
            cleanup_conn.execute(
                text("DELETE FROM public.website_review_reports WHERE review_id IN (:a, :b)"),
                {"a": pending_id, "b": approved_id},
            )
            cleanup_conn.execute(
                text("DELETE FROM public.website_reviews WHERE id IN (:a, :b)"),
                {"a": pending_id, "b": approved_id},
            )
            cleanup_conn.execute(
                text("DELETE FROM public.audit_events WHERE resource_type = 'website_review' AND resource_id IN (:a, :b)"),
                {"a": str(pending_id), "b": str(approved_id)},
            )
            cleanup_conn.execute(text("DELETE FROM public.memberships WHERE organization_id = :oid"), {"oid": org_id})
            cleanup_conn.execute(text("DELETE FROM public.organizations WHERE id = :oid"), {"oid": org_id})
            cleanup_conn.execute(
                text("DELETE FROM public.users WHERE id IN (:u1, :u2, :u3)"),
                {"u1": user_id, "u2": outsider_id, "u3": cms_id},
            )
