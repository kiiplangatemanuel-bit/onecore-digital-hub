"""HTTP acceptance tests for company review and BOS category configuration.

All rows are created in disposable in-memory SQLite. No production database or
payment provider is contacted.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AuditEvent, EmailVerification, Organization, Record, User
from app.core.platform_catalog_models import PlatformGlobalConfig
from app.core.platform_commerce_models import (
    OrganizationRegistrationOrder,
    OrganizationSubscription,
    SubscriptionPlan,
)
from app.core.security import current_user
from app.api import platform_admin


def _client_and_db(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = Session(engine)
    app = FastAPI()
    app.include_router(platform_admin.router)
    app.dependency_overrides[platform_admin.get_db] = lambda: db
    app.dependency_overrides[current_user] = lambda: actor["user"]
    actor = {"user": None}
    return engine, db, TestClient(app), actor


def _base_company(db, suffix, *, email_verified=False, paid=False):
    root = User(email=f"root-{suffix}@example.test", full_name="Root", password_hash="unused",
                platform_role="root_superadmin")
    owner = User(email=f"owner-{suffix}@example.test", full_name="Owner", password_hash="unused",
                 is_active=False)
    db.add_all([root, owner])
    db.flush()
    organization = Organization(name=f"Company {suffix}", slug=f"company-{suffix}",
                                owner_user_id=owner.id, is_active=False)
    db.add(organization)
    db.flush()
    plan = SubscriptionPlan(code=f"plan-{suffix}", name="Test plan", amount=Decimal("1000"),
                            currency="KES", interval="monthly", entitlements={}, is_active=True)
    db.add(plan)
    db.flush()
    subscription = OrganizationSubscription(
        organization_id=organization.id, plan_id=plan.id, status="pending_payment",
        amount=Decimal("1000"), currency="KES", billing_interval="monthly", created_by=owner.id,
    )
    db.add(subscription)
    db.flush()
    order = OrganizationRegistrationOrder(
        organization_id=organization.id, user_id=owner.id, subscription_id=subscription.id,
        module_keys=["finance"], billing_interval="monthly", amount=Decimal("1000"),
        currency="KES", pricing_snapshot={
            "package_code": "starter", "package_version": 2,
            "solution_categories": ["finance-accounting"],
            "category_prices": {"finance-accounting": {"version": 3, "monthly_amount": "1000"}},
        }, payment_token_hash=f"payment-{suffix}".ljust(64, "x"),
        merchant_request_id=f"merchant-{suffix}", payment_status="paid" if paid else "pending",
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
    )
    db.add(order)
    if email_verified:
        db.add(EmailVerification(
            user_id=owner.id, token_hash=f"email-{suffix}".ljust(64, "x"),
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            consumed_at=datetime.now(timezone.utc),
        ))
    db.add(Record(
        organization_id=organization.id, module_key="customer-admin",
        record_type="company_verification", branch_id=None, created_by=owner.id,
        data={"registration_number": f"REG-{suffix}", "country": "KE",
              "status": "pending_review", "submitted_at": datetime.now(timezone.utc).isoformat()},
    ))
    db.commit()
    return root, owner, organization, order


def test_company_verification_approval_and_rejection_are_http_audited():
    engine, db, client, actor = _client_and_db(None)
    try:
        root, _owner, org, _order = _base_company(db, "reject")
        actor["user"] = root
        listed = client.get("/api/v1/admin/platform/company-verifications")
        assert listed.status_code == 200
        application = listed.json()[0]
        assert application["organization_id"] == org.id
        assert application["owner_email"] == "owner-reject@example.test"
        assert application["email_verified"] is False
        assert application["payment_status"] == "pending"
        assert application["activation_ready"] is False
        assert application["activation_gates"] == {
            "company_review": False, "email_verification": False, "provider_payment": False,
        }
        assert application["package_snapshot"]["package_version"] == 2
        registrations = client.get("/api/v1/admin/platform/registrations")
        assert registrations.status_code == 200
        registration = registrations.json()[0]
        assert registration["registration_order_id"] > 0
        assert registration["registration_status"] == "payment_pending"
        assert registration["company_verification_status"] == "pending_review"
        pending_review = client.get("/api/v1/admin/platform/registrations?status=pending_review")
        assert pending_review.status_code == 200
        assert pending_review.json()[0]["organization_id"] == org.id
        assert registration["activation_gates"]["provider_payment"] is False
        assert registration["package_snapshot"]["package_version"] == 2
        subscription_rows = client.get("/api/v1/admin/platform/subscriptions")
        assert subscription_rows.status_code == 200
        contract = subscription_rows.json()[0]
        assert contract["organization_id"] == org.id
        assert contract["amount"] == "1000.00"
        assert contract["currency"] == "KES"
        assert contract["billing_interval"] == "monthly"
        assert contract["commercial_snapshot"] == {}

        response = client.post(
            f"/api/v1/admin/platform/organizations/{org.id}/company-verification",
            json={"decision": "rejected", "reason": "Registration evidence is inconsistent"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "rejected"
        assert response.json()["organization_activated"] is False
        stored = db.query(Record).filter_by(
            organization_id=org.id, record_type="company_verification"
        ).one()
        assert stored.data["status"] == "rejected"
        event = db.query(AuditEvent).filter_by(
            action="platform.company_verification_rejected", organization_id=org.id
        ).one()
        assert event.actor_user_id == root.id
        assert "Registration evidence is inconsistent" in event.detail
        assert db.get(Organization, org.id).is_active is False
        assert db.get(User, _owner.id).is_active is False
    finally:
        client.close()
        db.close()
        engine.dispose()


@pytest.mark.parametrize("email_verified,paid", [(False, True), (True, False), (False, False)])
def test_company_approval_alone_never_activates_unverified_or_unpaid_company(email_verified, paid):
    suffix = f"blocked-{int(email_verified)}-{int(paid)}"
    engine, db, client, actor = _client_and_db(None)
    try:
        root, owner, org, _order = _base_company(
            db, suffix, email_verified=email_verified, paid=paid
        )
        actor["user"] = root
        response = client.post(
            f"/api/v1/admin/platform/organizations/{org.id}/company-verification",
            json={"decision": "verified", "reason": "Documents reviewed and accepted"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "verified"
        assert response.json()["organization_activated"] is False
        assert db.get(Organization, org.id).is_active is False
        assert db.get(User, owner.id).is_active is False
        event = db.query(AuditEvent).filter_by(
            action="platform.company_verification_verified", organization_id=org.id
        ).one()
        assert "organization_activated=False" in event.detail
    finally:
        client.close()
        db.close()
        engine.dispose()


def test_company_activates_only_when_review_email_and_provider_payment_are_complete():
    engine, db, client, actor = _client_and_db(None)
    try:
        root, owner, org, order = _base_company(
            db, "ready", email_verified=True, paid=True
        )
        actor["user"] = root
        registration = client.get("/api/v1/admin/platform/registrations").json()[0]
        assert registration["registration_status"] == "pending_review"
        assert registration["activation_gates"] == {
            "company_review": False, "email_verification": True, "provider_payment": True,
        }
        application = client.get("/api/v1/admin/platform/company-verifications").json()[0]
        assert application["activation_ready"] is False
        assert application["activation_gates"] == {
            "company_review": False, "email_verification": True, "provider_payment": True,
        }
        response = client.post(
            f"/api/v1/admin/platform/organizations/{org.id}/company-verification",
            json={"decision": "verified", "reason": "All onboarding checks passed"},
        )
        assert response.status_code == 200
        assert response.json()["organization_activated"] is True
        assert db.get(Organization, org.id).is_active is True
        assert db.get(User, owner.id).is_active is True
        assert db.get(OrganizationRegistrationOrder, order.id).payment_status == "paid"
        event = db.query(AuditEvent).filter_by(
            action="platform.company_verification_verified", organization_id=org.id
        ).one()
        assert event.actor_user_id == root.id
        assert "organization_activated=True" in event.detail
        audit_api = client.get("/api/v1/admin/platform/audit", params={"q": "company_verification"})
        assert audit_api.status_code == 200
        assert any(item["resource_id"] == event.resource_id for item in audit_api.json())
    finally:
        client.close()
        db.close()
        engine.dispose()


def test_superadmin_category_pricing_and_settings_use_versioned_http_api_and_permissions():
    engine, db, client, actor = _client_and_db(None)
    try:
        root = User(email="root-config@example.test", full_name="Root", password_hash="unused",
                    platform_role="root_superadmin")
        denied = User(email="recruitment-config@example.test", full_name="Recruitment",
                      password_hash="unused", platform_role="recruitment_admin")
        db.add_all([root, denied])
        db.commit()
        actor["user"] = root

        pricing = {
            "finance-accounting": {
                "enabled": True, "monthly_amount": "3200",
                "annual_amount": "32000", "currency": "KES",
            }
        }
        settings = {
            "finance-accounting": {
                "enabled": True, "starter_included": False, "enterprise_included": True,
            },
            "inventory-supply-chain": {
                "enabled": False, "starter_included": False, "enterprise_included": False,
            },
        }
        price_response = client.put(
            "/api/v1/admin/platform/global-config/solution_category_pricing",
            json={"value": pricing, "reason": "BOS category pricing acceptance test"},
        )
        settings_response = client.put(
            "/api/v1/admin/platform/global-config/solution_category_settings",
            json={"value": settings, "reason": "BOS category availability acceptance test"},
        )
        assert price_response.status_code == 200
        assert settings_response.status_code == 200
        assert price_response.json()["version"] == 1
        assert settings_response.json()["version"] == 1

        current = client.get("/api/v1/admin/platform/global-config")
        assert current.status_code == 200
        values = {item["config_key"]: item for item in current.json()}
        assert values["solution_category_pricing"]["value"] == pricing
        assert values["solution_category_settings"]["value"] == settings
        history = client.get(
            "/api/v1/admin/platform/global-config/solution_category_pricing/history"
        )
        assert history.status_code == 200
        assert history.json()[0]["is_current"] is True

        events = db.query(AuditEvent).filter(
            AuditEvent.action == "platform.global_config_version_created"
        ).all()
        assert len(events) == 2
        assert {event.actor_user_id for event in events} == {root.id}

        actor["user"] = denied
        denied_write = client.put(
            "/api/v1/admin/platform/global-config/solution_category_pricing",
            json={"value": pricing, "reason": "Should be denied"},
        )
        denied_read = client.get("/api/v1/admin/platform/global-config")
        assert denied_write.status_code == 403
        assert denied_read.status_code == 403
        assert db.query(PlatformGlobalConfig).filter_by(
            config_key="solution_category_pricing"
        ).count() == 1
        assert db.query(AuditEvent).filter(
            AuditEvent.action == "platform.global_config_version_created"
        ).count() == 2
    finally:
        client.close()
        db.close()
        engine.dispose()


def test_registration_queue_requires_organization_management_permission():
    engine, db, client, actor = _client_and_db(None)
    try:
        recruiter = User(
            email="recruiter@example.test", full_name="Recruiter", password_hash="unused",
            platform_role="recruitment_admin",
        )
        db.add(recruiter)
        db.commit()
        actor["user"] = recruiter
        response = client.get("/api/v1/admin/platform/registrations")
        assert response.status_code == 403
    finally:
        client.close()
        db.close()
        engine.dispose()
