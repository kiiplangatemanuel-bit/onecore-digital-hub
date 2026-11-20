"""Tenant-scoped POS card terminal configuration and provider-confirmed transactions."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import re
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.authorization import require_permission, can_access_branch
from app.core.database import get_db
from app.core.models import AuditEvent, Branch, POSPayment, POSRefund, POSReturn, POSSale, Record, User
from app.core.security import current_user
from app.core.tenancy import active_membership, _has_active_module_entitlement
from app.core.security import set_verified_user_context, set_verified_organization_context, set_verified_branch_scope
from app.services import card_terminals

router = APIRouter(prefix="/api/v1/pos", tags=["POS card terminals"])


class TerminalConfigIn(BaseModel):
    branch_id: str = Field(min_length=1, max_length=36)
    name: str = Field(min_length=2, max_length=120)
    provider: str = Field(min_length=2, max_length=60, pattern=r"^[a-zA-Z0-9_-]+$")
    terminal_id: str = Field(min_length=2, max_length=100)
    currency: str = Field(default="KES", pattern=r"^[A-Z]{3}$")
    active: bool = True


class TerminalConfigUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    provider: str | None = Field(default=None, min_length=2, max_length=60, pattern=r"^[a-zA-Z0-9_-]+$")
    terminal_id: str | None = Field(default=None, min_length=2, max_length=100)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    active: bool | None = None


class TerminalAuthorizeIn(BaseModel):
    terminal_config_id: int | None = Field(default=None, gt=0)
    idempotency_key: str | None = Field(default=None, min_length=12, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")


class TerminalRefundIn(BaseModel):
    idempotency_key: str = Field(min_length=12, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")
    original_payment_id: int | None = Field(default=None, gt=0)


def _require_pos_entitlement(db, membership):
    if not _has_active_module_entitlement(db, membership.organization_id, "pos"):
        raise HTTPException(403, "POS is not included in the active organization subscription")


def _audit(db, user, org_id, action, resource_type, resource_id, detail=""):
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=org_id, action=action,
        resource_type=resource_type, resource_id=str(resource_id), detail=detail[:500],
    ))


def _config_out(row):
    data = row.data or {}
    return {
        "id": row.id, "branch_id": row.branch_id, "name": data.get("name"),
        "provider": data.get("provider"), "terminal_id": data.get("terminal_id"),
        "currency": data.get("currency", "KES"), "active": data.get("active", True),
    }


def _provider_result_matches(result, txn):
    if result["transaction_id"] != txn["provider_transaction_id"]:
        raise HTTPException(409, "Provider transaction identity changed")
    if result["merchant_reference"] != txn["merchant_reference"]:
        raise HTTPException(409, "Provider merchant reference mismatch")
    if result["terminal_id"] != txn["terminal_id"]:
        raise HTTPException(409, "Provider terminal identity mismatch")
    if Decimal(result["amount"]) != Decimal(txn["amount"]) or result["currency"] != txn["currency"]:
        raise HTTPException(409, "Provider amount or currency does not match the OneCore payment")
    return result


def _apply_provider_result(db, payment, sale, txn, result, user_id=None):
    _provider_result_matches(result, txn)
    txn["status"] = result["status"]
    txn["provider_message"] = result["message"]
    txn["updated_at"] = datetime.now(timezone.utc).isoformat()
    if result["status"] == "approved":
        payment.status = "recorded"
        payment.provider_reference = result["transaction_id"]
        # Re-attempt the original sale journal now that the provider has
        # confirmed this tender. Other unsettled tenders keep the link pending.
        from app.api.accounting_pos import post_pos_source
        accounting_actor = user_id or sale.cashier_user_id
        if user_id is None:
            set_verified_user_context(db, accounting_actor)
        link = post_pos_source(
            db, payment.organization_id, sale.branch_id, "sale", sale.id,
            accounting_actor,
        )
        txn["accounting_status"] = link.status
        txn["accounting_journal_id"] = link.journal_id
    elif result["status"] in {"declined", "cancelled", "failed"}:
        payment.status = "unsettled"
    return txn


def _refund_result_matches(result, txn):
    if result["merchant_reference"] != txn["merchant_reference"]:
        raise HTTPException(409, "Provider refund merchant reference mismatch")
    if result["terminal_id"] != txn["terminal_id"]:
        raise HTTPException(409, "Provider refund terminal identity mismatch")
    if Decimal(result["amount"]) != Decimal(txn["amount"]) or result["currency"] != txn["currency"]:
        raise HTTPException(409, "Provider refund amount or currency does not match the OneCore refund")
    return result


def _apply_provider_refund_result(db, refund, pos_return, txn, result, user_id):
    _refund_result_matches(result, txn)
    if txn.get("provider_transaction_id") and txn["provider_transaction_id"] != result["transaction_id"]:
        raise HTTPException(409, "Provider refund transaction identity changed")
    duplicate_rows = db.query(Record).filter_by(
        organization_id=refund.organization_id, module_key="pos",
        record_type="card_terminal_refund_transaction",
    ).all()
    if any((item.data or {}).get("provider_transaction_id") == result["transaction_id"]
           and (item.data or {}).get("refund_id") != refund.id for item in duplicate_rows):
        raise HTTPException(409, "Provider refund transaction is already allocated to another POS refund")
    txn["provider_transaction_id"] = result["transaction_id"]
    txn["status"] = result["status"]
    txn["provider_message"] = result["message"]
    txn["updated_at"] = datetime.now(timezone.utc).isoformat()
    if result["status"] == "approved":
        refund.status = "recorded"
        refund.provider_reference = result["transaction_id"]
        from app.api.accounting_pos import post_pos_source
        link = post_pos_source(
            db, refund.organization_id, pos_return.branch_id, "return", pos_return.id, user_id,
        )
        txn["accounting_status"] = link.status
        txn["accounting_journal_id"] = link.journal_id
    return txn


def _card_refund_scope(db, membership, refund_id):
    row = db.query(POSRefund, POSReturn, POSSale).join(
        POSReturn, POSRefund.return_id == POSReturn.id
    ).join(POSSale, POSReturn.sale_id == POSSale.id).filter(
        POSRefund.id == refund_id,
        POSRefund.organization_id == membership.organization_id,
        POSReturn.organization_id == membership.organization_id,
        POSSale.organization_id == membership.organization_id,
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "POS refund not found")
    refund, pos_return, sale = row
    if not can_access_branch(membership, sale.branch_id):
        raise HTTPException(404, "POS refund not found")
    if refund.method != "card":
        raise HTTPException(409, "Only card refunds can be executed through a physical card terminal")
    return refund, pos_return, sale


def _load_original_terminal_transaction(db, membership, sale, payment_id=None):
    query = db.query(POSPayment).filter_by(
        organization_id=membership.organization_id, sale_id=sale.id,
        method="card", status="recorded",
    )
    if payment_id is not None:
        query = query.filter(POSPayment.id == payment_id)
    payments = query.all()
    records = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="pos",
        record_type="card_terminal_transaction",
    ).order_by(Record.id.desc()).limit(1000).all()
    matches = []
    for payment in payments:
        for record in records:
            data = record.data or {}
            if (data.get("payment_id") == payment.id and data.get("status") == "approved"
                    and data.get("provider_transaction_id")
                    and data.get("provider_transaction_id") == payment.provider_reference):
                matches.append((payment, record, data))
    if len(matches) != 1:
        raise HTTPException(409, "A single provider-confirmed original card-terminal payment is required; specify original_payment_id when the sale used multiple card tenders")
    return matches[0]


@router.get("/card-terminals")
def list_card_terminals(membership=Depends(active_membership), db: Session=Depends(get_db)):
    require_permission(membership, "read")
    _require_pos_entitlement(db, membership)
    rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="pos",
        record_type="card_terminal_config",
    ).order_by(Record.id.desc()).limit(100).all()
    return [_config_out(row) for row in rows if can_access_branch(membership, row.branch_id)]


@router.post("/card-terminals", status_code=201)
def create_card_terminal(payload: TerminalConfigIn, membership=Depends(active_membership),
                         user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(membership, "manage")
    _require_pos_entitlement(db, membership)
    if not can_access_branch(membership, payload.branch_id) or not db.query(Branch).filter_by(
        id=payload.branch_id, organization_id=membership.organization_id, is_active=True
    ).first():
        raise HTTPException(404, "Branch not found")
    try:
        card_terminals.provider_config(payload.provider)
    except card_terminals.CardTerminalError as exc:
        raise HTTPException(503, str(exc))
    row = Record(
        organization_id=membership.organization_id, module_key="pos",
        record_type="card_terminal_config", branch_id=payload.branch_id,
        created_by=user.id, data=payload.model_dump(),
    )
    db.add(row); db.flush()
    _audit(db, user, membership.organization_id, "pos.card_terminal.configured",
           "pos_card_terminal", row.id, f"provider={payload.provider};terminal={payload.terminal_id}")
    db.commit()
    return _config_out(row)


@router.post("/payments/{payment_id}/terminal/authorize", status_code=202)
def authorize_card_terminal(payment_id: int, payload: TerminalAuthorizeIn,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_permission(membership, "manage")
    _require_pos_entitlement(db, membership)
    payment = db.query(POSPayment).filter_by(
        id=payment_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not payment:
        raise HTTPException(404, "POS payment not found")
    sale = db.query(POSSale).filter_by(
        id=payment.sale_id, organization_id=membership.organization_id
    ).first()
    if not sale or not can_access_branch(membership, sale.branch_id):
        raise HTTPException(404, "POS payment not found")
    if payment.method != "card":
        raise HTTPException(409, "Only card tenders can be sent to a card terminal")
    if payment.status not in {"unsettled", "pending"}:
        raise HTTPException(409, "Only unsettled card payments can be sent to a terminal")
    terminal_rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="pos",
        record_type="card_terminal_config", branch_id=sale.branch_id,
    ).all()
    if payload.terminal_config_id is not None:
        terminal = next((item for item in terminal_rows if item.id == payload.terminal_config_id), None)
    else:
        active_terminals = [item for item in terminal_rows if (item.data or {}).get("active", True)]
        if len(active_terminals) > 1:
            raise HTTPException(409, "More than one active terminal is configured; specify terminal_config_id")
        terminal = active_terminals[0] if active_terminals else None
    if not terminal or not (terminal.data or {}).get("active", True):
        raise HTTPException(404, "Active card terminal is not configured for this branch")
    idempotency_key = payload.idempotency_key or secrets.token_urlsafe(18)
    config = terminal.data or {}
    if config.get("currency") != sale.currency:
        raise HTTPException(422, "Card terminal currency does not match the POS sale")
    prior = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="pos",
        record_type="card_terminal_transaction",
    ).order_by(Record.id.desc()).limit(500).all()
    for item in prior:
        data = item.data or {}
        if data.get("payment_id") == payment.id and data.get("idempotency_key") == idempotency_key:
            return {"id": item.id, **data, "idempotent": True}
        if data.get("payment_id") == payment.id and data.get("status") in {"pending", "initiating", "unknown", "quarantined"}:
            raise HTTPException(409, "A card-terminal transaction is already pending for this payment")
    merchant_reference = f"ONECORE-ORG-{membership.organization_id}-POS-{payment.id}-{idempotency_key[:24]}"
    txn = {
        "payment_id": payment.id, "sale_id": sale.id, "branch_id": sale.branch_id,
        "provider": config["provider"], "terminal_config_id": terminal.id,
        "terminal_id": config["terminal_id"], "amount": str(Decimal(payment.amount).quantize(Decimal("0.01"))),
        "currency": sale.currency, "merchant_reference": merchant_reference,
        "idempotency_key": idempotency_key, "status": "initiating",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    row = Record(
        organization_id=membership.organization_id, module_key="pos",
        record_type="card_terminal_transaction", branch_id=sale.branch_id,
        created_by=user.id, data=txn,
    )
    db.add(row); db.flush()
    txn["record_id"] = row.id
    row.data = txn
    db.commit()
    try:
        result = card_terminals.create_transaction(
            config["provider"], terminal_id=config["terminal_id"],
            amount=txn["amount"], currency=txn["currency"],
            merchant_reference=merchant_reference, idempotency_key=idempotency_key,
        )
    except card_terminals.CardTerminalError as exc:
        txn["status"] = "unknown"
        txn["provider_message"] = str(exc)[:300]
        row.data = txn
        db.commit()
        raise HTTPException(502, "Card provider outcome is unknown. Query the payment status before retrying.")
    if result["merchant_reference"] != merchant_reference or result["terminal_id"] != config["terminal_id"]:
        txn["status"] = "quarantined"
        txn["provider_message"] = "Provider identity mismatch"
        row.data = txn; db.commit()
        raise HTTPException(409, "Provider transaction identity did not match this terminal intent")
    if Decimal(result["amount"]) != Decimal(txn["amount"]) or result["currency"] != txn["currency"]:
        txn["status"] = "quarantined"
        txn["provider_message"] = "Provider amount/currency mismatch"
        row.data = txn; db.commit()
        raise HTTPException(409, "Provider amount or currency mismatch; payment quarantined")
    txn["provider_transaction_id"] = result["transaction_id"]
    txn = _apply_provider_result(db, payment, sale, txn, result, user.id)
    row.data = txn
    _audit(db, user, membership.organization_id, "pos.card_terminal.authorized",
           "pos_payment", payment.id, f"terminal={config['terminal_id']};status={result['status']}")
    db.commit()
    return {"id": row.id, **txn}


@router.get("/payments/{payment_id}/terminal/status")
def card_terminal_status(payment_id: int, membership=Depends(active_membership),
        user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(membership, "read")
    _require_pos_entitlement(db, membership)
    payment = db.query(POSPayment).filter_by(
        id=payment_id, organization_id=membership.organization_id
    ).first()
    if not payment:
        raise HTTPException(404, "POS payment not found")
    sale = db.query(POSSale).filter_by(id=payment.sale_id, organization_id=membership.organization_id).first()
    if not sale or not can_access_branch(membership, sale.branch_id):
        raise HTTPException(404, "POS payment not found")
    rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="pos",
        record_type="card_terminal_transaction",
    ).order_by(Record.id.desc()).limit(500).all()
    row = next((x for x in rows if (x.data or {}).get("payment_id") == payment.id), None)
    if not row:
        raise HTTPException(404, "No card-terminal transaction exists for this payment")
    txn = dict(row.data or {})
    if txn.get("status") in {"initiating", "pending", "unknown"}:
        try:
            if txn.get("provider_transaction_id"):
                result = card_terminals.get_transaction(txn["provider"], txn["provider_transaction_id"])
            else:
                result = card_terminals.create_transaction(
                    txn["provider"], terminal_id=txn["terminal_id"],
                    amount=txn["amount"], currency=txn["currency"],
                    merchant_reference=txn["merchant_reference"],
                    idempotency_key=txn["idempotency_key"],
                )
            txn["provider_transaction_id"] = result["transaction_id"]
        except card_terminals.CardTerminalError as exc:
            raise HTTPException(502, str(exc))
        txn = _apply_provider_result(db, payment, sale, txn, result, user.id)
        row.data = txn
        db.commit()
    return {"id": row.id, **txn, "payment_status": payment.status}


@router.post("/card-terminals/webhook/{provider}")
async def card_terminal_webhook(provider: str, request: Request,
        x_onecore_signature: str = Header(default=""),
        db: Session=Depends(get_db)):
    raw = await request.body()
    if len(raw) > 64 * 1024:
        raise HTTPException(413, "Webhook payload is too large")
    try:
        valid = card_terminals.verify_webhook(provider, raw, x_onecore_signature)
    except card_terminals.CardTerminalError:
        raise HTTPException(404, "Not found")
    if not valid:
        raise HTTPException(401, "Invalid provider webhook signature")
    try:
        body = json.loads(raw.decode("utf-8"))
        if not isinstance(body, dict):
            raise ValueError("Expected object")
        transaction_id = str(body.get("transaction_id") or "")
        merchant_reference = str(body.get("merchant_reference") or "")
    except Exception:
        raise HTTPException(400, "Invalid webhook payload")
    if not transaction_id or not merchant_reference:
        raise HTTPException(422, "Missing provider transaction ID or merchant reference")

    payment_match = re.fullmatch(
        r"ONECORE-ORG-(\d+)-POS-(\d+)-[A-Za-z0-9._:-]{12,100}",
        merchant_reference,
    )
    refund_match = re.fullmatch(
        r"ONECORE-ORG-(\d+)-REFUND-(\d+)-[A-Za-z0-9._:-]{12,100}",
        merchant_reference,
    )
    if not payment_match and not refund_match:
        raise HTTPException(422, "Invalid OneCore merchant reference")
    organization_id = int((payment_match or refund_match).group(1))

    # HMAC verification precedes tenant-context selection. The signed reference
    # scopes the callback to one tenant before any RLS-protected lookup occurs.
    set_verified_organization_context(db, organization_id)
    set_verified_branch_scope(db, "*")

    if refund_match:
        refund_id = int(refund_match.group(2))
        rows = db.query(Record).filter_by(
            organization_id=organization_id, module_key="pos",
            record_type="card_terminal_refund_transaction",
        ).order_by(Record.id.desc()).limit(1000).all()
        row = next((item for item in rows if (item.data or {}).get("provider") == provider
                    and (item.data or {}).get("refund_id") == refund_id
                    and (item.data or {}).get("merchant_reference") == merchant_reference), None)
        if not row:
            raise HTTPException(404, "Card-terminal refund transaction not found")
        set_verified_branch_scope(db, row.branch_id or "")
        txn = dict(row.data or {})
        if txn.get("status") in {"approved", "declined", "cancelled", "failed"}:
            return {"accepted": True, "idempotent": True, "status": txn["status"]}
        refund = db.query(POSRefund).filter_by(
            id=refund_id, organization_id=organization_id,
        ).with_for_update().first()
        pos_return = db.query(POSReturn).filter_by(
            id=txn.get("return_id"), organization_id=organization_id,
        ).with_for_update().first()
        if (not refund or not pos_return or refund.return_id != pos_return.id
                or pos_return.branch_id != row.branch_id):
            raise HTTPException(404, "Card-terminal refund not found")
        result = card_terminals._normalise(body)
        try:
            # Webhook execution is provider-authenticated; attribute the ledger
            # posting to the original return creator for tenant RLS/audit context.
            set_verified_user_context(db, pos_return.created_by)
            txn = _apply_provider_refund_result(
                db, refund, pos_return, txn, result, pos_return.created_by,
            )
        except HTTPException as exc:
            txn["status"] = "quarantined"
            txn["provider_message"] = str(exc.detail)[:300]
            row.data = txn
            db.commit()
            raise
        row.data = txn
        db.add(AuditEvent(
            actor_user_id=None, organization_id=organization_id,
            action="pos.card_terminal.refund_webhook_verified",
            resource_type="pos_refund", resource_id=str(refund.id),
            detail=f"provider={provider};status={txn['status']}",
        ))
        db.commit()
        return {"accepted": True, "status": txn["status"], "refund_status": refund.status}

    payment_id = int(payment_match.group(2))
    rows = db.query(Record).filter_by(
        organization_id=organization_id, module_key="pos",
        record_type="card_terminal_transaction",
    ).order_by(Record.id.desc()).limit(1000).all()
    row = next((x for x in rows if (x.data or {}).get("provider") == provider
                and (x.data or {}).get("provider_transaction_id") == transaction_id
                and (x.data or {}).get("merchant_reference") == merchant_reference
                and (x.data or {}).get("payment_id") == payment_id), None)
    if not row:
        raise HTTPException(404, "Card-terminal transaction not found")
    set_verified_branch_scope(db, row.branch_id or "")
    txn = dict(row.data or {})
    if txn.get("status") in {"approved", "declined", "cancelled", "failed"}:
        return {"accepted": True, "idempotent": True, "status": txn["status"]}
    result = card_terminals._normalise(body)
    payment = db.query(POSPayment).filter_by(
        id=txn["payment_id"], organization_id=row.organization_id
    ).with_for_update().first()
    sale = db.query(POSSale).filter_by(
        id=txn["sale_id"], organization_id=row.organization_id
    ).first()
    if not payment or not sale or sale.branch_id != row.branch_id:
        raise HTTPException(404, "Payment not found")
    txn = _apply_provider_result(db, payment, sale, txn, result)
    row.data = txn
    db.add(AuditEvent(
        actor_user_id=None, organization_id=row.organization_id,
        action="pos.card_terminal.webhook_verified", resource_type="pos_payment",
        resource_id=str(payment.id), detail=f"provider={provider};status={txn['status']}",
    ))
    db.commit()
    return {"accepted": True, "status": txn["status"]}


@router.post("/payments/{payment_id}/terminal/cancel")
def cancel_card_terminal(payment_id: int, membership=Depends(active_membership),
        user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(membership, "manage")
    _require_pos_entitlement(db, membership)
    payment = db.query(POSPayment).filter_by(
        id=payment_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not payment:
        raise HTTPException(404, "POS payment not found")
    sale = db.query(POSSale).filter_by(
        id=payment.sale_id, organization_id=membership.organization_id
    ).first()
    if not sale or not can_access_branch(membership, sale.branch_id):
        raise HTTPException(404, "POS payment not found")
    rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="pos",
        record_type="card_terminal_transaction",
    ).order_by(Record.id.desc()).limit(500).all()
    row = next((x for x in rows if (x.data or {}).get("payment_id") == payment.id), None)
    if not row:
        raise HTTPException(404, "No card-terminal transaction exists for this payment")
    txn = dict(row.data or {})
    if txn.get("status") not in {"pending", "unknown"} or not txn.get("provider_transaction_id"):
        raise HTTPException(409, "Only a known pending terminal transaction can be cancelled")
    try:
        result = card_terminals.cancel_transaction(txn["provider"], txn["provider_transaction_id"])
    except card_terminals.CardTerminalError as exc:
        raise HTTPException(502, str(exc))
    txn = _apply_provider_result(db, payment, sale, txn, result, user.id)
    row.data = txn
    _audit(db, user, membership.organization_id, "pos.card_terminal.cancelled",
           "pos_payment", payment.id, f"provider_status={result['status']}")
    db.commit()
    return {"id": row.id, **txn, "payment_status": payment.status}


@router.post("/refunds/{refund_id}/terminal/execute", status_code=202)
def execute_card_terminal_refund(refund_id: int, payload: TerminalRefundIn,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_permission(membership, "manage")
    _require_pos_entitlement(db, membership)
    refund, pos_return, sale = _card_refund_scope(db, membership, refund_id)
    if user.id == pos_return.created_by:
        raise HTTPException(403, "The refund initiator cannot independently execute a card-terminal refund")
    if refund.status == "recorded":
        return {"refund_id": refund.id, "status": "recorded", "provider_reference": refund.provider_reference, "idempotent": True}
    if refund.status != "pending":
        raise HTTPException(409, "POS refund is not awaiting provider execution")
    prior_rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="pos",
        record_type="card_terminal_refund_transaction",
    ).order_by(Record.id.desc()).limit(1000).all()
    prior = next((row for row in prior_rows if (row.data or {}).get("refund_id") == refund.id), None)
    if prior:
        prior_data = dict(prior.data or {})
        if prior_data.get("idempotency_key") == payload.idempotency_key:
            return {"id": prior.id, **prior_data, "idempotent": True}
        if prior_data.get("status") in {"initiating", "pending", "unknown", "quarantined"}:
            raise HTTPException(409, "A card-terminal refund is already pending; query its status before retrying")
    payment, original_record, original = _load_original_terminal_transaction(db, membership, sale, payload.original_payment_id)
    config_row = db.query(Record).filter_by(
        id=original.get("terminal_config_id"), organization_id=membership.organization_id,
        module_key="pos", record_type="card_terminal_config",
    ).first()
    config = config_row.data if config_row else None
    if not isinstance(config, dict) or not config.get("provider"):
        raise HTTPException(409, "Original card-terminal provider configuration is unavailable")
    active_refund_records = [
        item.data or {} for item in prior_rows
        if (item.data or {}).get("payment_id") == payment.id
        and (item.data or {}).get("refund_id") != refund.id
        and (item.data or {}).get("status") in {"initiating", "pending", "unknown", "approved", "quarantined"}
    ]
    already_reserved = sum((Decimal(str(item.get("amount", "0"))) for item in active_refund_records), Decimal("0.00"))
    if already_reserved + Decimal(str(refund.amount)) > Decimal(str(payment.amount)):
        raise HTTPException(409, "Card refunds cannot exceed the original provider-confirmed card payment amount")
    amount = str(Decimal(refund.amount).quantize(Decimal("0.01")))
    merchant_reference = f"ONECORE-ORG-{membership.organization_id}-REFUND-{refund.id}-{payload.idempotency_key[:24]}"
    txn = {
        "refund_id": refund.id, "return_id": pos_return.id, "sale_id": sale.id,
        "payment_id": payment.id, "provider": config["provider"],
        "terminal_config_id": config_row.id, "terminal_id": original["terminal_id"],
        "original_provider_transaction_id": original["provider_transaction_id"],
        "amount": amount, "currency": sale.currency,
        "merchant_reference": merchant_reference, "idempotency_key": payload.idempotency_key,
        "status": "initiating", "created_at": datetime.now(timezone.utc).isoformat(),
    }
    record = Record(
        organization_id=membership.organization_id, module_key="pos",
        record_type="card_terminal_refund_transaction", branch_id=sale.branch_id,
        created_by=user.id, data=txn,
    )
    db.add(record); db.flush()
    txn["record_id"] = record.id
    record.data = txn
    db.commit()
    try:
        result = card_terminals.refund_transaction(
            config["provider"], terminal_id=original["terminal_id"],
            original_transaction_id=original["provider_transaction_id"],
            amount=amount, currency=sale.currency,
            merchant_reference=merchant_reference, idempotency_key=payload.idempotency_key,
        )
    except card_terminals.CardTerminalError as exc:
        txn["status"] = "unknown"
        txn["provider_message"] = str(exc)[:300]
        record.data = txn
        db.commit()
        raise HTTPException(502, "Card refund outcome is unknown. Query refund status before retrying.")
    try:
        txn = _apply_provider_refund_result(db, refund, pos_return, txn, result, user.id)
    except HTTPException:
        txn["status"] = "quarantined"
        txn["provider_message"] = "Provider refund identity, amount or currency mismatch"
        record.data = txn
        db.commit()
        raise
    record.data = txn
    _audit(db, user, membership.organization_id, "pos.card_terminal.refund_requested",
           "pos_refund", refund.id, f"terminal={original['terminal_id']};status={result['status']}")
    db.commit()
    return {"id": record.id, **txn, "refund_status": refund.status}


@router.get("/refunds/{refund_id}/terminal/status")
def card_terminal_refund_status(refund_id: int, membership=Depends(active_membership),
        user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(membership, "read")
    _require_pos_entitlement(db, membership)
    refund, pos_return, sale = _card_refund_scope(db, membership, refund_id)
    rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="pos",
        record_type="card_terminal_refund_transaction",
    ).order_by(Record.id.desc()).limit(1000).all()
    row = next((item for item in rows if (item.data or {}).get("refund_id") == refund.id), None)
    if not row:
        raise HTTPException(404, "No card-terminal refund transaction exists for this POS refund")
    txn = dict(row.data or {})
    if txn.get("status") in {"initiating", "pending", "unknown"}:
        try:
            if txn.get("provider_transaction_id"):
                result = card_terminals.get_refund_transaction(txn["provider"], txn["provider_transaction_id"])
            else:
                result = card_terminals.refund_transaction(
                    txn["provider"], terminal_id=txn["terminal_id"],
                    original_transaction_id=txn["original_provider_transaction_id"],
                    amount=txn["amount"], currency=txn["currency"],
                    merchant_reference=txn["merchant_reference"],
                    idempotency_key=txn["idempotency_key"],
                )
        except card_terminals.CardTerminalError as exc:
            raise HTTPException(502, str(exc))
        try:
            txn = _apply_provider_refund_result(db, refund, pos_return, txn, result, user.id)
        except HTTPException as exc:
            txn["status"] = "quarantined"
            txn["provider_message"] = str(exc.detail)[:300]
            row.data = txn
            db.commit()
            raise
        row.data = txn
        _audit(db, user, membership.organization_id, "pos.card_terminal.refund_status_checked",
               "pos_refund", refund.id, f"provider_status={txn['status']}")
        db.commit()
    return {"id": row.id, **txn, "refund_status": refund.status}


@router.patch("/card-terminals/{terminal_id}")
def update_card_terminal(terminal_id: int, payload: TerminalConfigUpdate,
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_permission(membership, "manage")
    _require_pos_entitlement(db, membership)
    row = db.query(Record).filter_by(
        id=terminal_id, organization_id=membership.organization_id,
        module_key="pos", record_type="card_terminal_config",
    ).first()
    if not row or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Card terminal not found")
    data = dict(row.data or {})
    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        if value is not None:
            data[key] = value
    if "provider" in updates:
        try:
            card_terminals.provider_config(data["provider"])
        except card_terminals.CardTerminalNotConfigured as exc:
            raise HTTPException(422, str(exc))
    row.data = data
    _audit(db, user, membership.organization_id, "pos.card_terminal.updated",
           "card_terminal", row.id, f"active={data.get('active', True)}")
    db.commit()
    return _config_out(row)
