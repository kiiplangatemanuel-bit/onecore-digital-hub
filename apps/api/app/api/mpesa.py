"""Safaricom Daraja M-Pesa STK Push collections and B2C refunds.

Callbacks are unauthenticated by Safaricom; every callback URL therefore carries
a high-entropy one-time token whose SHA-256 hash is stored against its intent.
No payment is settled from the initiation response.
"""
import base64
import hashlib
import secrets
from datetime import date, datetime, timezone
from decimal import Decimal
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.database import get_db, SessionLocal
from app.core.models import (
    AuditEvent, Organization, MpesaPaymentIntent, MpesaRefundIntent, POSPayment,
    POSSale, POSRefund, POSReturn, HealthcareResource, Record, SchoolLearner,
)
from app.core.sacco_loan_models import (
    SaccoLoanApplication, SaccoLoanProduct, SaccoLoanDisbursement,
    SaccoLoanInstallment, SaccoLoanRepayment,
)
from app.core.sacco_models import SaccoFinancialTransaction, SaccoLedgerEntry, SaccoMember
from app.core.security import current_user, set_provider_callback_token_context, set_verified_organization_context, set_verified_branch_scope
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch
from app.services.organization_provider_runtime import require_organization_provider

router = APIRouter(prefix="/api/v1/integrations/mpesa", tags=["M-Pesa"])
CENT = Decimal("0.01")


def _lock_mpesa_receipt(db: Session, receipt: str) -> None:
    """Serialize allocation of a provider receipt across collections and refunds."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:receipt_key, 0))"),
            {"receipt_key": "onecore-mpesa-receipt:" + receipt.strip().upper()},
        )


def _mpesa_receipt_already_used(
    db: Session, receipt: str, *,
    exclude_payment_intent_id: int | None = None,
    exclude_refund_intent_id: int | None = None,
) -> bool:
    """Receipts are globally unique across both STK collection and B2C refund flows."""
    payment_query = db.query(MpesaPaymentIntent).filter(
        MpesaPaymentIntent.mpesa_receipt_number == receipt,
    )
    if exclude_payment_intent_id is not None:
        payment_query = payment_query.filter(MpesaPaymentIntent.id != exclude_payment_intent_id)
    if payment_query.first():
        return True
    refund_query = db.query(MpesaRefundIntent).filter(
        MpesaRefundIntent.mpesa_receipt_number == receipt,
    )
    if exclude_refund_intent_id is not None:
        refund_query = refund_query.filter(MpesaRefundIntent.id != exclude_refund_intent_id)
    return refund_query.first() is not None


def normalize_phone(value: str) -> str:
    digits = "".join(ch for ch in value if ch.isdigit())
    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    elif digits.startswith("7") or digits.startswith("1"):
        digits = "254" + digits
    if len(digits) != 12 or not digits.startswith("254") or digits[3] not in "17":
        raise ValueError("Use a valid Kenyan M-Pesa phone number, e.g. 2547XXXXXXXX")
    return digits


def stk_password(shortcode: str, passkey: str, timestamp: str) -> str:
    raw = f"{shortcode}{passkey}{timestamp}".encode()
    return base64.b64encode(raw).decode()


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")


def _enabled(db: Session, organization_id: int):
    if not settings.integration_mpesa_enabled:
        raise HTTPException(503, "M-Pesa merchant operations are disabled by the platform safety control")
    runtime = require_organization_provider(db, organization_id, "mpesa_daraja")
    config = runtime.config
    base_url = str(config.get("base_url") or "").strip().rstrip("/")
    callback_url = str(config.get("callback_url") or "").strip()
    transaction_type = str(config.get("transaction_type") or "CustomerPayBillOnline")
    if not base_url or not callback_url:
        raise HTTPException(503, "M-Pesa is awaiting company callback and endpoint configuration")
    provider = urlparse(base_url)
    if provider.scheme != "https" or provider.hostname not in {"sandbox.safaricom.co.ke", "api.safaricom.co.ke"}:
        raise HTTPException(503, "Daraja base URL must use the official HTTPS sandbox or production host")
    if provider.hostname == "api.safaricom.co.ke":
        raise HTTPException(503, "Live company M-Pesa transactions remain disabled pending certification and release approval")
    if not callback_url.startswith("https://"):
        raise HTTPException(503, "M-Pesa callback base URL must use public HTTPS")
    if transaction_type not in {"CustomerPayBillOnline", "CustomerBuyGoodsOnline"}:
        raise HTTPException(503, "M-Pesa transaction type must be CustomerPayBillOnline or CustomerBuyGoodsOnline")
    if transaction_type == "CustomerBuyGoodsOnline" and not str(config.get("till_number") or "").strip():
        raise HTTPException(503, "Company till_number is required for CustomerBuyGoodsOnline collections")
    return runtime

def _token(client: httpx.Client, runtime) -> str:
    credentials = runtime.credentials
    base_url = str(runtime.config["base_url"]).rstrip("/") + "/"
    response = client.get(
        urljoin(base_url, "oauth/v1/generate?grant_type=client_credentials"),
        auth=(credentials["consumer_key"], credentials["consumer_secret"]), timeout=20,
    )
    response.raise_for_status()
    token = response.json().get("access_token")
    if not token:
        raise HTTPException(502, "Daraja OAuth response did not contain an access token")
    return token


def _post(path: str, payload: dict, runtime) -> dict:
    try:
        with httpx.Client() as client:
            token = _token(client, runtime)
            response = client.post(
                urljoin(str(runtime.config["base_url"]).rstrip("/") + "/", path.lstrip("/")),
                json=payload, headers={"Authorization": f"Bearer {token}"}, timeout=30,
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

def _callback_url(runtime, path: str, token: str) -> str:
    base = str(runtime.config["callback_url"]).rstrip("/") + "/"
    return urljoin(base, f"{path.strip('/')}/{token}")


@router.post("/verify-connection")
def verify_daraja_connection(
    membership=Depends(active_membership),
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    """Verify Daraja OAuth connectivity without initiating a payment."""
    require_permission(membership, "manage")
    runtime = _enabled(db, membership.organization_id)
    try:
        with httpx.Client(timeout=20) as client:
            _token(client, runtime)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "Daraja connectivity verification failed") from exc
    host = urlparse(str(runtime.config["base_url"])).hostname or ""
    environment = "sandbox" if host == "sandbox.safaricom.co.ke" else "production"
    _audit(db, membership.organization_id, user.id, "integration.mpesa.connection_verified",
           "integration_provider", "mpesa", f"environment={environment};method=daraja_oauth")
    db.commit()
    return {
        "provider": "mpesa",
        "environment": environment,
        "connectivity_status": "verified",
        "verification_method": "Daraja client-credentials OAuth",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "payment_initiated": False,
    }


class STKPushIn(BaseModel):
    phone_number: str = Field(min_length=9, max_length=20)


class B2CRefundIn(BaseModel):
    phone_number: str = Field(min_length=9, max_length=20)


class HealthcareInvoiceSTKPushIn(BaseModel):
    phone_number: str = Field(min_length=9, max_length=20)
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)


class SaccoLoanSTKPushIn(BaseModel):
    phone_number: str = Field(min_length=9, max_length=20)
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)


def _b2c_retry_is_blocked(status: str) -> bool:
    """Never re-submit a payout whose provider outcome may be unknown."""
    return status in {"initiating", "pending", "success", "unknown", "timeout", "exception"}


def _audit(db, org_id, actor_id, action, resource_type, resource_id, detail):
    db.add(AuditEvent(
        organization_id=org_id, actor_user_id=actor_id, action=action,
        resource_type=resource_type, resource_id=str(resource_id), detail=detail,
    ))


@router.post("/pos/sales/{sale_id}/payments/{payment_id}/stk-push")
def initiate_stk_push(sale_id: int, payment_id: int, payload: STKPushIn,
                      membership=Depends(active_membership), user=Depends(current_user),
                      db: Session = Depends(get_db)):
    require_permission(membership, "create")
    runtime = _enabled(db, membership.organization_id)
    sale = db.query(POSSale).filter_by(
        id=sale_id, organization_id=membership.organization_id, status="posted"
    ).first()
    if not sale or not can_access_branch(membership, sale.branch_id):
        raise HTTPException(404, "POS sale not found")
    base_currency = db.query(Organization.currency).filter_by(id=membership.organization_id).scalar()
    if sale.currency != "KES" or base_currency != "KES":
        raise HTTPException(422, "M-Pesa STK Push requires both POS sale and organization base currency to be KES")
    payment = db.query(POSPayment).filter_by(
        id=payment_id, organization_id=membership.organization_id,
        sale_id=sale.id, method="mpesa",
    ).with_for_update().first()
    if not payment:
        raise HTTPException(404, "M-Pesa tender allocation not found")
    existing = db.query(MpesaPaymentIntent).filter_by(
        organization_id=membership.organization_id, payment_id=payment.id
    ).order_by(MpesaPaymentIntent.id.desc()).first()
    if existing and existing.status in {"initiating", "pending", "success", "unknown"}:
        return {"intent_id": existing.id, "status": existing.status,
                "checkout_request_id": existing.checkout_request_id,
                "message": "An M-Pesa request already exists for this tender"}
    amount = Decimal(str(payment.amount))
    if amount != amount.quantize(Decimal("1")):
        raise HTTPException(422, "Daraja STK Push accepts whole KES amounts; split or adjust the tender to whole shillings")
    try:
        phone = normalize_phone(payload.phone_number)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    timestamp = _timestamp()
    callback_token = secrets.token_urlsafe(32)
    if existing:
        intent = existing
        intent.phone_number = phone
        intent.amount = amount
        intent.callback_token_hash = hashlib.sha256(callback_token.encode()).hexdigest()
        intent.checkout_request_id = None
        intent.merchant_request_id = ""
        intent.result_code = ""
        intent.result_description = ""
        intent.mpesa_receipt_number = ""
        intent.completed_at = None
        intent.status = "initiating"
    else:
        intent = MpesaPaymentIntent(
            organization_id=membership.organization_id, branch_id=sale.branch_id,
            payment_id=payment.id, phone_number=phone, amount=amount,
            callback_token_hash=hashlib.sha256(callback_token.encode()).hexdigest(),
            status="initiating",
        )
        db.add(intent)
    db.flush()
    # Persist before the network call to avoid duplicate charges after a timeout.
    db.commit()
    shortcode = runtime.credentials["shortcode"]
    try:
        response = _post("mpesa/stkpush/v1/processrequest", {
        "BusinessShortCode": shortcode,
        "Password": stk_password(shortcode, runtime.credentials["passkey"], timestamp),
        "Timestamp": timestamp, "TransactionType": str(runtime.config.get("transaction_type") or "CustomerPayBillOnline"),
        "Amount": int(amount), "PartyA": phone, "PartyB": shortcode,
        "PhoneNumber": phone, "CallBackURL": _callback_url(runtime, "stk", callback_token),
        "AccountReference": f"OC-{sale.id}"[:12],
        "TransactionDesc": f"OneCore POS sale {sale.id}"[:13],
        }, runtime)
    except HTTPException as exc:
        if intent.status not in {"success", "failed", "exception"}:
            intent.status = "unknown" if exc.status_code == 503 else "failed"
            intent.result_description = str(exc.detail)[:500]
        db.commit()
        raise
    if response.get("ResponseCode") != "0" or not response.get("CheckoutRequestID"):
        if intent.status == "success" and intent.checkout_request_id:
            return {"intent_id": intent.id, "status": "success",
                    "checkout_request_id": intent.checkout_request_id,
                    "message": "Payment was confirmed by the provider callback"}
        intent.status = "failed"
        intent.result_description = str(response.get("ResponseDescription") or response.get("errorMessage") or "Daraja did not accept STK request")[:500]
        db.commit()
        raise HTTPException(502, intent.result_description)
    intent.merchant_request_id = str(response.get("MerchantRequestID") or "")[:100]
    response_checkout_id = str(response["CheckoutRequestID"])
    if intent.status == "success" and intent.checkout_request_id:
        return {"intent_id": intent.id, "status": "success",
                "checkout_request_id": intent.checkout_request_id,
                "message": "Payment was confirmed by the provider callback"}
    if intent.checkout_request_id and intent.checkout_request_id != response_checkout_id:
        intent.status = "exception"
        intent.result_description = "Daraja initiation response does not match the callback-bound checkout request"
        db.commit()
        raise HTTPException(502, intent.result_description)
    intent.checkout_request_id = response_checkout_id[:100]
    if intent.status == "initiating":
        intent.status = "pending"
    if intent.status != "success":
        payment.status = "unsettled"
    _audit(db, membership.organization_id, user.id, "mpesa.stk.initiated",
           "pos_payment", payment.id, f"intent:{intent.id};amount:{amount};phone:{phone[-4:]}")
    db.commit()
    return {"intent_id": intent.id, "status": intent.status,
            "checkout_request_id": intent.checkout_request_id,
            "customer_message": response.get("CustomerMessage", "Check your phone to complete M-Pesa payment")}



@router.post("/healthcare/invoices/{invoice_id}/stk-push", status_code=202)
def initiate_healthcare_invoice_stk_push(
    invoice_id: int, payload: HealthcareInvoiceSTKPushIn,
    membership=Depends(active_membership), user=Depends(current_user),
    db: Session = Depends(get_db),
):
    """Request a provider-confirmed partial or full payment against an open hospital invoice."""
    from app.api.healthcare_hospital import _need, _payload
    require_permission(membership, "create")
    runtime = _enabled(db, membership.organization_id)
    invoice = db.query(HealthcareResource).filter(
        HealthcareResource.id == invoice_id,
        HealthcareResource.organization_id == membership.organization_id,
        HealthcareResource.resource_type.in_(("invoice", "pharmacy_invoice")),
    ).with_for_update().first()
    if not invoice or not can_access_branch(membership, invoice.branch_id):
        raise HTTPException(404, "Hospital invoice not found")
    _need(db, membership, user, "billing.manage", invoice.branch_id)
    base_currency = db.query(Organization.currency).filter_by(
        id=membership.organization_id
    ).scalar()
    if invoice.currency != "KES" or base_currency != "KES":
        raise HTTPException(422, "M-Pesa invoice payments require KES invoice and organization currency")
    invoice_data = _payload(invoice)
    balance = Decimal(str(invoice_data.get("balance", invoice.amount or "0"))).quantize(CENT)
    amount = Decimal(str(payload.amount)).quantize(CENT)
    if invoice.status not in {"issued", "partially_paid", "unpaid"} or balance <= 0:
        raise HTTPException(409, "Invoice has no outstanding balance")
    if amount > balance:
        raise HTTPException(422, "Requested payment exceeds the outstanding invoice balance")
    if amount != amount.quantize(Decimal("1")):
        raise HTTPException(422, "Daraja STK Push accepts whole KES amounts only")
    try:
        phone = normalize_phone(payload.phone_number)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    active = db.query(MpesaPaymentIntent).filter(
        MpesaPaymentIntent.organization_id == membership.organization_id,
        MpesaPaymentIntent.healthcare_invoice_id == invoice.id,
        MpesaPaymentIntent.status.in_(("initiating", "pending", "unknown")),
    ).order_by(MpesaPaymentIntent.id.desc()).with_for_update().first()
    if active:
        return {"intent_id": active.id, "status": active.status,
                "checkout_request_id": active.checkout_request_id,
                "message": "An M-Pesa request is already active for this invoice; reconcile it before retrying"}

    callback_token = secrets.token_urlsafe(32)
    intent = MpesaPaymentIntent(
        organization_id=membership.organization_id, branch_id=invoice.branch_id,
        healthcare_invoice_id=invoice.id, payment_id=None,
        requested_by=user.id, phone_number=phone, amount=amount,
        callback_token_hash=hashlib.sha256(callback_token.encode()).hexdigest(),
        status="initiating",
    )
    db.add(intent)
    db.flush()
    db.commit()

    shortcode = runtime.credentials["shortcode"]
    timestamp = _timestamp()
    try:
        response = _post("mpesa/stkpush/v1/processrequest", {
            "BusinessShortCode": shortcode,
            "Password": stk_password(shortcode, runtime.credentials["passkey"], timestamp),
            "Timestamp": timestamp, "TransactionType": str(runtime.config.get("transaction_type") or "CustomerPayBillOnline"),
            "Amount": int(amount), "PartyA": phone, "PartyB": shortcode,
            "PhoneNumber": phone, "CallBackURL": _callback_url(runtime, "stk", callback_token),
            "AccountReference": f"OC-H{invoice.id}"[:12],
            "TransactionDesc": f"Hospital invoice {invoice.id}"[:13],
        }, runtime)
    except HTTPException as exc:
        if intent.status not in {"success", "failed", "exception"}:
            intent.status = "unknown" if exc.status_code == 503 else "failed"
            intent.result_description = str(exc.detail)[:500]
        db.commit()
        raise
    if response.get("ResponseCode") != "0" or not response.get("CheckoutRequestID"):
        if intent.status == "success" and intent.checkout_request_id:
            return {"intent_id": intent.id, "status": "success",
                    "checkout_request_id": intent.checkout_request_id}
        intent.status = "failed"
        intent.result_description = str(response.get("ResponseDescription") or
                                         response.get("errorMessage") or
                                         "Daraja did not accept STK request")[:500]
        db.commit()
        raise HTTPException(502, intent.result_description)
    response_checkout_id = str(response["CheckoutRequestID"])
    response_merchant_id = str(response.get("MerchantRequestID") or "")
    if (intent.merchant_request_id and response_merchant_id
            and intent.merchant_request_id != response_merchant_id):
        intent.status = "exception"
        intent.result_description = "Daraja initiation response does not match callback-bound merchant request"
        db.commit()
        raise HTTPException(502, intent.result_description)
    if intent.checkout_request_id and intent.checkout_request_id != response_checkout_id:
        intent.status = "exception"
        intent.result_description = "Daraja initiation response does not match callback-bound checkout request"
        db.commit()
        raise HTTPException(502, intent.result_description)
    intent.checkout_request_id = response_checkout_id[:100]
    if response_merchant_id:
        intent.merchant_request_id = response_merchant_id[:100]
    if intent.status == "initiating":
        intent.status = "pending"
    _audit(db, membership.organization_id, user.id, "mpesa.healthcare.stk.initiated",
           "healthcare_invoice", invoice.id,
           f"intent:{intent.id};amount:{amount};phone:{phone[-4:]}")
    db.commit()
    return {"intent_id": intent.id, "status": intent.status,
            "checkout_request_id": intent.checkout_request_id,
            "customer_message": response.get("CustomerMessage",
                                               "Check your phone to complete M-Pesa payment")}





@router.post("/school/fees/payments/{payment_id}/stk-push", status_code=202)
def initiate_school_fee_stk_push(
    payment_id: int, payload: STKPushIn,
    membership=Depends(active_membership), user=Depends(current_user),
    db: Session = Depends(get_db),
):
    """Initiate a school fee collection; only the token-bound callback confirms payment."""
    is_guardian = str(getattr(membership, "role", "")).lower() == "guardian"
    require_permission(membership, "read" if is_guardian else "create")
    payment = db.query(Record).filter_by(
        id=payment_id, organization_id=membership.organization_id,
        module_key="school_advanced", record_type="fee_payment",
    ).with_for_update().first()
    if not payment or not can_access_branch(membership, payment.branch_id):
        raise HTTPException(404, "School fee payment not found")
    data = dict(payment.data or {})
    if is_guardian:
        links = db.query(Record).filter_by(
            organization_id=membership.organization_id,
            module_key="school_advanced",
            record_type="guardian_link",
        ).all()
        learner_id = int(data.get("learner_id") or 0)
        if (payment.created_by != user.id or not any(
            (link.data or {}).get("active")
            and int((link.data or {}).get("guardian_user_id", 0)) == int(user.id)
            and int((link.data or {}).get("learner_id", 0)) == learner_id
            and "fees" in set((link.data or {}).get("permissions", []))
            for link in links
        )):
            raise HTTPException(404, "School fee payment not found")
    if data.get("method") != "mpesa" or data.get("status") != "pending_verification":
        raise HTTPException(409, "Only pending M-Pesa school fee receipts can be submitted to Daraja")
    learner = db.query(SchoolLearner).filter_by(
        id=int(data.get("learner_id") or 0),
        organization_id=membership.organization_id,
    ).first()
    branch_id = payment.branch_id or data.get("branch_id") or (learner.branch_id if learner else None)
    if not learner or not branch_id or learner.branch_id != branch_id:
        raise HTTPException(409, "M-Pesa school fee collections require a learner assigned to an active branch")
    if not can_access_branch(membership, branch_id):
        raise HTTPException(404, "School fee payment not found")
    runtime = _enabled(db, membership.organization_id)
    base_currency = db.query(Organization.currency).filter_by(
        id=membership.organization_id
    ).scalar()
    if base_currency != "KES":
        raise HTTPException(422, "M-Pesa school fee collections require KES organization currency")
    amount = Decimal(str(data.get("amount", "0"))).quantize(CENT)
    if amount <= 0 or amount != amount.quantize(Decimal("1")):
        raise HTTPException(422, "Daraja school fee collections require a positive whole-KES amount")
    active = db.query(MpesaPaymentIntent).filter(
        MpesaPaymentIntent.organization_id == membership.organization_id,
        MpesaPaymentIntent.school_fee_payment_id == payment.id,
        MpesaPaymentIntent.status.in_(("initiating", "pending", "success", "unknown")),
    ).order_by(MpesaPaymentIntent.id.desc()).with_for_update().first()
    if active:
        return {
            "intent_id": active.id, "status": active.status,
            "checkout_request_id": active.checkout_request_id,
            "message": "A provider request already exists for this school fee receipt; reconcile it before retrying",
        }
    try:
        phone = normalize_phone(payload.phone_number)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    callback_token = secrets.token_urlsafe(32)
    intent = MpesaPaymentIntent(
        organization_id=membership.organization_id, branch_id=str(branch_id),
        school_fee_payment_id=payment.id, requested_by=user.id,
        phone_number=phone, amount=amount,
        callback_token_hash=hashlib.sha256(callback_token.encode()).hexdigest(),
        status="initiating",
    )
    db.add(intent)
    db.flush()
    data.update({
        "provider_intent_id": intent.id,
        "provider_status": "initiating",
        "provider_phone_last_four": phone[-4:],
    })
    payment.data = data
    db.commit()
    shortcode = runtime.credentials["shortcode"]
    timestamp = _timestamp()
    try:
        response = _post("mpesa/stkpush/v1/processrequest", {
            "BusinessShortCode": shortcode,
            "Password": stk_password(shortcode, runtime.credentials["passkey"], timestamp),
            "Timestamp": timestamp,
            "TransactionType": str(runtime.config.get("transaction_type") or "CustomerPayBillOnline"),
            "Amount": int(amount), "PartyA": phone,
            "PartyB": str(runtime.config.get("till_number") or shortcode),
            "PhoneNumber": phone,
            "CallBackURL": _callback_url(runtime, "stk", callback_token),
            "AccountReference": f"OC-S{payment.id}"[:12],
            "TransactionDesc": f"School fee {payment.id}"[:13],
        }, runtime)
    except HTTPException as exc:
        db.refresh(intent)
        if intent.status == "success":
            db.refresh(payment)
            return {"intent_id": intent.id, "status": "success", "message": "Daraja callback confirmed the school collection"}
        if intent.status not in {"failed", "exception"}:
            intent.status = "unknown" if exc.status_code == 503 else "failed"
            intent.result_description = str(exc.detail)[:500]
        db.refresh(payment)
        data = dict(payment.data or {})
        if data.get("provider_status") != "confirmed":
            data.update(provider_status=intent.status, provider_error=intent.result_description)
            payment.data = data
        db.commit()
        raise
    if response.get("ResponseCode") != "0" or not response.get("CheckoutRequestID"):
        db.refresh(intent)
        if intent.status == "success":
            db.refresh(payment)
            return {"intent_id": intent.id, "status": "success", "message": "Daraja callback confirmed the school collection"}
        if intent.status not in {"failed", "exception"}:
            intent.status = "failed"
            intent.result_description = str(
                response.get("ResponseDescription") or response.get("errorMessage")
                or "Daraja did not accept the school fee STK request"
            )[:500]
        db.refresh(payment)
        data = dict(payment.data or {})
        if data.get("provider_status") != "confirmed":
            data.update(provider_status=intent.status, provider_error=intent.result_description)
            payment.data = data
        db.commit()
        raise HTTPException(502, intent.result_description)
    db.refresh(intent)
    intent.checkout_request_id = str(response["CheckoutRequestID"])[:100]
    intent.merchant_request_id = str(response.get("MerchantRequestID") or "")[:100]
    if intent.status == "initiating":
        intent.status = "pending"
    # A callback can arrive before the provider initiation request returns.
    # Re-read and merge so this response never overwrites receipt evidence.
    db.refresh(payment)
    data = dict(payment.data or {})
    if data.get("provider_status") != "confirmed":
        data["provider_status"] = intent.status
    data.update({
        "provider_intent_id": intent.id,
        "provider_phone_last_four": phone[-4:],
        "provider_checkout_request_id": intent.checkout_request_id,
        "provider_merchant_request_id": intent.merchant_request_id,
    })
    payment.data = data
    _audit(db, membership.organization_id, user.id, "school.fee.mpesa.stk.initiated",
           "fee_payment", payment.id, f"intent:{intent.id};amount:{amount};phone:{phone[-4:]}")
    db.commit()
    return {
        "intent_id": intent.id, "status": intent.status,
        "checkout_request_id": intent.checkout_request_id,
        "customer_message": response.get("CustomerMessage", "Check your phone to complete M-Pesa payment"),
    }


@router.post("/sacco/members/{member_id}/savings/stk-push", status_code=202)
def initiate_sacco_savings_stk_push(
    member_id: int, payload: SaccoLoanSTKPushIn,
    membership=Depends(active_membership), user=Depends(current_user),
    db: Session = Depends(get_db),
):
    """Collect a savings deposit; only the validated Daraja callback posts the member ledger."""
    from app.api.sacco import _require_sacco_permission, _member_for_membership
    _require_sacco_permission(membership, "deposit")
    runtime = _enabled(db, membership.organization_id)
    member = _member_for_membership(db, membership, member_id, for_update=True)
    if member.status != "active" or not member.branch_id:
        raise HTTPException(409, "An active member assigned to an active branch is required")
    base_currency = db.query(Organization.currency).filter_by(
        id=membership.organization_id
    ).scalar()
    if base_currency != "KES":
        raise HTTPException(422, "SACCO M-Pesa savings collections require KES organization currency")
    amount = Decimal(str(payload.amount)).quantize(CENT)
    if amount != amount.quantize(Decimal("1")):
        raise HTTPException(422, "Daraja STK Push accepts whole KES amounts only")
    active = db.query(MpesaPaymentIntent).filter(
        MpesaPaymentIntent.organization_id == membership.organization_id,
        MpesaPaymentIntent.sacco_financial_transaction_id.isnot(None),
        MpesaPaymentIntent.status.in_(("initiating", "pending", "unknown")),
    ).join(
        SaccoFinancialTransaction,
        SaccoFinancialTransaction.id == MpesaPaymentIntent.sacco_financial_transaction_id,
    ).filter(
        SaccoFinancialTransaction.member_id == member.id,
    ).order_by(MpesaPaymentIntent.id.desc()).with_for_update().first()
    if active:
        return {"intent_id": active.id, "status": active.status,
                "checkout_request_id": active.checkout_request_id,
                "message": "An M-Pesa savings request is already active; reconcile it before retrying"}
    try:
        phone = normalize_phone(payload.phone_number)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    callback_token = secrets.token_urlsafe(32)
    idem = "mpesa-savings-" + secrets.token_urlsafe(24)
    fingerprint = hashlib.sha256(
        f"{member.id}|savings|deposit|{amount:.2f}|KES|{idem}".encode()
    ).hexdigest()
    transaction = SaccoFinancialTransaction(
        organization_id=membership.organization_id, member_id=member.id,
        branch_id=member.branch_id, account_type="savings",
        transaction_type="deposit", amount=amount, currency="KES",
        reference="Awaiting provider confirmation", status="pending_approval",
        idempotency_key=idem, request_fingerprint=fingerprint, created_by=user.id,
    )
    db.add(transaction)
    db.flush()
    intent = MpesaPaymentIntent(
        organization_id=membership.organization_id, branch_id=member.branch_id,
        payment_id=None, healthcare_invoice_id=None, sacco_loan_application_id=None,
        sacco_financial_transaction_id=transaction.id, requested_by=user.id,
        phone_number=phone, amount=amount,
        callback_token_hash=hashlib.sha256(callback_token.encode()).hexdigest(),
        status="initiating",
    )
    db.add(intent)
    try:
        db.flush()
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A duplicate M-Pesa savings request was detected; reconcile before retrying")

    timestamp = _timestamp()
    shortcode = runtime.credentials["shortcode"]
    try:
        response = _post("mpesa/stkpush/v1/processrequest", {
            "BusinessShortCode": shortcode,
            "Password": stk_password(shortcode, runtime.credentials["passkey"], timestamp),
            "Timestamp": timestamp, "TransactionType": str(runtime.config.get("transaction_type") or "CustomerPayBillOnline"),
            "Amount": int(amount), "PartyA": phone, "PartyB": shortcode,
            "PhoneNumber": phone, "CallBackURL": _callback_url(runtime, "stk", callback_token),
            "AccountReference": f"OC-SV{member.id}"[:12],
            "TransactionDesc": f"SACCO savings {member.id}"[:13],
        }, runtime)
    except HTTPException as exc:
        if intent.status not in {"success", "failed", "exception"}:
            intent.status = "unknown" if exc.status_code == 503 else "failed"
            intent.result_description = str(exc.detail)[:500]
        db.commit()
        raise
    if response.get("ResponseCode") != "0" or not response.get("CheckoutRequestID"):
        if intent.status == "success" and intent.checkout_request_id:
            return {"intent_id": intent.id, "status": "success",
                    "checkout_request_id": intent.checkout_request_id}
        intent.status = "failed"
        intent.result_description = str(
            response.get("ResponseDescription") or response.get("errorMessage")
            or "Daraja did not accept STK request"
        )[:500]
        transaction.status = "rejected"
        transaction.decision_note = "Provider did not accept the collection request"
        db.commit()
        raise HTTPException(502, intent.result_description)
    checkout_id = str(response["CheckoutRequestID"])
    merchant_id = str(response.get("MerchantRequestID") or "")
    if ((intent.checkout_request_id and intent.checkout_request_id != checkout_id)
            or (intent.merchant_request_id and merchant_id
                and intent.merchant_request_id != merchant_id)):
        intent.status = "exception"
        intent.result_description = "Daraja initiation response conflicts with callback-bound request identifiers"
        db.commit()
        raise HTTPException(502, intent.result_description)
    intent.checkout_request_id = checkout_id[:100]
    if merchant_id:
        intent.merchant_request_id = merchant_id[:100]
    if intent.status == "initiating":
        intent.status = "pending"
    _audit(db, membership.organization_id, user.id, "mpesa.sacco_savings.stk.initiated",
           "sacco_financial_transaction", transaction.id,
           f"intent:{intent.id};amount:{amount};phone:{phone[-4:]}")
    db.commit()
    return {"intent_id": intent.id, "status": intent.status,
            "checkout_request_id": intent.checkout_request_id,
            "customer_message": response.get("CustomerMessage",
                                               "Check your phone to complete M-Pesa payment")}





@router.post("/sacco/loan-applications/{application_id}/stk-push", status_code=202)
def initiate_sacco_loan_stk_push(
    application_id: int, payload: SaccoLoanSTKPushIn,
    membership=Depends(active_membership), user=Depends(current_user),
    db: Session = Depends(get_db),
):
    """Initiate Daraja STK for an active SACCO loan; callback creates evidence for independent review."""
    from app.api.sacco_loans import (
        _require_permission, _application_for_membership, _product_for_application,
    )
    _require_permission(membership, "request_repayment")
    runtime = _enabled(db, membership.organization_id)
    application = _application_for_membership(db, membership, application_id, for_update=True)
    if application.status != "active":
        raise HTTPException(409, "Only active loans can receive repayments")
    if not application.branch_id:
        raise HTTPException(409, "Assign the SACCO loan to an active branch before initiating M-Pesa repayment")
    if user.id in {application.created_by, application.assessed_by, application.decided_by}:
        raise HTTPException(403, "The loan creator, assessor or credit approver cannot initiate repayment evidence")
    product = _product_for_application(db, membership, application)
    base_currency = db.query(Organization.currency).filter_by(
        id=membership.organization_id
    ).scalar()
    if product.currency != "KES" or base_currency != "KES":
        raise HTTPException(422, "SACCO M-Pesa repayments require a KES loan product and organization")
    disbursement = db.query(SaccoLoanDisbursement).filter_by(
        organization_id=membership.organization_id,
        application_id=application.id, status="verified",
    ).first()
    if not disbursement:
        raise HTTPException(409, "Verified loan disbursement is required before repayment")
    value_date = datetime.now(ZoneInfo('Africa/Nairobi')).date()
    if value_date < disbursement.value_date:
        raise HTTPException(409, "Current date precedes the verified disbursement date")
    due_rows = db.query(SaccoLoanInstallment).filter(
        SaccoLoanInstallment.organization_id == membership.organization_id,
        SaccoLoanInstallment.application_id == application.id,
        SaccoLoanInstallment.due_date <= value_date,
        SaccoLoanInstallment.status.in_(("projected", "due", "overdue", "partially_paid")),
    ).order_by(SaccoLoanInstallment.due_date, SaccoLoanInstallment.installment_number).with_for_update().all()
    due_outstanding = sum(
        (row.total_due - row.principal_paid - row.interest_paid for row in due_rows),
        Decimal("0.00"),
    )
    amount = Decimal(str(payload.amount)).quantize(CENT)
    if amount != amount.quantize(Decimal("1")):
        raise HTTPException(422, "Daraja STK Push accepts whole KES amounts only")
    if due_outstanding <= 0:
        raise HTTPException(409, "No contractual installment balance is currently due")
    if amount > due_outstanding:
        raise HTTPException(422, "Payment exceeds installments currently due; advance and early-settlement payments are disabled")
    pending_receipt = db.query(SaccoLoanRepayment).filter_by(
        organization_id=membership.organization_id,
        application_id=application.id, status="pending_verification",
    ).first()
    if pending_receipt:
        raise HTTPException(409, "A repayment is already awaiting independent verification")
    active = db.query(MpesaPaymentIntent).filter(
        MpesaPaymentIntent.organization_id == membership.organization_id,
        MpesaPaymentIntent.sacco_loan_application_id == application.id,
        MpesaPaymentIntent.status.in_(("initiating", "pending", "unknown")),
    ).order_by(MpesaPaymentIntent.id.desc()).with_for_update().first()
    if active:
        return {"intent_id": active.id, "status": active.status,
                "checkout_request_id": active.checkout_request_id,
                "message": "An M-Pesa request is already active; reconcile it before retrying"}
    try:
        phone = normalize_phone(payload.phone_number)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    callback_token = secrets.token_urlsafe(32)
    intent = MpesaPaymentIntent(
        organization_id=membership.organization_id, branch_id=application.branch_id,
        payment_id=None, healthcare_invoice_id=None,
        sacco_loan_application_id=application.id, requested_by=user.id,
        phone_number=phone, amount=amount,
        callback_token_hash=hashlib.sha256(callback_token.encode()).hexdigest(),
        status="initiating",
    )
    db.add(intent)
    try:
        db.flush()
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Another M-Pesa repayment request is already active for this loan")
    shortcode = runtime.credentials["shortcode"]
    timestamp = _timestamp()
    try:
        response = _post("mpesa/stkpush/v1/processrequest", {
            "BusinessShortCode": shortcode,
            "Password": stk_password(shortcode, runtime.credentials["passkey"], timestamp),
            "Timestamp": timestamp, "TransactionType": str(runtime.config.get("transaction_type") or "CustomerPayBillOnline"),
            "Amount": int(amount), "PartyA": phone, "PartyB": shortcode,
            "PhoneNumber": phone, "CallBackURL": _callback_url(runtime, "stk", callback_token),
            "AccountReference": f"OC-S{application.id}"[:12],
            "TransactionDesc": f"SACCO loan {application.id}"[:13],
        }, runtime)
    except HTTPException as exc:
        if intent.status not in {"success", "failed", "exception"}:
            intent.status = "unknown" if exc.status_code == 503 else "failed"
            intent.result_description = str(exc.detail)[:500]
        db.commit()
        raise
    if response.get("ResponseCode") != "0" or not response.get("CheckoutRequestID"):
        if intent.status == "success" and intent.checkout_request_id:
            return {"intent_id": intent.id, "status": "success",
                    "checkout_request_id": intent.checkout_request_id}
        intent.status = "failed"
        intent.result_description = str(response.get("ResponseDescription") or
                                         response.get("errorMessage") or
                                         "Daraja did not accept STK request")[:500]
        db.commit()
        raise HTTPException(502, intent.result_description)
    checkout_id = str(response["CheckoutRequestID"])
    merchant_id = str(response.get("MerchantRequestID") or "")
    if ((intent.checkout_request_id and intent.checkout_request_id != checkout_id)
            or (intent.merchant_request_id and merchant_id
                and intent.merchant_request_id != merchant_id)):
        intent.status = "exception"
        intent.result_description = "Daraja initiation response conflicts with callback-bound request identifiers"
        db.commit()
        raise HTTPException(502, intent.result_description)
    intent.checkout_request_id = checkout_id[:100]
    if merchant_id:
        intent.merchant_request_id = merchant_id[:100]
    if intent.status == "initiating":
        intent.status = "pending"
    _audit(db, membership.organization_id, user.id, "mpesa.sacco_loan.stk.initiated",
           "sacco_loan_application", application.id,
           f"intent:{intent.id};amount:{amount};phone:{phone[-4:]}")
    db.commit()
    return {"intent_id": intent.id, "status": intent.status,
            "checkout_request_id": intent.checkout_request_id,
            "customer_message": response.get("CustomerMessage",
                                               "Check your phone to complete M-Pesa payment")}


def _stk_callback(db: Session, token: str, body: dict):
    digest = hashlib.sha256(token.encode()).hexdigest()
    set_provider_callback_token_context(db, digest)
    intent = db.query(MpesaPaymentIntent).filter_by(callback_token_hash=digest).with_for_update().first()
    if not intent:
        return False
    set_verified_organization_context(db, intent.organization_id)
    set_verified_branch_scope(db, intent.branch_id)
    callback = (body.get("Body") or {}).get("stkCallback") or {}
    checkout_id = str(callback.get("CheckoutRequestID") or "")
    callback_merchant_id = str(callback.get("MerchantRequestID") or "")
    if not checkout_id:
        return False
    if (intent.merchant_request_id and callback_merchant_id
            and callback_merchant_id != intent.merchant_request_id):
        return False
    if not intent.checkout_request_id and intent.status in {"initiating", "unknown"}:
        # The callback URL token securely binds the first callback if the STK
        # initiation response was lost after Safaricom accepted the request.
        intent.checkout_request_id = checkout_id[:100]
    elif checkout_id != str(intent.checkout_request_id or ""):
        return False
    if not intent.merchant_request_id and callback_merchant_id:
        intent.merchant_request_id = callback_merchant_id[:100]
    # A provider failure or quarantined callback is terminal for this token.
    # A replay must not turn a failed/exception intent into a paid transaction.
    if intent.status in {"success", "failed", "exception"}:
        return True
    code = callback.get("ResultCode")
    intent.result_code = str(code if code is not None else "")[:40]
    intent.result_description = str(callback.get("ResultDesc") or "")[:500]
    if str(code) == "0":
        items = ((callback.get("CallbackMetadata") or {}).get("Item") or [])
        metadata = {str(item.get("Name")): item.get("Value") for item in items if isinstance(item, dict)}
        try:
            if metadata.get("Amount") is None:
                raise ValueError("missing amount")
            raw_paid = Decimal(str(metadata["Amount"]))
            if not raw_paid.is_finite() or raw_paid <= 0 or raw_paid != raw_paid.quantize(CENT):
                raise ValueError("amount is not a positive exact cent value")
            paid = raw_paid
        except Exception:
            intent.status = "exception"
            intent.result_description = "Successful callback contained an invalid or missing amount"
            db.commit()
            return True
        callback_phone = metadata.get("PhoneNumber")
        try:
            phone_matches = callback_phone is not None and normalize_phone(str(callback_phone)) == intent.phone_number
        except ValueError:
            phone_matches = False
        if not phone_matches:
            intent.status = "exception"
            intent.result_description = "Callback phone number is missing or does not match the requested payer"
            db.commit()
            return True
        if paid != Decimal(str(intent.amount)).quantize(CENT):
            intent.status = "exception"
            intent.result_description = "Callback amount does not match requested tender"
            db.commit()
            return True
        receipt = str(metadata.get("MpesaReceiptNumber") or "")
        if not receipt or len(receipt) > 40:
            intent.status = "exception"
            intent.result_description = "Successful callback did not include a valid M-Pesa receipt number"
            db.commit()
            return True
        _lock_mpesa_receipt(db, receipt)
        if _mpesa_receipt_already_used(
            db, receipt, exclude_payment_intent_id=intent.id,
        ):
            intent.status = "exception"
            intent.result_description = "M-Pesa receipt number has already been applied to another payment"
            db.commit()
            return True
        if intent.sacco_financial_transaction_id is not None:
            transaction = db.query(SaccoFinancialTransaction).filter_by(
                id=intent.sacco_financial_transaction_id,
                organization_id=intent.organization_id,
            ).with_for_update().first()
            member = db.query(SaccoMember).filter_by(
                id=transaction.member_id if transaction else -1,
                organization_id=intent.organization_id,
                branch_id=intent.branch_id,
            ).with_for_update().first()
            if (not transaction or not member or member.status != "active"
                    or transaction.account_type != "savings"
                    or transaction.transaction_type != "deposit"
                    or transaction.status != "pending_approval"
                    or transaction.currency != "KES"
                    or transaction.amount != paid
                    or not intent.requested_by):
                intent.status = "exception"
                intent.result_description = "Linked SACCO savings transaction is invalid, already processed, or outside the callback tenant/branch"
                db.commit()
                return True
            transaction.reference = receipt[:120]
            transaction.status = "posted"
            transaction.decision_note = "Provider-confirmed Safaricom Daraja STK collection"
            db.add(SaccoLedgerEntry(
                organization_id=intent.organization_id, member_id=member.id,
                transaction_id=transaction.id, branch_id=member.branch_id,
                account_type="savings", signed_amount=paid, currency="KES",
                reference=receipt[:120], created_by=intent.requested_by,
            ))
            intent.mpesa_receipt_number = receipt[:40]
            intent.status = "success"
            intent.completed_at = datetime.now(timezone.utc)
            _audit(
                db, intent.organization_id, intent.requested_by,
                "sacco.savings.mpesa_collected", "sacco_financial_transaction",
                transaction.id, f"receipt={receipt};amount={paid:.2f};currency=KES",
            )
            db.commit()
            return True
        if intent.sacco_loan_application_id is not None:
            application = db.query(SaccoLoanApplication).filter_by(
                id=intent.sacco_loan_application_id,
                organization_id=intent.organization_id,
            ).with_for_update().first()
            if (not application or application.branch_id != intent.branch_id
                    or application.status != "active" or not intent.requested_by):
                intent.status = "exception"
                intent.result_description = "Linked SACCO loan is missing, inactive, outside the intent branch, or has no initiating user"
                db.commit()
                return True
            product = db.query(SaccoLoanProduct).filter_by(
                id=application.product_id,
                organization_id=intent.organization_id,
            ).first()
            disbursement = db.query(SaccoLoanDisbursement).filter_by(
                organization_id=intent.organization_id,
                application_id=application.id, status="verified",
            ).first()
            value_date = datetime.now(ZoneInfo('Africa/Nairobi')).date()
            if not product or product.currency != "KES" or not disbursement or value_date < disbursement.value_date:
                intent.status = "exception"
                intent.result_description = "SACCO loan currency or verified disbursement requirements are not satisfied"
                db.commit()
                return True
            receipt_reference = receipt.strip().upper()
            if len(receipt_reference) < 3:
                intent.status = "exception"
                intent.result_description = "M-Pesa receipt reference is invalid for SACCO repayment evidence"
                db.commit()
                return True
            duplicate_repayment = db.query(SaccoLoanRepayment).filter_by(
                organization_id=intent.organization_id,
                channel="mpesa", external_reference=receipt_reference,
            ).first()
            if duplicate_repayment:
                intent.status = "exception"
                intent.result_description = "M-Pesa receipt is already linked to a SACCO repayment"
                db.commit()
                return True
            pending_repayment = db.query(SaccoLoanRepayment).filter_by(
                organization_id=intent.organization_id,
                application_id=application.id, status="pending_verification",
            ).first()
            if pending_repayment:
                intent.status = "exception"
                intent.result_description = "Another SACCO repayment is awaiting independent verification"
                db.commit()
                return True
            due_rows = db.query(SaccoLoanInstallment).filter(
                SaccoLoanInstallment.organization_id == intent.organization_id,
                SaccoLoanInstallment.application_id == application.id,
                SaccoLoanInstallment.due_date <= value_date,
                SaccoLoanInstallment.status.in_(("projected", "due", "overdue", "partially_paid")),
            ).order_by(
                SaccoLoanInstallment.due_date,
                SaccoLoanInstallment.installment_number,
            ).with_for_update().all()
            due_outstanding = sum(
                (row.total_due - row.principal_paid - row.interest_paid for row in due_rows),
                Decimal("0.00"),
            )
            if paid <= 0 or paid > due_outstanding or paid != paid.quantize(Decimal("1")):
                intent.status = "exception"
                intent.result_description = "Confirmed M-Pesa amount is fractional or exceeds the SACCO loan installments currently due"
                db.commit()
                return True
            fingerprint_source = (
                f"{application.id}|{paid:.2f}|KES|mpesa|{receipt_reference}|"
                f"{value_date.isoformat()}|daraja:{intent.id}"
            )
            repayment = SaccoLoanRepayment(
                organization_id=intent.organization_id,
                application_id=application.id,
                amount=paid, currency="KES", channel="mpesa",
                external_reference=receipt_reference, value_date=value_date,
                status="pending_verification",
                request_note=f"Provider-confirmed Safaricom Daraja STK receipt; intent {intent.id}",
                requested_by=intent.requested_by,
                idempotency_key=f"mpesa-intent-{intent.id}",
                request_fingerprint=hashlib.sha256(fingerprint_source.encode()).hexdigest(),
            )
            db.add(repayment)
            try:
                db.flush()
            except IntegrityError:
                org_id, branch_id = intent.organization_id, intent.branch_id
                db.rollback()
                set_provider_callback_token_context(db, digest)
                set_verified_organization_context(db, org_id)
                set_verified_branch_scope(db, branch_id)
                intent = db.query(MpesaPaymentIntent).filter_by(
                    callback_token_hash=digest
                ).with_for_update().first()
                if intent and intent.status not in {"success", "failed", "exception"}:
                    intent.status = "exception"
                    intent.result_description = "SACCO repayment conflicts with an existing receipt or pending repayment"
                    db.commit()
                return True
            intent.mpesa_receipt_number = receipt_reference[:40]
            intent.status = "success"
            intent.completed_at = datetime.now(timezone.utc)
            _audit(db, intent.organization_id, intent.requested_by,
                   "mpesa.sacco_loan.stk.succeeded", "sacco_loan_repayment", repayment.id,
                   f"application:{application.id};receipt:{receipt_reference};amount:{paid};status:pending_verification")
            db.commit()
            return True
        if intent.healthcare_invoice_id is not None:
            from types import SimpleNamespace
            from app.api.healthcare_hospital import _payload, encrypt
            invoice = db.query(HealthcareResource).filter_by(
                id=intent.healthcare_invoice_id,
                organization_id=intent.organization_id,
            ).with_for_update().first()
            if (not invoice or invoice.resource_type not in {"invoice", "pharmacy_invoice"}
                    or invoice.branch_id != intent.branch_id):
                intent.status = "exception"
                intent.result_description = "Linked hospital invoice is missing or outside the callback tenant/branch"
                db.commit()
                return True
            invoice_data = _payload(invoice)
            balance = Decimal(str(invoice_data.get("balance", invoice.amount or "0"))).quantize(CENT)
            if paid <= 0 or paid > balance:
                intent.status = "exception"
                intent.result_description = "Confirmed M-Pesa amount exceeds the current invoice balance"
                db.commit()
                return True
            duplicate_payment = db.query(HealthcareResource).filter(
                HealthcareResource.organization_id == intent.organization_id,
                HealthcareResource.resource_type == "invoice_payment",
                HealthcareResource.external_key == receipt,
            ).first()
            if duplicate_payment:
                intent.status = "exception"
                intent.result_description = "M-Pesa receipt is already allocated to a hospital invoice payment"
                db.commit()
                return True
            patient_id = invoice.patient_id
            payment_data = {
                "invoice_id": invoice.id, "reference": receipt, "method": "mpesa",
                "paid_at": datetime.now(timezone.utc).isoformat(),
                "recorded_by": invoice.created_by, "provider": "safaricom_daraja",
                "provider_checkout_request_id": checkout_id,
            }
            actor_id = intent.requested_by or invoice.created_by
            payment = HealthcareResource(
                organization_id=intent.organization_id, branch_id=intent.branch_id,
                patient_id=patient_id, parent_id=invoice.id,
                resource_type="invoice_payment", external_key=receipt,
                idempotency_key=f"mpesa-intent-{intent.id}", status="posted",
                amount=paid, currency=invoice.currency,
                encrypted_payload=encrypt(payment_data),
                created_by=actor_id, updated_by=actor_id,
            )
            db.add(payment)
            db.flush()
            prior_paid = Decimal(str(invoice_data.get("paid_amount", "0.00"))).quantize(CENT)
            new_paid = prior_paid + paid
            new_balance = balance - paid
            invoice_data.update({"paid_amount": str(new_paid), "balance": str(new_balance)})
            invoice.encrypted_payload = encrypt(invoice_data)
            invoice.status = "paid" if new_balance == 0 else "partially_paid"
            invoice.updated_by = actor_id
            invoice.updated_at = datetime.now(timezone.utc)
            from app.services.healthcare_accounting import post_healthcare_general_ledger
            post_healthcare_general_ledger(
                db, SimpleNamespace(organization_id=intent.organization_id),
                SimpleNamespace(id=actor_id), payment, "payment", amount=paid,
            )
            intent.mpesa_receipt_number = receipt[:40]
            intent.status = "success"
            intent.completed_at = datetime.now(timezone.utc)
            _audit(db, intent.organization_id, actor_id,
                   "mpesa.healthcare.stk.succeeded", "invoice_payment", payment.id,
                   f"invoice:{invoice.id};receipt:{receipt};amount:{paid};balance:{new_balance}")
            db.commit()
            return True
        if intent.school_fee_payment_id is not None:
            payment = db.query(Record).filter_by(
                id=intent.school_fee_payment_id,
                organization_id=intent.organization_id,
                module_key="school_advanced", record_type="fee_payment",
            ).with_for_update().first()
            data = dict(payment.data or {}) if payment else {}
            learner = db.query(SchoolLearner).filter_by(
                id=int(data.get("learner_id") or 0),
                organization_id=intent.organization_id,
            ).first() if payment else None
            latest_school_intent = db.query(MpesaPaymentIntent).filter_by(
                organization_id=intent.organization_id,
                school_fee_payment_id=payment.id if payment else -1,
            ).order_by(MpesaPaymentIntent.id.desc()).first()
            if (not payment or not learner or not latest_school_intent or latest_school_intent.id != intent.id
                    or data.get("method") != "mpesa" or data.get("status") != "pending_verification"
                    or (payment.branch_id or learner.branch_id) != intent.branch_id
                    or Decimal(str(data.get("amount", "0"))).quantize(CENT) != paid or not receipt):
                intent.status = "exception"
                intent.result_description = "Linked school fee payment is invalid, already processed, or outside the callback tenant/branch"
                if payment:
                    data.update(provider_status="exception", provider_error=intent.result_description[:500])
                    payment.data = data
                _audit(db, intent.organization_id, intent.requested_by, "school.fee.mpesa.exception",
                       "fee_payment", intent.school_fee_payment_id, intent.result_description)
                db.commit()
                return True
            _lock_mpesa_receipt(db, receipt)
            if _mpesa_receipt_already_used(db, receipt, exclude_payment_intent_id=intent.id):
                intent.status = "exception"
                intent.result_description = "M-Pesa receipt number has already been applied to another collection or refund"
                data.update(provider_status="exception", provider_error=intent.result_description[:500])
                payment.data = data
                _audit(db, intent.organization_id, intent.requested_by, "school.fee.mpesa.duplicate_receipt",
                       "fee_payment", payment.id, f"receipt:{receipt}")
                db.commit()
                return True
            # A provider callback proves collection, not bank settlement; keep the receipt pending.
            data.update({
                "provider_intent_id": intent.id, "provider_receipt": receipt[:40],
                "verification_method": "daraja_stk_callback",
                "provider_status": "confirmed",
                "settlement_status": "awaiting_settlement_reconciliation",
                "provider_checkout_request_id": checkout_id[:100],
                "provider_confirmed_at": datetime.now(timezone.utc).isoformat(),
            })
            payment.data = data
            intent.mpesa_receipt_number = receipt[:40]
            intent.status = "success"
            intent.completed_at = datetime.now(timezone.utc)
            _audit(db, intent.organization_id, intent.requested_by,
                   "school.fee.mpesa.collected", "fee_payment", payment.id,
                   f"receipt:{receipt};amount:{paid};awaiting_settlement_reconciliation")
            db.commit()
            return True
        
        if intent.education_fee_payment_id is not None:
            from app.core.education_finance_models import EducationFeePayment
            from app.core.models import AccountingInvoice
            fee_payment = db.query(EducationFeePayment).filter_by(
                id=intent.education_fee_payment_id,
                organization_id=intent.organization_id,
            ).with_for_update().first()
            invoice = db.query(AccountingInvoice).filter_by(
                id=fee_payment.invoice_id if fee_payment else -1,
                organization_id=intent.organization_id,
                education_student_id=fee_payment.student_id if fee_payment else -1,
            ).with_for_update().first()
            latest_fee_intent = db.query(MpesaPaymentIntent).filter_by(
                organization_id=intent.organization_id,
                education_fee_payment_id=fee_payment.id if fee_payment else -1,
            ).order_by(MpesaPaymentIntent.id.desc()).first()
            if (not fee_payment or not invoice or not latest_fee_intent or latest_fee_intent.id != intent.id
                    or fee_payment.status != "pending_provider"
                    or fee_payment.branch_id != intent.branch_id
                    or invoice.branch_id != intent.branch_id
                    or Decimal(str(fee_payment.amount)).quantize(CENT) != paid
                    or invoice.status not in {"posted", "partially_paid"}
                    or Decimal(invoice.total) - Decimal(invoice.amount_paid) < paid):
                intent.status = "exception"
                intent.result_description = "Linked university fee payment or invoice is invalid, already processed, or outside the callback tenant/branch"
                db.commit()
                return True
            duplicate_fee_receipt = db.query(EducationFeePayment).filter(
                EducationFeePayment.organization_id == intent.organization_id,
                EducationFeePayment.provider_receipt == receipt,
                EducationFeePayment.id != fee_payment.id,
            ).first()
            if duplicate_fee_receipt:
                intent.status = "exception"
                intent.result_description = "M-Pesa receipt is already linked to another university fee payment"
                db.commit()
                return True
            fee_payment.provider_receipt = receipt[:40]
            fee_payment.status = "pending_verification"
            intent.mpesa_receipt_number = receipt[:40]
            intent.status = "success"
            intent.completed_at = datetime.now(timezone.utc)
            _audit(db, intent.organization_id, intent.requested_by,
                   "education.fee_payment.mpesa_collected", "education_fee_payment",
                   fee_payment.id, f"receipt={receipt};amount={paid:.2f};awaiting_settlement_reconciliation")
            db.commit()
            return True
        payment = db.query(POSPayment).filter_by(
            id=intent.payment_id, organization_id=intent.organization_id
        ).with_for_update().first()
        if not payment:
            return False
        duplicate_payment_receipt = db.query(POSPayment).filter(
            POSPayment.organization_id == intent.organization_id,
            POSPayment.method == "mpesa",
            POSPayment.provider_reference == receipt,
            POSPayment.id != payment.id,
        ).first()
        if duplicate_payment_receipt:
            intent.status = "exception"
            intent.result_description = "M-Pesa receipt is already allocated to another POS payment"
            db.commit()
            return True
        payment.status = "recorded"
        payment.provider_reference = receipt[:120]
        intent.mpesa_receipt_number = receipt[:40]
        intent.status = "success"
        intent.completed_at = datetime.now(timezone.utc)
        from app.api.accounting_pos import post_pos_source
        sale = db.query(POSSale).filter_by(id=payment.sale_id, organization_id=intent.organization_id).first()
        if not sale:
            return False
        link = post_pos_source(db, intent.organization_id, intent.branch_id,
                               "sale", sale.id, actor_user_id=sale.cashier_user_id)
        _audit(db, intent.organization_id, sale.cashier_user_id, "mpesa.stk.succeeded",
               "pos_payment", payment.id, f"receipt:{receipt};journal_link:{link.status}")
    else:
        intent.status = "failed"
        if intent.school_fee_payment_id is not None:
            payment = db.query(Record).filter_by(
                id=intent.school_fee_payment_id, organization_id=intent.organization_id,
                module_key="school_advanced", record_type="fee_payment",
            ).with_for_update().first()
            if payment:
                data = dict(payment.data or {})
                if data.get("status") == "pending_verification":
                    data.update(provider_status="failed", provider_error=intent.result_description[:500])
                    payment.data = data
            _audit(db, intent.organization_id, None, "school.fee.mpesa.failed",
                   "fee_payment", intent.school_fee_payment_id,
                   f"result_code:{intent.result_code};{intent.result_description}")
        if intent.education_fee_payment_id is not None:
            from app.core.education_finance_models import EducationFeePayment
            fee_payment = db.query(EducationFeePayment).filter_by(
                id=intent.education_fee_payment_id,
                organization_id=intent.organization_id,
            ).with_for_update().first()
            latest_fee_intent = db.query(MpesaPaymentIntent).filter_by(
                organization_id=intent.organization_id,
                education_fee_payment_id=fee_payment.id if fee_payment else -1,
            ).order_by(MpesaPaymentIntent.id.desc()).first()
            if fee_payment and latest_fee_intent and latest_fee_intent.id == intent.id and fee_payment.status == "pending_provider":
                fee_payment.status = "failed"
                fee_payment.verification_note = intent.result_description[:500]
        if intent.sacco_financial_transaction_id is not None:
            transaction = db.query(SaccoFinancialTransaction).filter_by(
                id=intent.sacco_financial_transaction_id,
                organization_id=intent.organization_id,
            ).with_for_update().first()
            if transaction and transaction.status == "pending_approval":
                transaction.status = "rejected"
                # Provider failure is an automated outcome, not a human approval.
                transaction.decision_note = "Provider reported that the M-Pesa collection failed"
            _audit(db, intent.organization_id, None,
                   "sacco.savings.mpesa_failed", "sacco_financial_transaction",
                   intent.sacco_financial_transaction_id,
                   f"result_code:{intent.result_code};{intent.result_description}")
        elif intent.sacco_loan_application_id is not None:
            _audit(db, intent.organization_id, None, "mpesa.sacco_loan.stk.failed",
                   "sacco_loan_application", intent.sacco_loan_application_id,
                   f"result_code:{intent.result_code};{intent.result_description}")
        elif intent.healthcare_invoice_id is not None:
            _audit(db, intent.organization_id, None, "mpesa.healthcare.stk.failed",
                   "healthcare_invoice", intent.healthcare_invoice_id,
                   f"result_code:{intent.result_code};{intent.result_description}")
        else:
            payment = db.query(POSPayment).filter_by(
                id=intent.payment_id, organization_id=intent.organization_id
            ).first()
            if payment:
                payment.status = "unsettled"
            _audit(db, intent.organization_id, None, "mpesa.stk.failed",
                   "pos_payment", intent.payment_id,
                   f"result_code:{intent.result_code};{intent.result_description}")
    db.commit()
    return True


@router.post("/callbacks/registration/{token}")
async def registration_stk_callback(token: str, request: Request):
    """Safaricom callback for first-time organization registration payments."""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid callback JSON")
    from app.api.organization_registration import _settle_registration_callback
    db = SessionLocal()
    try:
        if not _settle_registration_callback(db, token, body):
            raise HTTPException(404, "Unknown or mismatched registration payment callback")
        return {"ResultCode": 0, "ResultDesc": "Accepted"}
    finally:
        db.close()


@router.post("/callbacks/stk/{token}")
async def stk_callback(token: str, request: Request):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid callback JSON")
    db = SessionLocal()
    try:
        if not _stk_callback(db, token, body):
            raise HTTPException(404, "Unknown or mismatched M-Pesa callback")
        return {"ResultCode": 0, "ResultDesc": "Accepted"}
    finally:
        db.close()


@router.post("/pos/returns/{return_id}/refunds/{refund_id}/b2c")
def initiate_b2c_refund(return_id: int, refund_id: int, payload: B2CRefundIn,
                        membership=Depends(active_membership), user=Depends(current_user),
                        db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    runtime = _enabled(db, membership.organization_id)
    if not all((runtime.credentials.get("initiator_name"), runtime.credentials.get("security_credential"),
                runtime.config.get("b2c_result_url"), runtime.config.get("b2c_timeout_url"))):
        raise HTTPException(503, "M-Pesa B2C initiator, encrypted security credential and result/timeout URLs are required")
    if not str(runtime.config.get("b2c_result_url") or "").startswith("https://") or not str(runtime.config.get("b2c_timeout_url") or "").startswith("https://"):
        raise HTTPException(503, "M-Pesa B2C result and timeout callback URLs must use public HTTPS")
    result = db.query(POSReturn).filter_by(
        id=return_id, organization_id=membership.organization_id
    ).first()
    if not result or not can_access_branch(membership, result.branch_id):
        raise HTTPException(404, "POS return not found")
    sale = db.query(POSSale).filter_by(id=result.sale_id, organization_id=membership.organization_id).first()
    base_currency = db.query(Organization.currency).filter_by(id=membership.organization_id).scalar()
    if not sale or sale.currency != "KES" or base_currency != "KES":
        raise HTTPException(422, "M-Pesa B2C requires both original POS sale and organization base currency to be KES")
    refund = db.query(POSRefund).filter_by(
        id=refund_id, organization_id=membership.organization_id,
        return_id=result.id, method="mpesa",
    ).with_for_update().first()
    if not refund:
        raise HTTPException(404, "M-Pesa refund allocation not found")
    existing = db.query(MpesaRefundIntent).filter_by(
        organization_id=membership.organization_id, refund_id=refund.id
    ).first()
    if existing and _b2c_retry_is_blocked(existing.status):
        if existing.status in {"unknown", "timeout", "exception"}:
            raise HTTPException(409, "B2C outcome is uncertain; reconcile with Safaricom before attempting another payout")
        return {"intent_id": existing.id, "status": existing.status,
                "conversation_id": existing.conversation_id,
                "message": "A disbursement request already exists; do not submit a duplicate refund"}
    if refund.status != "pending":
        raise HTTPException(409, "Only an unpaid pending M-Pesa refund can be submitted to Daraja")
    amount = Decimal(str(refund.amount))
    if amount != amount.quantize(Decimal("1")):
        raise HTTPException(422, "Daraja B2C accepts whole KES amounts; this refund requires manual handling")
    try:
        phone = normalize_phone(payload.phone_number)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    callback_token = secrets.token_urlsafe(32)
    if existing:
        intent = existing
        intent.phone_number = phone
        intent.amount = amount
        intent.callback_token_hash = hashlib.sha256(callback_token.encode()).hexdigest()
        intent.conversation_id = ""
        intent.originator_conversation_id = ""
        intent.result_code = ""
        intent.result_description = ""
        intent.mpesa_receipt_number = ""
        intent.completed_at = None
        intent.status = "initiating"
    else:
        intent = MpesaRefundIntent(
            organization_id=membership.organization_id, branch_id=result.branch_id,
            refund_id=refund.id, phone_number=phone, amount=amount,
            callback_token_hash=hashlib.sha256(callback_token.encode()).hexdigest(),
            status="initiating",
        )
        db.add(intent)
    db.flush()
    # Persist before the network call to avoid duplicate payouts after a timeout.
    db.commit()
    try:
        response = _post("mpesa/b2c/v1/paymentrequest", {
        "InitiatorName": runtime.credentials.get("initiator_name"),
        "SecurityCredential": runtime.credentials.get("security_credential"),
        "CommandID": "BusinessPayment", "Amount": int(amount),
        "PartyA": runtime.credentials["shortcode"], "PartyB": phone,
        "Remarks": f"OneCore POS refund {result.id}"[:100],
        "QueueTimeOutURL": urljoin(str(runtime.config["b2c_timeout_url"]).rstrip("/") + "/", callback_token),
        "ResultURL": urljoin(str(runtime.config["b2c_result_url"]).rstrip("/") + "/", callback_token),
        "Occasion": f"POS-{result.id}"[:20],
        }, runtime)
    except HTTPException as exc:
        if intent.status not in {"success", "failed", "exception"}:
            intent.status = "unknown" if exc.status_code == 503 else "failed"
            intent.result_description = str(exc.detail)[:500]
        db.commit()
        raise
    if response.get("ResponseCode") != "0":
        if intent.status == "success" and intent.conversation_id:
            return {"intent_id": intent.id, "status": "success",
                    "conversation_id": intent.conversation_id,
                    "message": "Refund was confirmed by the provider callback"}
        intent.status = "failed"
        intent.result_description = str(response.get("ResponseDescription") or response.get("errorMessage") or "Daraja rejected B2C request")[:500]
        db.commit()
        raise HTTPException(502, intent.result_description)
    response_conversation = str(response.get("ConversationID") or intent.conversation_id or "")
    response_originator = str(response.get("OriginatorConversationID") or intent.originator_conversation_id or "")
    if intent.status == "success" and intent.conversation_id:
        return {"intent_id": intent.id, "status": "success",
                "conversation_id": intent.conversation_id,
                "message": "Refund was confirmed by the provider callback"}
    if not response_conversation or not response_originator:
        intent.status = "unknown"
        intent.result_description = "Daraja accepted B2C request without correlation IDs; reconcile before retrying"
        db.commit()
        raise HTTPException(502, intent.result_description)
    if intent.conversation_id and intent.conversation_id != response_conversation:
        intent.status = "exception"
        intent.result_description = "Daraja initiation response does not match the callback-bound conversation"
        db.commit()
        raise HTTPException(502, intent.result_description)
    if not intent.conversation_id:
        intent.conversation_id = response_conversation[:100]
    if not intent.originator_conversation_id:
        intent.originator_conversation_id = response_originator[:100]
    if intent.status == "initiating":
        intent.status = "pending"
    if intent.status != "success":
        refund.status = "pending"
    _audit(db, membership.organization_id, user.id, "mpesa.b2c.initiated",
           "pos_refund", refund.id, f"intent:{intent.id};amount:{amount};phone:{phone[-4:]}")
    db.commit()
    return {"intent_id": intent.id, "status": intent.status,
            "conversation_id": intent.conversation_id,
            "response_description": response.get("ResponseDescription")}


@router.post("/school/fees/refunds/{refund_id}/b2c", status_code=202)
def initiate_school_fee_b2c_refund(
    refund_id: int, payload: B2CRefundIn,
    membership=Depends(active_membership), user=Depends(current_user),
    db: Session = Depends(get_db),
):
    """Submit an independently approved school refund to Daraja B2C."""
    require_permission(membership, "manage")
    runtime = _enabled(db, membership.organization_id)
    if not all((
        runtime.credentials.get("initiator_name"), runtime.credentials.get("security_credential"),
        runtime.config.get("b2c_result_url"), runtime.config.get("b2c_timeout_url"),
    )):
        raise HTTPException(503, "M-Pesa B2C initiator, encrypted security credential and result/timeout URLs are required")
    if not str(runtime.config.get("b2c_result_url") or "").startswith("https://") or not str(runtime.config.get("b2c_timeout_url") or "").startswith("https://"):
        raise HTTPException(503, "M-Pesa B2C result and timeout callback URLs must use public HTTPS")
    refund = db.query(Record).filter_by(
        id=refund_id, organization_id=membership.organization_id,
        module_key="school_advanced", record_type="fee_refund",
    ).with_for_update().first()
    if not refund or not can_access_branch(membership, refund.branch_id):
        raise HTTPException(404, "School fee refund not found")
    data = dict(refund.data or {})
    if data.get("status") != "approved_pending_provider" or data.get("method") != "mpesa":
        raise HTTPException(409, "Only independently approved M-Pesa school refunds can be submitted to Daraja")
    if refund.created_by == user.id or data.get("approved_by") == user.id:
        raise HTTPException(403, "The refund requester and approver cannot initiate the provider payout")
    payment = db.query(Record).filter_by(
        id=int(data.get("payment_id") or 0), organization_id=membership.organization_id,
        module_key="school_advanced", record_type="fee_payment",
    ).with_for_update().first()
    if not payment or payment.data.get("status") != "posted" or payment.data.get("method") != "mpesa" or not payment.data.get("journal_id"):
        raise HTTPException(409, "The original M-Pesa school receipt must be verified and posted before refund payout")
    try:
        expected_phone=normalize_phone(str(data.get("destination_reference","")))
        phone = normalize_phone(payload.phone_number)
    except ValueError as exc:
        raise HTTPException(409, "The approved school refund destination must be a valid Kenyan M-Pesa phone number") from exc
    if phone != expected_phone:
        raise HTTPException(422, "M-Pesa payout phone must match the approved refund destination")
    amount = Decimal(str(data.get("amount", "0"))).quantize(CENT)
    if amount <= 0 or amount != amount.quantize(Decimal("1")):
        raise HTTPException(422, "Daraja B2C school refunds require a positive whole-KES amount")
    if amount > Decimal(str(payment.data.get("amount", "0"))).quantize(CENT):
        raise HTTPException(409, "School refund exceeds the original posted M-Pesa receipt")
    branch_id = refund.branch_id or payment.branch_id
    if not branch_id or not can_access_branch(membership, branch_id):
        raise HTTPException(404, "School fee refund not found")
    existing = db.query(MpesaRefundIntent).filter_by(
        organization_id=membership.organization_id, school_fee_refund_id=refund.id,
    ).with_for_update().first()
    if existing and _b2c_retry_is_blocked(existing.status):
        if existing.status in {"unknown", "timeout", "exception"}:
            raise HTTPException(409, "B2C outcome is uncertain; reconcile with Safaricom before another payout")
        return {"intent_id": existing.id, "status": existing.status,
                "conversation_id": existing.conversation_id,
                "message": "A provider payout already exists; do not submit a duplicate refund"}
    callback_token = secrets.token_urlsafe(32)
    if existing:
        intent = existing
        intent.phone_number = phone
        intent.amount = amount
        intent.callback_token_hash = hashlib.sha256(callback_token.encode()).hexdigest()
        intent.conversation_id = ""
        intent.originator_conversation_id = ""
        intent.result_code = ""
        intent.result_description = ""
        intent.mpesa_receipt_number = ""
        intent.completed_at = None
        intent.status = "initiating"
    else:
        intent = MpesaRefundIntent(
            organization_id=membership.organization_id, branch_id=str(branch_id),
            school_fee_refund_id=refund.id, phone_number=phone, amount=amount,
            callback_token_hash=hashlib.sha256(callback_token.encode()).hexdigest(),
            status="initiating",
        )
        db.add(intent)
    db.flush()
    data.update({
        "provider_intent_id": intent.id,
        "provider_status": "initiating",
        "provider_phone_last_four": phone[-4:],
    })
    refund.data = data
    db.commit()
    try:
        response = _post("mpesa/b2c/v1/paymentrequest", {
            "InitiatorName": runtime.credentials.get("initiator_name"),
            "SecurityCredential": runtime.credentials.get("security_credential"),
            "CommandID": "BusinessPayment", "Amount": int(amount),
            "PartyA": runtime.credentials["shortcode"], "PartyB": phone,
            "Remarks": f"OneCore school refund {refund.id}"[:100],
            "QueueTimeOutURL": urljoin(str(runtime.config["b2c_timeout_url"]).rstrip("/") + "/", callback_token),
            "ResultURL": urljoin(str(runtime.config["b2c_result_url"]).rstrip("/") + "/", callback_token),
            "Occasion": f"SCH-{refund.id}"[:20],
        }, runtime)
    except HTTPException as exc:
        db.refresh(intent)
        if intent.status == "success":
            db.refresh(refund)
            return {"intent_id": intent.id, "status": "success", "message": "Daraja callback confirmed the school refund"}
        if intent.status not in {"failed", "exception"}:
            intent.status = "unknown" if exc.status_code == 503 else "failed"
            intent.result_description = str(exc.detail)[:500]
        db.refresh(refund)
        data = dict(refund.data or {})
        if data.get("provider_status") != "success":
            data.update(provider_status=intent.status, provider_error=intent.result_description)
            refund.data = data
        db.commit()
        raise
    if response.get("ResponseCode") != "0":
        db.refresh(intent)
        if intent.status == "success":
            db.refresh(refund)
            return {"intent_id": intent.id, "status": "success", "message": "Daraja callback confirmed the school refund"}
        if intent.status not in {"failed", "exception"}:
            intent.status = "failed"
            intent.result_description = str(
                response.get("ResponseDescription") or response.get("errorMessage")
                or "Daraja rejected school refund B2C request"
            )[:500]
        db.refresh(refund)
        data = dict(refund.data or {})
        if data.get("provider_status") != "success":
            data.update(provider_status="failed", provider_error=intent.result_description)
            refund.data = data
        db.commit()
        raise HTTPException(502, intent.result_description)
    conversation = str(response.get("ConversationID") or "")
    originator = str(response.get("OriginatorConversationID") or "")
    if not conversation or not originator:
        db.refresh(intent)
        if intent.status == "success":
            db.refresh(refund)
            return {"intent_id": intent.id, "status": "success", "message": "Daraja callback confirmed the school refund"}
        if intent.status not in {"failed", "exception"}:
            intent.status = "unknown"
            intent.result_description = "Daraja accepted school refund payout without correlation IDs; reconcile before retrying"
        db.refresh(refund)
        data = dict(refund.data or {})
        if data.get("provider_status") != "success":
            data.update(provider_status="unknown", provider_error=intent.result_description)
            refund.data = data
        db.commit()
        raise HTTPException(502, intent.result_description)
    db.refresh(intent)
    intent.conversation_id = conversation[:100]
    intent.originator_conversation_id = originator[:100]
    if intent.status == "initiating":
        intent.status = "pending"
    # Preserve a callback that may have completed before the B2C initiation response returned.
    db.refresh(refund)
    data = dict(refund.data or {})
    if data.get("provider_status") != "success":
        data["provider_status"] = intent.status
    data.update({
        "provider_intent_id": intent.id,
        "provider_phone_last_four": phone[-4:],
        "provider_conversation_id": intent.conversation_id,
        "provider_originator_conversation_id": intent.originator_conversation_id,
    })
    refund.data = data
    _audit(db, membership.organization_id, user.id, "school.fee.mpesa.b2c.initiated",
           "fee_refund", refund.id, f"intent:{intent.id};amount:{amount};phone:{phone[-4:]}")
    db.commit()
    return {"intent_id": intent.id, "status": intent.status,
            "conversation_id": intent.conversation_id,
            "response_description": response.get("ResponseDescription")}


def _b2c_callback(db: Session, token: str, body: dict, timeout=False):
    digest = hashlib.sha256(token.encode()).hexdigest()
    set_provider_callback_token_context(db, digest)
    intent = db.query(MpesaRefundIntent).filter_by(callback_token_hash=digest).with_for_update().first()
    if not intent:
        return False
    set_verified_organization_context(db, intent.organization_id)
    set_verified_branch_scope(db, intent.branch_id)
    # Keep terminal provider results immutable across callback retries. A timeout
    # remains non-terminal because a definitive result callback may arrive later.
    if intent.status in {"success", "failed", "exception"}:
        return True
    result = body.get("Result") or body
    callback_conversation = str(result.get("ConversationID") or "")
    if not callback_conversation:
        return False
    if not intent.conversation_id and intent.status in {"initiating", "unknown"}:
        # Bind a callback racing the initiation response through the one-time token.
        intent.conversation_id = callback_conversation[:100]
        intent.originator_conversation_id = str(result.get("OriginatorConversationID") or "")[:100]
    elif callback_conversation != intent.conversation_id:
        return False
    code = result.get("ResultCode")
    intent.result_code = str(code if code is not None else "")[:40]
    intent.result_description = str(result.get("ResultDesc") or ("Provider timeout" if timeout else ""))[:500]
    if not timeout and str(code) == "0":
        params = ((result.get("ResultParameters") or {}).get("ResultParameter") or [])
        metadata = {str(item.get("Key")): item.get("Value") for item in params if isinstance(item, dict)}
        receipt = str(metadata.get("TransactionReceipt") or "")
        callback_amount = metadata.get("TransactionAmount")
        try:
            paid_amount = Decimal(str(callback_amount)).quantize(CENT)
            if not paid_amount.is_finite() or paid_amount <= 0:
                raise ValueError("non-positive amount")
        except Exception:
            intent.status = "exception"
            intent.result_description = "Successful B2C callback is missing a valid transaction amount"
            db.commit()
            return True
        if paid_amount != Decimal(str(intent.amount)).quantize(CENT):
            intent.status = "exception"
            intent.result_description = "B2C callback amount does not match the requested refund"
            db.commit()
            return True
        if intent.school_fee_refund_id is not None:
            refund_record = db.query(Record).filter_by(
                id=intent.school_fee_refund_id, organization_id=intent.organization_id,
                module_key="school_advanced", record_type="fee_refund",
            ).with_for_update().first()
            refund_data = dict(refund_record.data or {}) if refund_record else {}
            latest_refund_intent = db.query(MpesaRefundIntent).filter_by(
                organization_id=intent.organization_id,
                school_fee_refund_id=refund_record.id if refund_record else -1,
            ).order_by(MpesaRefundIntent.id.desc()).first()
            try:
                expected_phone = normalize_phone(str(refund_data.get("destination_reference", "")))
            except ValueError:
                expected_phone = ""
            if (not refund_record or latest_refund_intent is None or latest_refund_intent.id != intent.id
                    or refund_data.get("provider_intent_id") != intent.id
                    or refund_data.get("provider_phone_last_four") != intent.phone_number[-4:]
                    or refund_data.get("status") != "approved_pending_provider"
                    or refund_data.get("method") != "mpesa"
                    or expected_phone != intent.phone_number
                    or Decimal(str(refund_data.get("amount", "0"))).quantize(CENT)
                    != Decimal(str(intent.amount)).quantize(CENT)
                    or refund_record.branch_id != intent.branch_id or not receipt):
                intent.status = "exception"
                intent.result_description = "School refund is not approved, is not bound to the latest provider intent, or differs in destination/amount/tenant/branch"
                if refund_record:
                    refund_data.update(provider_status="exception", provider_error=intent.result_description[:500])
                    refund_record.data = refund_data
                db.commit()
                return True
            _lock_mpesa_receipt(db, receipt)
            if _mpesa_receipt_already_used(db, receipt, exclude_refund_intent_id=intent.id):
                intent.status = "exception"
                intent.result_description = "M-Pesa receipt number has already been applied to another collection or refund"
                refund_data.update(provider_status="exception", provider_error=intent.result_description[:500])
                refund_record.data = refund_data
                db.commit()
                return True
            refund_data.update({
                "status": "provider_confirmed_pending_ledger",
                "provider_receipt": receipt[:40], "provider_intent_id": intent.id,
                "provider_confirmed_at": datetime.now(timezone.utc).isoformat(),
                "provider_status": "success",
            })
            refund_record.data = refund_data
            intent.mpesa_receipt_number = receipt[:40]
            intent.status = "success"
            intent.completed_at = datetime.now(timezone.utc)
            _audit(db, intent.organization_id, None, "school.fee.mpesa.b2c.succeeded",
                   "fee_refund", refund_record.id,
                   f"receipt:{receipt};amount:{paid_amount};awaiting_independent_ledger_post")
            db.commit()
            return True
        refund = db.query(POSRefund).filter_by(
            id=intent.refund_id, organization_id=intent.organization_id
        ).with_for_update().first()
        if not refund or not receipt:
            intent.status = "exception"
            intent.result_description = "Successful B2C callback is missing its refund record or transaction receipt"
            db.commit()
            return True
        _lock_mpesa_receipt(db, receipt)
        if _mpesa_receipt_already_used(
            db, receipt, exclude_refund_intent_id=intent.id,
        ):
            intent.status = "exception"
            intent.result_description = "M-Pesa receipt number has already been applied to another refund"
            db.commit()
            return True
        duplicate_refund_receipt = db.query(POSRefund).filter(
            POSRefund.organization_id == intent.organization_id,
            POSRefund.method == "mpesa",
            POSRefund.provider_reference == receipt,
            POSRefund.id != refund.id,
        ).first()
        if duplicate_refund_receipt:
            intent.status = "exception"
            intent.result_description = "M-Pesa receipt is already allocated to another POS refund"
            db.commit()
            return True
        refund.status = "recorded"
        refund.provider_reference = receipt[:120]
        intent.mpesa_receipt_number = receipt[:40]
        intent.status = "success"
        intent.completed_at = datetime.now(timezone.utc)
        from app.api.accounting_pos import post_pos_source
        ret = db.query(POSReturn).filter_by(id=refund.return_id, organization_id=intent.organization_id).first()
        if ret:
            post_pos_source(db, intent.organization_id, intent.branch_id, "return", ret.id, actor_user_id=ret.created_by)
        _audit(db, intent.organization_id, None, "mpesa.b2c.succeeded",
               "pos_refund", refund.id, f"receipt:{receipt}")
    else:
        intent.status = "timeout" if timeout else "failed"
        if intent.school_fee_refund_id is not None:
            refund_record = db.query(Record).filter_by(
                id=intent.school_fee_refund_id, organization_id=intent.organization_id,
                module_key="school_advanced", record_type="fee_refund",
            ).with_for_update().first()
            if refund_record:
                refund_data = dict(refund_record.data or {})
                refund_data.update(
                    provider_status="timeout" if timeout else "failed",
                    provider_error=intent.result_description[:500],
                )
                refund_record.data = refund_data
            _audit(db, intent.organization_id, None,
                   "school.fee.mpesa.b2c.timeout" if timeout else "school.fee.mpesa.b2c.failed",
                   "fee_refund", intent.school_fee_refund_id,
                   f"result_code:{intent.result_code};{intent.result_description}")
        else:
            _audit(db, intent.organization_id, None,
                   "mpesa.b2c.timeout" if timeout else "mpesa.b2c.failed",
                   "pos_refund", intent.refund_id,
                   f"result_code:{intent.result_code};{intent.result_description}")
    db.commit()
    return True


@router.post("/callbacks/b2c/result/{token}")
async def b2c_result_callback(token: str, request: Request):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid callback JSON")
    db = SessionLocal()
    try:
        if not _b2c_callback(db, token, body):
            # Supplier settlements share the configured Daraja B2C callback base URL.
            from app.api.procurement_workflows import _supplier_b2c_callback
            if not _supplier_b2c_callback(db, token, body):
                raise HTTPException(404, "Unknown M-Pesa B2C result callback")
        return {"ResultCode": 0, "ResultDesc": "Accepted"}
    finally:
        db.close()


@router.post("/callbacks/b2c/timeout/{token}")
async def b2c_timeout_callback(token: str, request: Request):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid callback JSON")
    db = SessionLocal()
    try:
        if not _b2c_callback(db, token, body, timeout=True):
            # Supplier settlement timeout callbacks use the same Daraja callback URL base.
            from app.api.procurement_workflows import _supplier_b2c_callback
            if not _supplier_b2c_callback(db, token, body, timeout=True):
                raise HTTPException(404, "Unknown M-Pesa B2C timeout callback")
        return {"ResultCode": 0, "ResultDesc": "Accepted"}
    finally:
        db.close()


@router.get("/pos/sales/{sale_id}/payments")
def mpesa_payment_status(sale_id: int, membership=Depends(active_membership),
                         db: Session = Depends(get_db)):
    require_permission(membership, "read")
    sale = db.query(POSSale).filter_by(id=sale_id, organization_id=membership.organization_id).first()
    if not sale or not can_access_branch(membership, sale.branch_id):
        raise HTTPException(404, "POS sale not found")
    rows = db.query(MpesaPaymentIntent).join(
        POSPayment, POSPayment.id == MpesaPaymentIntent.payment_id
    ).filter(MpesaPaymentIntent.organization_id == membership.organization_id,
             POSPayment.sale_id == sale.id).order_by(MpesaPaymentIntent.id).all()
    return [{"intent_id": row.id, "payment_id": row.payment_id, "amount": str(row.amount),
             "phone_number": "••••" + row.phone_number[-4:], "status": row.status,
             "receipt": row.mpesa_receipt_number, "result_description": row.result_description}
            for row in rows]



@router.get("/pos/sales/{sale_id}/refunds")
def mpesa_refund_status(sale_id: int, membership=Depends(active_membership),
                        db: Session = Depends(get_db)):
    require_permission(membership, "read")
    sale = db.query(POSSale).filter_by(
        id=sale_id, organization_id=membership.organization_id
    ).first()
    if not sale or not can_access_branch(membership, sale.branch_id):
        raise HTTPException(404, "POS sale not found")
    rows = db.query(POSReturn, POSRefund, MpesaRefundIntent).join(
        POSRefund, POSRefund.return_id == POSReturn.id
    ).outerjoin(MpesaRefundIntent, MpesaRefundIntent.refund_id == POSRefund.id).filter(
        POSReturn.organization_id == membership.organization_id,
        POSReturn.sale_id == sale.id, POSRefund.method == "mpesa",
    ).order_by(POSRefund.id).all()
    return [{
        "return_id": ret.id, "refund_id": refund.id,
        "amount": str(refund.amount), "refund_status": refund.status,
        "intent_status": intent.status if intent else None,
        "receipt": intent.mpesa_receipt_number if intent else "",
        "result_description": intent.result_description if intent else "",
    } for ret, refund, intent in rows]