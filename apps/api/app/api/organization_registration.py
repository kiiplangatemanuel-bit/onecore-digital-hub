"""Public payment-link flow for first-time OneCore organization subscriptions."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.core.database import get_db, SessionLocal
from app.core.config import settings
from app.core.models import AuditEvent, EmailVerification, Organization, User, MpesaPaymentIntent, Record
from app.core.platform_commerce_models import (
    OrganizationRegistrationOrder, OrganizationSubscription, SubscriptionPayment, SubscriptionPlan,
)
from app.core.security import set_verified_user_context
from app.api.mpesa import _timestamp, stk_password, normalize_phone

router = APIRouter(prefix="/api/v1/organization-registration", tags=["organization registration payments"])
CENT = Decimal("0.01")


def _platform_mpesa_enabled() -> None:
    if not settings.integration_mpesa_enabled:
        raise HTTPException(503, "M-Pesa merchant operations are disabled by the platform safety control")
    base_url = settings.mpesa_base_url.strip().rstrip("/")
    callback_url = settings.mpesa_callback_url.strip()
    consumer_key = settings.mpesa_consumer_key.strip()
    consumer_secret = settings.mpesa_consumer_secret.strip()
    shortcode = settings.mpesa_shortcode.strip()
    passkey = settings.mpesa_passkey.strip()
    if not all((base_url, callback_url, consumer_key, consumer_secret, shortcode, passkey)):
        raise HTTPException(503, "Platform M-Pesa registration checkout is awaiting Daraja configuration")
    provider = urlparse(base_url)
    if provider.scheme != "https" or provider.hostname not in {"sandbox.safaricom.co.ke", "api.safaricom.co.ke"}:
        raise HTTPException(503, "Daraja base URL must use the official HTTPS sandbox or production host")
    if provider.hostname == "api.safaricom.co.ke" and not settings.mpesa_allow_live_transactions:
        raise HTTPException(503, "Live M-Pesa transactions are disabled pending production go-live approval")
    if not callback_url.startswith("https://"):
        raise HTTPException(503, "M-Pesa callback base URL must use public HTTPS")
    transaction_type = str(settings.mpesa_transaction_type or "CustomerPayBillOnline")
    if transaction_type not in {"CustomerPayBillOnline", "CustomerBuyGoodsOnline"}:
        raise HTTPException(503, "M-Pesa transaction type must be CustomerPayBillOnline or CustomerBuyGoodsOnline")
    if transaction_type == "CustomerBuyGoodsOnline" and not settings.mpesa_till_number.strip():
        raise HTTPException(503, "Platform till_number is required for CustomerBuyGoodsOnline collections")


def _platform_callback_url(path: str, token: str) -> str:
    base = settings.mpesa_callback_url.strip().rstrip("/") + "/"
    return urljoin(base, f"{path.strip('/')}/{token}")


def _platform_mpesa_post(path: str, payload: dict) -> dict:
    base_url = settings.mpesa_base_url.strip().rstrip("/") + "/"
    try:
        with httpx.Client(follow_redirects=False, trust_env=False) as client:
            token_response = client.get(
                urljoin(base_url, "oauth/v1/generate?grant_type=client_credentials"),
                auth=(settings.mpesa_consumer_key.strip(), settings.mpesa_consumer_secret.strip()),
                timeout=20,
            )
            token_response.raise_for_status()
            token = token_response.json().get("access_token")
            if not token:
                raise HTTPException(502, "Daraja OAuth response did not contain an access token")
            response = client.post(
                urljoin(base_url, path.lstrip("/")),
                json=payload,
                headers={"Authorization": f"Bearer {token}"},
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise HTTPException(502, "Unexpected Daraja response")
            return data
    except httpx.HTTPStatusError as exc:
        detail = "Daraja rejected the request"
        try:
            detail = exc.response.json().get("errorMessage") or exc.response.json().get("ResponseDescription") or detail
        except Exception:
            pass
        status_code = 503 if exc.response.status_code >= 500 else 502
        message = "Daraja returned a server error; provider outcome may be uncertain" if status_code == 503 else detail[:300]
        raise HTTPException(status_code, message) from exc
    except httpx.RequestError as exc:
        raise HTTPException(503, "Could not reach Safaricom Daraja; retry after checking provider status") from exc


class RegistrationSTKPushIn(BaseModel):
    """Payment is always sent to the verified account phone captured at signup."""
    pass


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _order_for_token(db: Session, token: str, lock: bool = False):
    digest = _hash(token)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.registration_payment_hash', :token_hash, true)"), {"token_hash": digest})
    query = db.query(OrganizationRegistrationOrder).filter_by(payment_token_hash=digest)
    if lock:
        query = query.with_for_update()
    row = query.first()
    if not row or (_aware(row.expires_at) <= datetime.now(timezone.utc) and row.payment_status != "paid"):
        raise HTTPException(404, "This payment link is invalid or has expired. Contact OneCore support.")
    set_verified_user_context(db, row.user_id)
    return row


def _order_out(db: Session, row: OrganizationRegistrationOrder):
    organization = db.get(Organization, row.organization_id)
    user = db.get(User, row.user_id)
    if row.payment_status == "paid" and organization and organization.is_active and user and user.is_active:
        message = "Payment, email verification and company registration review are complete. Your OneCore business account is active; you can sign in."
    elif row.payment_status == "paid":
        verification = (db.query(EmailVerification)
            .filter_by(user_id=row.user_id)
            .order_by(EmailVerification.id.desc()).first())
        email_verified = bool(verification and verification.consumed_at is not None)
        company_review = db.query(Record).filter_by(
            organization_id=row.organization_id, module_key="customer-admin",
            record_type="company_verification", branch_id=None,
        ).order_by(Record.id.desc()).first()
        company_status = (company_review.data or {}).get("status") if company_review else "pending_review"
        missing = []
        if not email_verified:
            missing.append("email verification")
        if company_status == "pending_review":
            missing.append("company registration review")
        if company_status == "rejected":
            message = "Payment confirmed, but company registration review was not approved. Contact OneCore support."
        elif missing:
            message = "Payment confirmed. Complete " + " and ".join(missing) + " before your workspace can be activated."
        else:
            message = "Payment confirmed. OneCore is completing the final account activation checks."
    else:
        message = row.result_description
    registered_phone = ""
    if user and user.phone:
        try:
            normalized_phone = normalize_phone(user.phone)
            registered_phone = f"{normalized_phone[:5]}****{normalized_phone[-3:]}"
        except ValueError:
            registered_phone = "not configured"
    return {
        "status": row.payment_status,
        "organization_name": organization.name if organization else "OneCore organization",
        "phone_masked": registered_phone,
        "amount": str(row.amount), "currency": row.currency,
        "billing_interval": row.billing_interval,
        "modules": [
            value for key, value in (row.pricing_snapshot or {}).items()
            if key != "_commercial_snapshot" and isinstance(value, dict)
        ],
        "commercial_snapshot": (row.pricing_snapshot or {}).get("_commercial_snapshot", {}),
        "expires_at": row.expires_at.isoformat(),
        "checkout_request_id": row.checkout_request_id,
        "message": message,
    }


@router.get("/{token}")
def registration_payment_details(token: str, db: Session = Depends(get_db)):
    return _order_out(db, _order_for_token(db, token))


@router.post("/{token}/stk-push", status_code=202)
def initiate_registration_stk_push(token: str, payload: RegistrationSTKPushIn, db: Session = Depends(get_db)):
    _platform_mpesa_enabled()
    order = _order_for_token(db, token, lock=True)
    if order.payment_status == "paid":
        return {"status": "paid", "message": "This registration has already been paid."}
    if order.payment_status in {"initiating", "pending_provider", "exception"}:
        raise HTTPException(409, "An M-Pesa request is already active or needs reconciliation. Check payment status before retrying.")
    account_user = db.get(User, order.user_id)
    if not account_user or not account_user.phone:
        raise HTTPException(422, "Add a valid mobile number to the registration before requesting M-Pesa payment.")
    try:
        phone = normalize_phone(account_user.phone)
    except ValueError as exc:
        raise HTTPException(422, "The mobile number saved during registration is invalid. Contact OneCore support.") from exc
    amount = Decimal(str(order.amount)).quantize(CENT)
    if amount <= 0 or amount != amount.quantize(Decimal("1")):
        raise HTTPException(422, "The registration total must be a whole KES amount for M-Pesa.")
    callback_token = secrets.token_urlsafe(32)
    order.callback_token_hash = _hash(callback_token)
    order.phone_number = phone
    order.checkout_request_id = None
    order.merchant_request_id = ""
    order.payment_status = "initiating"
    order.result_description = ""
    db.commit()
    shortcode = settings.mpesa_shortcode.strip()
    passkey = settings.mpesa_passkey.strip()
    till_number = settings.mpesa_till_number.strip()
    timestamp = _timestamp()
    try:
        response = _platform_mpesa_post("mpesa/stkpush/v1/processrequest", {
            "BusinessShortCode": shortcode,
            "Password": stk_password(shortcode, passkey, timestamp),
            "Timestamp": timestamp, "TransactionType": settings.mpesa_transaction_type,
            "Amount": int(amount), "PartyA": phone, "PartyB": (till_number if settings.mpesa_transaction_type == "CustomerBuyGoodsOnline" else shortcode),
            "PhoneNumber": phone,
            "CallBackURL": _platform_callback_url("registration", callback_token),
            "AccountReference": f"OC-REG{order.id}"[:12],
            "TransactionDesc": f"OneCore registration {order.id}"[:13],
        })
    except HTTPException as exc:
        order.payment_status = "pending_provider" if exc.status_code == 503 else "failed"
        order.result_description = str(exc.detail)[:500]
        db.commit()
        raise
    checkout_id = str(response.get("CheckoutRequestID") or "")
    if response.get("ResponseCode") != "0" or not checkout_id:
        order.payment_status = "failed"
        order.result_description = str(response.get("ResponseDescription") or "Daraja did not accept the STK request")[:500]
        db.commit()
        raise HTTPException(502, order.result_description)
    db.refresh(order)
    if order.payment_status in {"paid", "failed", "exception"}:
        return {"status": order.payment_status, "message": order.result_description or "Provider callback already settled this attempt."}
    order.checkout_request_id = checkout_id[:100]
    order.merchant_request_id = str(response.get("MerchantRequestID") or "")[:100]
    order.payment_status = "pending_provider"
    db.commit()
    return {"status": order.payment_status, "checkout_request_id": order.checkout_request_id,
            "customer_message": response.get("CustomerMessage", "Check your phone and enter your M-Pesa PIN.")}


def _settle_registration_callback(db: Session, token: str, body: dict) -> bool:
    digest = _hash(token)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.registration_callback_hash', :token_hash, true)"), {"token_hash": digest})
    order = db.query(OrganizationRegistrationOrder).filter_by(callback_token_hash=digest).with_for_update().first()
    if not order:
        return False
    set_verified_user_context(db, order.user_id)
    callback = (body.get("Body") or {}).get("stkCallback") or {}
    checkout_id = str(callback.get("CheckoutRequestID") or "")
    merchant_id = str(callback.get("MerchantRequestID") or "")
    if not checkout_id:
        return False
    if order.checkout_request_id and checkout_id != order.checkout_request_id:
        return False
    if order.merchant_request_id and merchant_id and merchant_id != order.merchant_request_id:
        return False
    if order.payment_status == "paid":
        return True
    if order.payment_status in {"failed", "exception", "expired"}:
        return True
    if not order.checkout_request_id:
        order.checkout_request_id = checkout_id[:100]
    if not order.merchant_request_id and merchant_id:
        order.merchant_request_id = merchant_id[:100]
    code = callback.get("ResultCode")
    order.result_description = str(callback.get("ResultDesc") or "")[:500]
    if str(code) != "0":
        order.payment_status = "failed"
        db.commit()
        return True
    items = ((callback.get("CallbackMetadata") or {}).get("Item") or [])
    metadata = {str(item.get("Name")): item.get("Value") for item in items if isinstance(item, dict)}
    try:
        paid_amount = Decimal(str(metadata.get("Amount"))).quantize(CENT)
        if not paid_amount.is_finite() or paid_amount <= 0:
            raise ValueError("invalid callback amount")
        paid_phone = normalize_phone(str(metadata.get("PhoneNumber") or ""))
        receipt = str(metadata.get("MpesaReceiptNumber") or "").strip()
        if paid_amount != Decimal(str(order.amount)).quantize(CENT) or paid_phone != order.phone_number:
            raise ValueError("amount or payer does not match")
        if not receipt or len(receipt) > 40:
            raise ValueError("receipt missing")
        duplicate = db.query(OrganizationRegistrationOrder).filter(
            OrganizationRegistrationOrder.mpesa_receipt_number == receipt,
            OrganizationRegistrationOrder.id != order.id,
        ).first()
        existing_provider_receipt = db.query(MpesaPaymentIntent).filter_by(mpesa_receipt_number=receipt).first()
        if duplicate or existing_provider_receipt:
            raise ValueError("receipt already used")
    except Exception:
        order.payment_status = "exception"
        order.result_description = "Successful M-Pesa callback failed amount, phone or receipt validation."
        db.commit()
        return True

    user = db.get(User, order.user_id)
    organization = db.get(Organization, order.organization_id)
    subscription = db.get(OrganizationSubscription, order.subscription_id)
    if not user or not organization or not subscription:
        order.payment_status = "exception"
        order.result_description = "Registration records could not be reconciled."
        db.commit()
        return True
    set_verified_user_context(db, user.id)
    now = datetime.now(timezone.utc)
    order.payment_status = "paid"
    order.mpesa_receipt_number = receipt
    order.paid_at = now
    order.result_description = "M-Pesa payment confirmed."
    subscription.status = "active"
    subscription.starts_at = now
    if subscription.billing_interval == "annual":
        try:
            subscription.ends_at = now.replace(year=now.year + 1)
        except ValueError:
            subscription.ends_at = now.replace(year=now.year + 1, day=28)
    else:
        month_index = now.month
        year = now.year + month_index // 12
        month = month_index % 12 + 1
        import calendar
        subscription.ends_at = now.replace(year=year, month=month, day=min(now.day, calendar.monthrange(year, month)[1]))
    verification = db.query(EmailVerification).filter_by(user_id=user.id).order_by(EmailVerification.id.desc()).first()
    email_verified = bool(verification and verification.consumed_at is not None)
    company_review = db.query(Record).filter_by(
        organization_id=organization.id, module_key="customer-admin",
        record_type="company_verification", branch_id=None,
    ).order_by(Record.id.desc()).first()
    company_verified = bool(company_review and (company_review.data or {}).get("status") == "verified")
    if email_verified and company_verified:
        user.is_active = True
        organization.is_active = True
    request_hash = _hash(f"registration:{order.id}:{receipt}:{order.amount}")
    db.add(SubscriptionPayment(
        organization_id=organization.id, subscription_id=subscription.id,
        amount=order.amount, currency=order.currency, method="mpesa",
        external_reference=receipt, idempotency_key=f"registration-{order.id}",
        request_hash=request_hash, status="verified", verified_at=now,
        review_note="Provider-confirmed M-Pesa registration payment.", created_by=user.id,
    ))
    db.add(AuditEvent(actor_user_id=user.id, organization_id=organization.id,
        action="organization.registration.payment_confirmed", resource_type="organization_registration_order",
        resource_id=str(order.id), detail=f"receipt={receipt};amount={order.amount};currency={order.currency}"))
    db.commit()
    return True


