"""Safe eTIMS outbox state transitions; adapters call these after verified provider IO.

No network calls or undocumented OSCU/VSCU payloads are implemented here.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json

from sqlalchemy.orm import Session

from app.core.tax_models import TaxBranchRegistration, TaxInvoiceSnapshot, TaxTransmission, TaxTransmissionAttempt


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
    if row.attempts >= 5:
        row.status = "blocked"
        row.last_error = "Maximum OSCU attempts reached; manual KRA support review is required"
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
    receipt = str(result.get("current_receipt_number") or "").strip()
    total_receipts = str(result.get("total_receipt_number") or "").strip()
    internal_data = str(result.get("internal_data") or "").strip()
    receipt_signature = str(result.get("receipt_signature") or "").strip()
    sdc_datetime = str(result.get("sdc_datetime") or "").strip()
    branch = None
    if invoice.branch_id:
        branch = db.query(TaxBranchRegistration).filter_by(
            organization_id=invoice.organization_id, branch_id=invoice.branch_id
        ).first()
    scu_id = str(result.get("scu_id") or (branch.kra_scu_id if branch else "")).strip()
    if status == "accepted" and not all((receipt, total_receipts, internal_data, receipt_signature, sdc_datetime, scu_id)):
        raise TaxTransmissionStateError("Accepted OSCU response must include receipt counters, internal data, signature, control-unit time and SCU identity")
    rejection = str(result.get("rejection_reason") or "").strip()
    if status == "rejected" and not rejection:
        raise TaxTransmissionStateError("Rejected KRA response must include the provider rejection reason")
    row.status = status
    row.provider_correlation_id = str(result.get("correlation_id") or "")[:120]
    row.last_error = rejection[:500] if status == "rejected" else ""
    invoice.etims_status = status
    if status == "accepted":
        invoice.kra_receipt_number = receipt[:120]
        invoice.kra_qr_payload = str(result.get("qr_payload") or "")[:4000]
        invoice.kra_current_receipt_number = receipt[:20]
        invoice.kra_total_receipt_number = total_receipts[:20]
        invoice.kra_internal_data = internal_data[:26]
        invoice.kra_receipt_signature = receipt_signature[:16]
        invoice.kra_sdc_datetime = sdc_datetime[:14]
        invoice.kra_scu_id = scu_id[:18]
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



def normalize_oscu_sales_response(response: dict, scu_id: str) -> dict:
    """Normalize the documented OSCU /saveTrnsSalesOsdc response without inventing receipt data."""
    if not isinstance(response, dict):
        raise TaxTransmissionStateError("OSCU response must be a JSON object")
    result_code = str(response.get("resultCd") or "").strip()
    if result_code != "000":
        # Until the tenant's KRA error-code catalogue is loaded, non-success codes
        # are unknown outcomes rather than assumed business rejections.
        return {
            "status": "unknown",
            "correlation_id": str(response.get("resultDt") or "")[:120],
            "rejection_reason": f"OSCU result {result_code or 'missing'}: {str(response.get('resultMsg') or 'No provider message')[:400]}",
        }
    data = response.get("data")
    if not isinstance(data, dict):
        raise TaxTransmissionStateError("Successful OSCU response is missing receipt data")
    normalized = {
        "status": "accepted",
        "current_receipt_number": str(data.get("curRcptNo") or ""),
        "total_receipt_number": str(data.get("totRcptNo") or ""),
        "internal_data": str(data.get("intrlData") or ""),
        "receipt_signature": str(data.get("rcptSign") or ""),
        "sdc_datetime": str(data.get("sdcDateTime") or ""),
        "scu_id": str(scu_id or ""),
        "correlation_id": str(response.get("resultDt") or "")[:120],
    }
    if not all(normalized[key] for key in (
        "current_receipt_number", "total_receipt_number", "internal_data",
        "receipt_signature", "sdc_datetime", "scu_id",
    )):
        raise TaxTransmissionStateError("Successful OSCU response is missing required receipt identifiers")
    return normalized


