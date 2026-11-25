from datetime import datetime, timezone
from decimal import Decimal

from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.identity_models import IdentityEmailDelivery
from app.core.models import AuditEvent, EmailVerification, Membership, Organization, Record, User
from app.core.platform_catalog_models import PlatformProduct, PlatformModule
from app.core.platform_solution_models import (
    PlatformSolutionCategory, PlatformSolutionCapability, PlatformSolutionCategoryPrice,
    PlatformCommercialPackage, PlatformPackageCategory,
)
from app.core.platform_commerce_models import (
    OrganizationRegistrationOrder, OrganizationSubscription, SubscriptionPlan,
)
from app.core.schemas import OrganizationRegistrationIn
from app.api.auth_workflows import register_organization


def test_bos_registration_uses_normalized_capabilities_and_versioned_category_prices(monkeypatch):
    import app.api.auth_workflows as workflows

    monkeypatch.setattr(workflows.settings, "identity_email_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(workflows.settings, "integration_email_enabled", True)
    monkeypatch.setattr(workflows.settings, "email_from", "no-reply@example.test")
    monkeypatch.setattr(workflows.settings, "resend_api_key", "re_test_registration_key")
    monkeypatch.setattr(workflows.settings, "public_site_url", "https://onecore.example.test")

    engine = create_engine("sqlite:///:memory:")
    tables = [
        User.__table__, Organization.__table__, Membership.__table__,
        EmailVerification.__table__, IdentityEmailDelivery.__table__, AuditEvent.__table__, Record.__table__,
        PlatformProduct.__table__, PlatformModule.__table__,
        PlatformSolutionCategory.__table__, PlatformSolutionCapability.__table__,
        PlatformSolutionCategoryPrice.__table__, PlatformCommercialPackage.__table__,
        PlatformPackageCategory.__table__, SubscriptionPlan.__table__,
        OrganizationSubscription.__table__, OrganizationRegistrationOrder.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    try:
        with Session(engine) as db:
            actor = User(
                email="catalogue-admin@example.test", full_name="Catalogue Admin",
                password_hash="test-hash", is_active=True, platform_role="superadmin",
            )
            product = PlatformProduct(product_key="business", name="Business", status="active")
            db.add_all([actor, product])
            db.flush()

            finance = PlatformModule(
                product_id=product.id, module_key="finance", name="General Ledger",
                status="active", dependencies=[],
                metadata_json={"registration_pricing": {
                    "enabled": True, "monthly_amount": "1500",
                    "annual_amount": "15000", "currency": "KES",
                }},
            )
            unrelated = PlatformModule(
                product_id=product.id, module_key="finance_dashboard_extra",
                name="Finance Dashboard Add-on", status="active", dependencies=[],
                metadata_json={"registration_pricing": {
                    "enabled": True, "monthly_amount": "700",
                    "annual_amount": "7000", "currency": "KES",
                }},
            )
            db.add_all([finance, unrelated])
            db.flush()

            category = PlatformSolutionCategory(
                category_key="finance-accounting", name="Finance & Accounting",
                description="Integrated finance system", status="active", sort_order=1,
                shared_engines=[],
            )
            db.add(category)
            db.flush()
            db.add(PlatformSolutionCapability(category_id=category.id, module_key="finance", is_required=True))
            db.add(PlatformSolutionCategoryPrice(
                category_id=category.id, version=3,
                monthly_amount=Decimal("2500"), annual_amount=Decimal("25000"),
                currency="KES", is_current=True,
                effective_from=datetime(2025, 1, 1, tzinfo=timezone.utc),
                change_reason="Approved catalogue price", created_by_user_id=actor.id,
                approval_status="approved", approved_by_user_id=actor.id,
                approved_at=datetime.now(timezone.utc), approval_reason="Approved for catalogue",
            ))
            starter = PlatformCommercialPackage(
                package_code="starter", name="Starter", discount_percent=0,
                status="active", version=2,
            )
            enterprise = PlatformCommercialPackage(
                package_code="enterprise", name="Enterprise", discount_percent=20,
                status="active", version=4,
            )
            db.add_all([starter, enterprise])
            db.flush()
            db.add_all([
                PlatformPackageCategory(package_id=starter.id, category_id=category.id, selection_mode="included"),
                PlatformPackageCategory(package_id=enterprise.id, category_id=category.id, selection_mode="included"),
            ])
            db.commit()

            payload = OrganizationRegistrationIn(
                organization_name="Example Limited", organization_slug="example-limited",
                company_registration_number="PVT-123456",
                full_name="Jane Doe", email="jane@example.test",
                password="long-secure-password", phone="+254700000000",
                plan_code="starter", billing_interval="monthly",
            )
            result = register_organization(payload, db)
            organization = db.query(Organization).filter_by(slug="example-limited").one()
            order = db.query(OrganizationRegistrationOrder).filter_by(organization_id=organization.id).one()
            snapshot = order.pricing_snapshot["_commercial_snapshot"]

            assert result["amount"] == "2500"
            assert order.amount == Decimal("2500")
            assert order.module_keys == ["finance"]
            assert order.pricing_snapshot["finance"]["amount"] == "0"
            assert order.pricing_snapshot["finance"]["reference_amount"] == "1500"
            assert snapshot["package_code"] == "starter"
            assert snapshot["package_version"] == 2
            assert snapshot["category_prices"]["finance-accounting"]["version"] == 3
            assert snapshot["category_prices"]["finance-accounting"]["monthly_amount"] == "2500"
            assert "finance_dashboard_extra" not in order.module_keys
            assert organization.is_active is False
            assert db.query(Membership).filter_by(
                organization_id=organization.id, role="org_admin"
            ).count() == 1
    finally:
        engine.dispose()
