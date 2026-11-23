from datetime import datetime, timezone, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import Organization, User
from app.core.platform_commerce_models import (
    OrganizationRegistrationOrder, OrganizationSubscription, SubscriptionPlan,
)


def test_registration_identity_and_order_constraints_prevent_duplicate_provisioning():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, SubscriptionPlan.__table__,
        OrganizationSubscription.__table__, OrganizationRegistrationOrder.__table__,
    ])
    try:
        with Session(engine) as db:
            user = User(email="unique-owner@example.test", full_name="Owner", password_hash="test", is_active=False)
            db.add(user)
            db.flush()
            organization = Organization(
                name="Unique Tenant", slug="unique-tenant", owner_user_id=user.id,
                is_active=False,
            )
            db.add(organization)
            db.flush()
            plan = SubscriptionPlan(
                code="signup-test", name="Starter", amount=Decimal("100"),
                currency="KES", interval="monthly", entitlements={"modules":["finance"]},
                is_active=True,
            )
            db.add(plan)
            db.flush()
            subscription = OrganizationSubscription(
                organization_id=organization.id, plan_id=plan.id, status="pending_payment",
                amount=Decimal("100"), currency="KES", billing_interval="monthly",
                created_by=user.id,
            )
            db.add(subscription)
            db.flush()
            order = OrganizationRegistrationOrder(
                organization_id=organization.id, user_id=user.id, subscription_id=subscription.id,
                module_keys=["finance"], billing_interval="monthly", amount=Decimal("100"),
                currency="KES", pricing_snapshot={}, payment_token_hash="a"*64,
                payment_status="pending", expires_at=datetime.now(timezone.utc)+timedelta(hours=48),
            )
            db.add(order)
            db.commit()

            db.add(User(email="unique-owner@example.test", full_name="Duplicate", password_hash="test"))
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

            db.add(Organization(name="Duplicate Tenant", slug="unique-tenant", owner_user_id=user.id))
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

            db.add(OrganizationRegistrationOrder(
                organization_id=organization.id, user_id=user.id, subscription_id=subscription.id,
                module_keys=["finance"], billing_interval="monthly", amount=Decimal("100"),
                currency="KES", pricing_snapshot={}, payment_token_hash="b"*64,
                payment_status="pending", expires_at=datetime.now(timezone.utc)+timedelta(hours=48),
            ))
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()
    finally:
        engine.dispose()
