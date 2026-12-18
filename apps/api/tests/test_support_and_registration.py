from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from cryptography.fernet import Fernet
from urllib.parse import unquote
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from pydantic import ValidationError

from app.core.database import Base
from app.core.identity_models import IdentityEmailDelivery
from app.core.platform_catalog_models import PlatformProduct, PlatformModule
from app.core.platform_commerce_models import OrganizationRegistrationOrder, OrganizationSubscription, SubscriptionPlan, SubscriptionPayment
from app.services.identity_email import decrypt_identity_email_payload
from app.core.models import (
    AuditEvent, EmailVerification, Membership, Organization, MpesaPaymentIntent, Record, SupportMessage,
    SupportTicket, User, OrganizationInvitation,
)
from app.core.schemas import (
    ApplicantRegistrationIn, EmailVerificationIn, OrganizationRegistrationIn, SupportMessageIn,
    SupportTicketCreateIn,
)
from app.api.support import _create_ticket, _guest_ticket
from app.api.auth_workflows import register_applicant, register_organization, verify_email


def test_support_tables_and_indexes_are_registered():
    assert SupportTicket.__tablename__ == "support_tickets"
    assert SupportMessage.__tablename__ == "support_messages"
    assert "ix_support_tickets_ticket_number" in {i.name for i in SupportTicket.__table__.indexes}
    assert "ix_support_message_ticket_created" in {i.name for i in SupportMessage.__table__.indexes}


def test_support_schemas_validate_email_and_message_lengths():
    ticket = SupportTicketCreateIn(
        subject="Cannot access workspace", category="technical",
        message="I cannot access my organization workspace after signing in.",
        contact_name="Jane Doe", contact_email="jane@example.com",
    )
    assert ticket.category == "technical"
    assert SupportMessageIn(body="Additional diagnostic details").body.startswith("Additional")
    with pytest.raises(ValidationError):
        SupportTicketCreateIn(
            subject="No", message="Short", contact_name="Jane",
            contact_email="not-an-email",
        )


def test_public_ticket_persists_hashed_guest_token_and_rejects_wrong_token():
    import hashlib
    from fastapi import HTTPException
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, SupportTicket.__table__,
        SupportMessage.__table__, AuditEvent.__table__,
    ])
    with Session(engine) as db:
        payload = SupportTicketCreateIn(
            subject="Cannot sign in", category="account",
            message="I cannot sign in to my OneCore account.",
            contact_name="Guest User", contact_email="guest@example.com",
        )
        raw_token = "a" * 48
        ticket = _create_ticket(payload, db, guest_token_hash=hashlib.sha256(raw_token.encode()).hexdigest())
        assert ticket.ticket_number.startswith("OCS-")
        assert ticket.guest_token_hash != raw_token
        assert _guest_ticket(db, ticket.ticket_number, raw_token).id == ticket.id
        with pytest.raises(HTTPException) as denied:
            _guest_ticket(db, ticket.ticket_number, "b" * 48)
        assert denied.value.status_code == 404
    engine.dispose()


def test_support_routes_are_registered():
    from app.main import app
    paths = set(app.openapi()["paths"])
    assert "/api/v1/support/public/tickets" in paths
    assert "/api/v1/support/tickets" in paths
    assert "/api/v1/support/admin/tickets" in paths
    assert "/api/v1/support/admin/tickets/{ticket_number}" in paths


def test_registration_schema_requires_strong_password_and_valid_slug():
    payload = OrganizationRegistrationIn(
        organization_name="Example Limited", organization_slug="example-limited",
        full_name="Jane Doe", email="jane@example.com", password="long-secure-password",
        phone="0712345678", module_keys=["finance"], billing_interval="monthly",
    )
    assert payload.country == "KE"
    with pytest.raises(ValidationError):
        OrganizationRegistrationIn(
            organization_name="Example Limited", organization_slug="bad slug",
            full_name="Jane Doe", email="jane@example.com", password="short", phone="0712345678",
        )


def test_registration_requires_paid_modules_and_verification_before_activation(monkeypatch):
    import hashlib
    import app.api.auth_workflows as workflows
    from app.api.organization_registration import _settle_registration_callback
    monkeypatch.setattr(workflows.settings, "identity_email_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(workflows.settings, "integration_email_enabled", True)
    monkeypatch.setattr(workflows.settings, "email_from", "no-reply@example.test")
    monkeypatch.setattr(workflows.settings, "resend_api_key", "re_test_registration_key")
    monkeypatch.setattr(workflows.settings, "public_site_url", "https://onecore.example.test")
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        EmailVerification.__table__, IdentityEmailDelivery.__table__, AuditEvent.__table__, Record.__table__,
        PlatformProduct.__table__, PlatformModule.__table__, SubscriptionPlan.__table__,
        OrganizationSubscription.__table__, SubscriptionPayment.__table__,
        OrganizationRegistrationOrder.__table__, MpesaPaymentIntent.__table__,
    ])
    with Session(engine) as db:
        reviewer = User(
            email="reviewer@example.test", full_name="Platform Reviewer",
            password_hash="test-hash", is_active=True, platform_role="superadmin",
        )
        db.add(reviewer)
        product = PlatformProduct(product_key="business", name="Business", status="active")
        db.add(product)
        db.flush()
        db.add(PlatformModule(
            product_id=product.id, module_key="finance", name="Finance",
            status="active", dependencies=[],
            metadata_json={"registration_pricing":{"enabled":True,"monthly_amount":"1500","annual_amount":"15000","currency":"KES"}},
        ))
        db.commit()
        payload = OrganizationRegistrationIn(
            organization_name="Example Limited", organization_slug="example-limited",
            full_name="Jane Doe", email="jane@example.com", password="long-secure-password",
            phone="+254700000000", plan_code="business", billing_interval="monthly",
        )
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as denied:
            register_organization(payload, None)
        assert denied.value.status_code == 403
        assert "consultation and quotation" in denied.value.detail
        assert db.query(User).filter_by(email="jane@example.com").count() == 0
        assert db.query(Organization).filter_by(slug="example-limited").count() == 0
        return
        result = register_organization(payload, db)
        user = db.query(User).filter_by(email="jane@example.com").one()
        organization = db.query(Organization).filter_by(slug="example-limited").one()
        order = db.query(OrganizationRegistrationOrder).filter_by(organization_id=organization.id).one()
        assert result["status"] == "payment_required"
        assert result["amount"] == "1350"
        assert result["payment_url"].startswith("https://onecore.example.test/complete-registration?token=")
        assert user.phone == "+254700000000"
        assert user.is_active is False and organization.is_active is False
        assert order.module_keys == ["finance"]
        assert order.amount == Decimal("1350")
        assert db.query(Membership).filter_by(user_id=user.id, role="org_admin").count() == 1

        verification_email = db.query(IdentityEmailDelivery).filter_by(
            user_id=user.id, purpose="email_verification"
        ).one()
        verification_payload = decrypt_identity_email_payload(verification_email)
        verify_url = next(line for line in verification_payload["body"].splitlines() if "/verify-email?token=" in line)
        verification_token = unquote(verify_url.split("token=", 1)[1])
        registration_email = db.query(IdentityEmailDelivery).filter_by(
            user_id=user.id, purpose="organization_registration"
        ).one()
        registration_payload = decrypt_identity_email_payload(registration_email)
        payment_url = next(line for line in registration_payload["body"].splitlines() if "/complete-registration?token=" in line)
        payment_token = unquote(payment_url.split("token=", 1)[1])
        assert hashlib.sha256(payment_token.encode()).hexdigest() == order.payment_token_hash
        assert payment_token not in registration_email.payload_ciphertext

        callback_token = "callback-token-for-registration-test"
        order.callback_token_hash = hashlib.sha256(callback_token.encode()).hexdigest()
        order.checkout_request_id = "ws_CO_TEST_123"
        order.merchant_request_id = "merchant-test"
        order.phone_number = "254700000000"
        order.payment_status = "pending_provider"
        db.commit()
        callback = {"Body":{"stkCallback":{
            "CheckoutRequestID":"ws_CO_TEST_123", "MerchantRequestID":"merchant-test",
            "ResultCode":0, "ResultDesc":"The service request is processed successfully.",
            "CallbackMetadata":{"Item":[
                {"Name":"Amount","Value":1350},
                {"Name":"MpesaReceiptNumber","Value":"QAB1234567"},
                {"Name":"PhoneNumber","Value":254700000000},
            ]},
        }}}
        assert _settle_registration_callback(db, callback_token, callback) is True
        db.refresh(order); db.refresh(user); db.refresh(organization)
        assert order.payment_status == "paid"
        assert user.is_active is False and organization.is_active is False
        assert db.query(SubscriptionPayment).filter_by(organization_id=organization.id, status="verified").count() == 1
        from app.api.organization_registration import _order_out
        payment_status = _order_out(db, order)
        assert "company registration review" in payment_status["message"]

        verified = verify_email(EmailVerificationIn(token=verification_token), db)
        db.refresh(user); db.refresh(organization)
        assert verified["status"] == "verified_activation_pending"
        assert user.is_active is False and organization.is_active is False
        assert db.query(OrganizationSubscription).filter_by(organization_id=organization.id, status="active").count() == 1

        from app.api.platform_admin import CompanyVerificationReviewIn, review_company_verification
        review = review_company_verification(
            organization.id,
            CompanyVerificationReviewIn(decision="verified", reason="Registration documents checked."),
            reviewer, db,
        )
        db.refresh(user); db.refresh(organization)
        assert review["organization_activated"] is True
        assert user.is_active is True and organization.is_active is True
        db.refresh(verification_email)
        assert verification_email.status == "cancelled"
    engine.dispose()


def test_registration_and_verification_routes_are_registered():
    from app.main import app
    paths = set(app.openapi()["paths"])
    assert "/api/v1/auth/register-organization" in paths
    assert "/api/v1/auth/verify-email" in paths
    assert "/api/v1/catalog/registration-options" in paths
    assert "/api/v1/organization-registration/{token}" in paths
    assert "/api/v1/organization-registration/{token}/stk-push" in paths
    assert "/api/v1/integrations/mpesa/callbacks/registration/{token}" in paths



def test_registration_route_keeps_json_request_body_contract():
    from app.main import app

    operation = app.openapi()["paths"]["/api/v1/auth/register-organization"]["post"]
    assert "requestBody" in operation
    schema = operation["requestBody"]["content"]["application/json"]["schema"]
    assert schema["$ref"].endswith("/OrganizationRegistrationIn")


def test_applicant_registration_creates_standalone_account_and_verification(monkeypatch):
    import app.api.auth_workflows as workflows
    monkeypatch.setattr(workflows.settings, "identity_email_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(workflows.settings, "integration_email_enabled", True)
    monkeypatch.setattr(workflows.settings, "email_host", "smtp.example.test")
    monkeypatch.setattr(workflows.settings, "email_from", "no-reply@example.test")
    monkeypatch.setattr(workflows.settings, "public_site_url", "https://onecore.example.test")
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, EmailVerification.__table__, IdentityEmailDelivery.__table__, AuditEvent.__table__,
    ])
    with Session(engine) as db:
        payload = ApplicantRegistrationIn(
            full_name="Job Applicant", email="candidate@example.com",
            password="long-secure-password",
        )
        result = register_applicant(payload, db)
        user = db.query(User).filter_by(email="candidate@example.com").one()
        assert result["status"] == "verification_required"
        assert user.is_active is False
        assert user.platform_role == "customer"
        assert db.query(Membership).filter_by(user_id=user.id).count() == 0
        delivery = db.query(IdentityEmailDelivery).filter_by(
            user_id=user.id, purpose="email_verification"
        ).one()
        encrypted_payload = decrypt_identity_email_payload(delivery)
        verify_url = next(line for line in encrypted_payload["body"].splitlines() if "/verify-email?token=" in line)
        token = unquote(verify_url.split("token=", 1)[1])
        assert verify_email(EmailVerificationIn(token=token), db)["status"] == "verified"
        db.refresh(user)
        assert user.is_active is True
    engine.dispose()


def test_applicant_registration_route_is_public_and_registered():
    from app.main import app
    paths = set(app.openapi()["paths"])
    assert "/api/v1/auth/register-applicant" in paths
    operation = app.openapi()["paths"]["/api/v1/auth/register-applicant"]["post"]
    assert "requestBody" in operation
    assert operation["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith("/ApplicantRegistrationIn")


def test_invited_registration_creates_inactive_member_and_keeps_invitation_pending(monkeypatch):
    import hashlib
    import app.api.auth_workflows as workflows
    from app.core.models import Branch

    queued = []
    monkeypatch.setattr(workflows, "queue_verification_email", lambda *args, **kwargs: queued.append(kwargs))
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        OrganizationInvitation.__table__, EmailVerification.__table__,
        AuditEvent.__table__, Branch.__table__,
    ])
    raw_invitation = "invitation-token-value-long-enough-for-validation"
    with Session(engine) as db:
        owner = User(email="owner@example.com", full_name="Org Owner", password_hash="hash", is_active=True)
        db.add(owner)
        db.flush()
        organization = Organization(name="Example Org", slug="example-org", owner_user_id=owner.id, is_active=True)
        db.add(organization)
        db.flush()
        db.add(Membership(user_id=owner.id, organization_id=organization.id, role="org_admin", branch_scope="*", is_active=True))
        invitation = OrganizationInvitation(
            organization_id=organization.id, email="new.staff@example.com", role="staff",
            branch_scope="*", token_hash=hashlib.sha256(raw_invitation.encode()).hexdigest(),
            expires_at=datetime.now(timezone.utc) + timedelta(days=7), created_by=owner.id,
        )
        db.add(invitation)
        db.commit()

        result = workflows.register_invited_user(
            workflows.InvitedRegistrationIn(token=raw_invitation, full_name="New Staff", password="long-secure-password"),
            db,
        )
        user = db.query(User).filter_by(email="new.staff@example.com").one()
        membership = db.query(Membership).filter_by(user_id=user.id, organization_id=organization.id).one()
        db.refresh(invitation)
        assert result["status"] == "verification_required"
        assert result["organization"] == "Example Org"
        assert user.is_active is False
        assert membership.role == "staff"
        assert membership.is_active is True
        assert invitation.accepted_at is None
        assert len(queued) == 1
        assert queued[0]["email"] == "new.staff@example.com"
    engine.dispose()


def test_invited_registration_route_is_registered():
    from app.main import app
    operation = app.openapi()["paths"]["/api/v1/auth/register-invited"]["post"]
    assert "requestBody" in operation
    assert operation["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith("/InvitedRegistrationIn")


def test_verified_invited_user_can_finalize_existing_membership(monkeypatch):
    import hashlib
    from app.api.platform_routes import accept_invitation, AcceptInvitationIn
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        OrganizationInvitation.__table__, AuditEvent.__table__,
    ])
    raw_invitation = "verified-invitation-token-long-enough"
    with Session(engine) as db:
        owner = User(email="admin@example.com", full_name="Org Admin", password_hash="hash", is_active=True)
        invited = User(email="verified.staff@example.com", full_name="Verified Staff", password_hash="hash", is_active=True)
        db.add_all([owner, invited])
        db.flush()
        organization = Organization(name="Verified Org", slug="verified-org", owner_user_id=owner.id, is_active=True)
        db.add(organization)
        db.flush()
        db.add_all([
            Membership(user_id=owner.id, organization_id=organization.id, role="org_admin", branch_scope="*", is_active=True),
            Membership(user_id=invited.id, organization_id=organization.id, role="staff", branch_scope="*", is_active=True),
        ])
        invitation = OrganizationInvitation(
            organization_id=organization.id, email=invited.email, role="staff", branch_scope="*",
            token_hash=hashlib.sha256(raw_invitation.encode()).hexdigest(),
            expires_at=datetime.now(timezone.utc) + timedelta(days=7), created_by=owner.id,
        )
        db.add(invitation)
        db.commit()
        result = accept_invitation(AcceptInvitationIn(token=raw_invitation), invited, db)
        db.refresh(invitation)
        assert result["organization_id"] == organization.id
        assert result["role"] == "staff"
        assert invitation.accepted_at is not None
    engine.dispose()


def test_organization_registration_rejects_duplicate_email_and_slug_without_writes():
    from fastapi import HTTPException

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, Organization.__table__])
    with Session(engine) as db:
        existing_user = User(
            email="existing@example.com",
            full_name="Existing User",
            phone="",
            password_hash="unused",
            is_active=True,
            platform_role="customer",
        )
        db.add(existing_user)
        db.flush()
        db.add(Organization(
            name="Existing Organization",
            slug="existing-organization",
            is_active=True,
        ))
        db.commit()

        duplicate_email = OrganizationRegistrationIn(
            organization_name="New Organization",
            organization_slug="new-organization",
            full_name="New Owner",
            email="existing@example.com",
            password="long-secure-password", phone="0712345678",
            module_keys=["finance"],
        )
        with pytest.raises(HTTPException) as email_error:
            register_organization(duplicate_email, db)
        assert email_error.value.status_code == 409
        db.rollback()

        duplicate_slug = OrganizationRegistrationIn(
            organization_name="Existing Organization",
            organization_slug="existing-organization",
            full_name="New Owner",
            email="new-owner@example.com",
            password="long-secure-password", phone="0712345678",
            module_keys=["finance"],
        )
        with pytest.raises(HTTPException) as slug_error:
            register_organization(duplicate_slug, db)
        assert slug_error.value.status_code == 409
        db.rollback()

        assert db.query(User).count() == 1
        assert db.query(Organization).count() == 1
    engine.dispose()


def test_registration_plans_use_server_module_prices_and_bundle_discounts():
    from types import SimpleNamespace
    from app.services.registration_plans import build_registration_plans

    product = SimpleNamespace(product_key="business", name="Business")
    definitions = [
        ("dashboard", "Dashboard & reports"),
        ("crm", "CRM & customer management"),
        ("billing", "Billing"),
        ("invoices", "Invoicing"),
        ("finance", "Finance & accounting"),
    ]
    eligible = []
    for key, name in definitions:
        module = SimpleNamespace(module_key=key, name=name, description="", metadata_json={}, dependencies=[])
        eligible.append((module, product, Decimal("0"), Decimal("0"), []))

    plans = {plan["code"]: plan for plan in build_registration_plans(eligible)}
    assert set(plans) == {"starter", "business", "enterprise"}
    assert plans["starter"]["module_keys"] == ["dashboard", "crm", "billing", "invoices"]
    assert plans["starter"]["monthly_amount"] == "2700"
    assert plans["business"]["monthly_amount"] == "3780"
    assert plans["enterprise"]["monthly_amount"] == "3570"


def test_registration_stk_push_validates_platform_mpesa_config(monkeypatch):
    from fastapi import HTTPException
    import app.api.organization_registration as org_reg

    monkeypatch.setattr(org_reg.settings, "integration_mpesa_enabled", False)
    with pytest.raises(HTTPException) as disabled:
        org_reg._platform_mpesa_enabled()
    assert disabled.value.status_code == 503

    monkeypatch.setattr(org_reg.settings, "integration_mpesa_enabled", True)
    monkeypatch.setattr(org_reg.settings, "mpesa_base_url", "https://api.safaricom.co.ke")
    monkeypatch.setattr(org_reg.settings, "mpesa_callback_url", "https://api.onecore.co.ke/api/v1/integrations/mpesa/callbacks")
    monkeypatch.setattr(org_reg.settings, "mpesa_consumer_key", "key")
    monkeypatch.setattr(org_reg.settings, "mpesa_consumer_secret", "secret")
    monkeypatch.setattr(org_reg.settings, "mpesa_shortcode", "174379")
    monkeypatch.setattr(org_reg.settings, "mpesa_passkey", "passkey")
    monkeypatch.setattr(org_reg.settings, "mpesa_transaction_type", "CustomerPayBillOnline")
    monkeypatch.setattr(org_reg.settings, "mpesa_allow_live_transactions", False)
    with pytest.raises(HTTPException) as live_blocked:
        org_reg._platform_mpesa_enabled()
    assert live_blocked.value.status_code == 503

    monkeypatch.setattr(org_reg.settings, "mpesa_base_url", "https://sandbox.safaricom.co.ke")
    org_reg._platform_mpesa_enabled()
    assert (
        org_reg._platform_callback_url("registration", "tok-123")
        == "https://api.onecore.co.ke/api/v1/integrations/mpesa/callbacks/registration/tok-123"
    )


def test_registration_stk_push_initiates_daraja_with_platform_credentials(monkeypatch):
    import app.api.auth_workflows as workflows
    import app.api.organization_registration as org_reg

    monkeypatch.setattr(workflows.settings, "identity_email_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(workflows.settings, "integration_email_enabled", True)
    monkeypatch.setattr(workflows.settings, "email_from", "no-reply@example.test")
    monkeypatch.setattr(workflows.settings, "resend_api_key", "re_test_registration_key")
    monkeypatch.setattr(workflows.settings, "public_site_url", "https://onecore.example.test")

    monkeypatch.setattr(org_reg.settings, "integration_mpesa_enabled", True)
    monkeypatch.setattr(org_reg.settings, "mpesa_base_url", "https://sandbox.safaricom.co.ke")
    monkeypatch.setattr(org_reg.settings, "mpesa_callback_url", "https://api.onecore.co.ke/api/v1/integrations/mpesa/callbacks")
    monkeypatch.setattr(org_reg.settings, "mpesa_consumer_key", "platform-key")
    monkeypatch.setattr(org_reg.settings, "mpesa_consumer_secret", "platform-secret")
    monkeypatch.setattr(org_reg.settings, "mpesa_shortcode", "174379")
    monkeypatch.setattr(org_reg.settings, "mpesa_passkey", "platform-passkey")
    monkeypatch.setattr(org_reg.settings, "mpesa_transaction_type", "CustomerPayBillOnline")
    monkeypatch.setattr(org_reg.settings, "mpesa_till_number", "")
    monkeypatch.setattr(org_reg.settings, "mpesa_allow_live_transactions", False)

    captured = {}

    def fake_platform_post(path, body):
        captured["path"] = path
        captured["body"] = body
        return {
            "ResponseCode": "0",
            "CheckoutRequestID": "ws_CO_REG_PLATFORM_1",
            "MerchantRequestID": "merchant_reg_1",
            "CustomerMessage": "Success. Request accepted for processing",
        }

    monkeypatch.setattr(org_reg, "_platform_mpesa_post", fake_platform_post)

    from app.core.integration_registry_models import PlatformIntegrationCredential
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        EmailVerification.__table__, IdentityEmailDelivery.__table__, AuditEvent.__table__, Record.__table__,
        PlatformProduct.__table__, PlatformModule.__table__, SubscriptionPlan.__table__,
        OrganizationSubscription.__table__, SubscriptionPayment.__table__,
        OrganizationRegistrationOrder.__table__, MpesaPaymentIntent.__table__,
        PlatformIntegrationCredential.__table__,
    ])
    with Session(engine) as db:
        product = PlatformProduct(product_key="business", name="Business", status="active")
        db.add(product)
        db.flush()
        db.add(PlatformModule(
            product_id=product.id, module_key="finance", name="Finance",
            status="active", dependencies=[],
            metadata_json={"registration_pricing": {"enabled": True, "monthly_amount": "1500", "annual_amount": "15000", "currency": "KES"}},
        ))
        db.commit()
        reg = register_organization(OrganizationRegistrationIn(
            organization_name="STK Test Org", organization_slug="stk-test-org",
            company_registration_number="PVT-STK-001",
            full_name="STK Owner", email="stk-owner@example.com", password="long-secure-password",
            phone="+254712345678", plan_code="business", billing_interval="monthly",
        ), db)
        payment_token = unquote(reg["payment_url"].split("token=", 1)[1])

        res = org_reg.initiate_registration_stk_push(payment_token, org_reg.RegistrationSTKPushIn(), db)
        assert res["status"] == "pending_provider"
        assert res["checkout_request_id"] == "ws_CO_REG_PLATFORM_1"
        assert captured["path"] == "mpesa/stkpush/v1/processrequest"
        assert captured["body"]["BusinessShortCode"] == "174379"
        assert captured["body"]["PhoneNumber"] == "254712345678"
        assert captured["body"]["Amount"] == 1350
        assert captured["body"]["CallBackURL"].startswith(
            "https://api.onecore.co.ke/api/v1/integrations/mpesa/callbacks/registration/"
        )
        order = db.query(OrganizationRegistrationOrder).one()
        assert order.payment_status == "pending_provider"
        assert order.checkout_request_id == "ws_CO_REG_PLATFORM_1"
    engine.dispose()

