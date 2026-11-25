from datetime import datetime, timezone
import hashlib
from decimal import Decimal

from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.identity_models import IdentityEmailDelivery
from app.core.models import AuditEvent, EmailVerification, Membership, Organization, Record, User, MpesaPaymentIntent
from app.core.platform_catalog_models import PlatformProduct, PlatformModule, TenantEntitlement
from app.core.platform_solution_models import (
    PlatformSolutionCategory, PlatformSolutionCapability, PlatformSolutionCategoryPrice,
    PlatformCommercialPackage, PlatformPackageCategory,
)
from app.core.platform_commerce_models import (
    OrganizationRegistrationOrder, OrganizationSubscription, SubscriptionPlan, SubscriptionPayment,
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
        PlatformProduct.__table__, PlatformModule.__table__, TenantEntitlement.__table__, MpesaPaymentIntent.__table__, SubscriptionPayment.__table__,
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
            subscription = db.get(OrganizationSubscription, order.subscription_id)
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

            # Complete the same registration through a provider-confirmed
            # callback, after independently completing email and company review.
            owner = db.query(User).filter_by(email="jane@example.test").one()
            membership = db.query(Membership).filter_by(
                organization_id=organization.id, user_id=owner.id, role="org_admin"
            ).one()
            verification = db.query(EmailVerification).filter_by(user_id=owner.id).one()
            verification.consumed_at = datetime.now(timezone.utc)
            company_review = db.query(Record).filter_by(
                organization_id=organization.id, module_key="customer-admin",
                record_type="company_verification", branch_id=None,
            ).one()
            company_review.data = {**company_review.data, "status": "verified"}
            callback_token = "test-registration-callback-token"
            order.callback_token_hash = hashlib.sha256(callback_token.encode()).hexdigest()
            order.checkout_request_id = "ws_CO_TEST_REGISTRATION"
            order.merchant_request_id = "test-merchant-registration"
            order.phone_number = "254700000000"
            db.commit()

            from app.api.organization_registration import _settle_registration_callback
            callback_body = {"Body": {"stkCallback": {
                "CheckoutRequestID": order.checkout_request_id,
                "MerchantRequestID": order.merchant_request_id,
                "ResultCode": 0,
                "ResultDesc": "The service request is processed successfully.",
                "CallbackMetadata": {"Item": [
                    {"Name": "Amount", "Value": 2500},
                    {"Name": "PhoneNumber", "Value": 254700000000},
                    {"Name": "MpesaReceiptNumber", "Value": "OCREG12345"},
                ]},
            }}}
            assert _settle_registration_callback(db, callback_token, callback_body) is True
            db.refresh(order)
            db.refresh(organization)
            db.refresh(owner)
            db.refresh(subscription)
            assert order.payment_status == "paid"
            assert subscription.status == "active"
            assert organization.is_active is True
            assert owner.is_active is True
            assert db.query(SubscriptionPayment).filter_by(
                subscription_id=subscription.id, status="verified"
            ).count() == 1

            # Callback replay is idempotent: it must not create a second payment.
            assert _settle_registration_callback(db, callback_token, callback_body) is True
            assert db.query(SubscriptionPayment).filter_by(
                subscription_id=subscription.id, status="verified"
            ).count() == 1

            from app.api import workspace_access
            from app.main import app
            from types import SimpleNamespace
            monkeypatch.setattr(workspace_access, "has_effective_permission", lambda *_args: True)
            workspace = workspace_access.get_organization_module_catalog(
                request=SimpleNamespace(app=app), membership=membership, db=db,
            )
            finance = next(
                capability
                for solution in workspace["solutions"]
                for capability in solution["capabilities"]
                if capability["key"] == "finance"
            )
            assert finance["available"] is True
            assert finance["workspace_path"] == "/app/finance"
            assert any(operation["path"].startswith("/api/v1/accounting/")
                       for operation in finance["api_operations"])
    finally:
        engine.dispose()
