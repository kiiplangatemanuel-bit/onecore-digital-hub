"""Safe eTIMS outbox state transitions; adapters call these after verified provider IO.

No network calls or undocumented OSCU/VSCU payloads are implemented here.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json

from sqlalchemy.orm import Session

from app.core.tax_models import TaxInvoiceSnapshot, TaxTransmission, TaxTransmissionAttempt


class TaxTransmissionStateError(ValueError):
    pass


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def claim_next_transmission(db: Session):
    """Claim one queued item with SKIP LOCKED; caller commits before provider IO."""
    now = datetime.now(timezone.utc)
    row = db.query(TaxTransmission).filter(
        TaxTransmission.status == "queued",
        TaxTransmission.next_attempt_at <= now,
    ).order_by(TaxTransmission.created_at, TaxTransmission.id).with_for_update(skip_locked=True).first()
    if row is None:
        return None
    if row.attempts:
        previous = db.query(TaxTransmissionAttempt).filter_by(
            transmission_id=row.id, attempt_number=row.attempts
        ).first()
        if (previous is None or previous.outcome != "unknown"
                or not row.last_error.startswith("Provider lookup confirmed the prior request was not received")):
            raise TaxTransmissionStateError("A prior attempt exists; reconcile the provider outcome before retrying")
    row.status = "dispatching"
    row.attempts += 1
    row.last_error = ""
    db.add(TaxTransmissionAttempt(
        organization_id=row.organization_id, transmission_id=row.id,
        attempt_number=row.attempts, outcome="prepared",
        request_hash=row.request_hash,
        detail="Claimed for authorized adapter dispatch",
    ))
    return row


def mark_unknown_outcome(db: Session, transmission_id: int, detail: str, correlation_id: str = ""):
    row = db.query(TaxTransmission).filter_by(id=transmission_id).with_for_update().first()
    if row is None or row.status != "dispatching" or row.attempts < 1:
        raise TaxTransmissionStateError("Only an in-flight transmission can become unknown")
    attempt = db.query(TaxTransmissionAttempt).filter_by(
        transmission_id=row.id, attempt_number=row.attempts
    ).with_for_update().first()
    if attempt is None or attempt.outcome != "prepared":
        raise TaxTransmissionStateError("Prepared attempt evidence is missing")
    row.status = "unknown"
    row.provider_correlation_id = correlation_id[:120]
    row.last_error = detail[:500]
    attempt.outcome = "unknown"
    attempt.detail = detail[:500]
    invoice = db.query(TaxInvoiceSnapshot).filter_by(
        id=row.invoice_snapshot_id, organization_id=row.organization_id
    ).with_for_update().first()
    if invoice:
        invoice.etims_status = "unknown"
    return row


def record_provider_result(db: Session, transmission_id: int, result: dict):
    """Apply only a normalized result returned by a verified authorized adapter."""
    status = result.get("status")
    if status not in {"accepted", "rejected"}:
        raise TaxTransmissionStateError("Provider result status must be accepted or rejected")
    row = db.query(TaxTransmission).filter_by(id=transmission_id).with_for_update().first()
    if row is None or row.status not in {"dispatching", "unknown"} or row.attempts < 1:
        raise TaxTransmissionStateError("Transmission is not awaiting a provider result")
    attempt = db.query(TaxTransmissionAttempt).filter_by(
        transmission_id=row.id, attempt_number=row.attempts
    ).with_for_update().first()
    if attempt is None or attempt.outcome not in {"prepared", "unknown"}:
        raise TaxTransmissionStateError("Current attempt is not eligible for a provider result")
    invoice = db.query(TaxInvoiceSnapshot).filter_by(
        id=row.invoice_snapshot_id, organization_id=row.organization_id
    ).with_for_update().first()
    if invoice is None:
        raise TaxTransmissionStateError("Tax invoice snapshot is missing")
    receipt = str(result.get("receipt_number") or "").strip()
    invoice_number = str(result.get("invoice_number") or "").strip()
    if status == "accepted" and (not receipt or not invoice_number):
        raise TaxTransmissionStateError("Accepted KRA response must include its actual receipt and invoice identifiers")
    rejection = str(result.get("rejection_reason") or "").strip()
    if status == "rejected" and not rejection:
        raise TaxTransmissionStateError("Rejected KRA response must include the provider rejection reason")
    row.status = status
    row.provider_correlation_id = str(result.get("correlation_id") or "")[:120]
    row.last_error = rejection[:500] if status == "rejected" else ""
    invoice.etims_status = status
    if status == "accepted":
        invoice.kra_invoice_number = invoice_number[:120]
        invoice.kra_receipt_number = receipt[:120]
        invoice.kra_qr_payload = str(result.get("qr_payload") or "")[:4000]
    attempt.outcome = status
    attempt.response_digest = _digest(result)
    attempt.provider_reference = receipt[:120]
    attempt.detail = rejection[:500]
    return row, invoice


def requeue_after_provider_confirmed_absence(db: Session, transmission_id: int, *,
                                             provider_confirmed_not_received: bool):
    """Only a verified provider lookup confirming no receipt can release an unknown item."""
    if provider_confirmed_not_received is not True:
        raise TaxTransmissionStateError("A provider-confirmed not-received result is required")
    row = db.query(TaxTransmission).filter_by(id=transmission_id).with_for_update().first()
    if row is None or row.status != "unknown":
        raise TaxTransmissionStateError("Only unknown transmissions can be reconciled for retry")
    row.status = "queued"
    row.last_error = "Provider lookup confirmed the prior request was not received; safe retry authorized"
    row.next_attempt_at = datetime.now(timezone.utc)
    invoice = db.query(TaxInvoiceSnapshot).filter_by(
        id=row.invoice_snapshot_id, organization_id=row.organization_id
    ).with_for_update().first()
    if invoice:
        invoice.etims_status = "queued"
    return row


def recover_stale_dispatches(db: Session, lease_seconds: int = 120):
    """Convert abandoned in-flight dispatches to unknown; never requeue blindly."""
    if lease_seconds < 30 or lease_seconds > 3600:
        raise ValueError("Dispatch lease must be between 30 and 3600 seconds")
    cutoff = datetime.now(timezone.utc).timestamp() - lease_seconds
    stale = db.query(TaxTransmission).filter(
        TaxTransmission.status == "dispatching"
    ).with_for_update(skip_locked=True).all()
    recovered = []
    for row in stale:
        updated = row.updated_at
        if updated is None:
            continue
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        if updated.timestamp() > cutoff:
            continue
        recovered.append(mark_unknown_outcome(
            db, row.id,
            "Dispatch lease expired before a definitive provider result; provider lookup is required",
            row.provider_correlation_id,
        ))
    return recovered
