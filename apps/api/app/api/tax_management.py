"""Stage 19 tenant-scoped tax configuration, source snapshots and VAT workpapers.

KRA transmission is deliberately fail-closed until the taxpayer-specific
authorized OSCU/VSCU contract and credentials have been onboarded and tested.
"""
import hashlib
import json
import re
from urllib.parse import urlparse
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, branch_scope_ids, can_access_branch
from app.core.models import (
    AccountingInvoice, AccountingInvoiceLine, AccountingJournal, AccountingJournalLine,
    AccountingAccount, AuditEvent, Branch, InventoryProduct, Organization, POSSale, POSSaleLine, ProcurementSupplier,
)
from app.core.tax_models import (
    TaxRegistration, TaxBranchRegistration, TaxCode, TaxInvoiceSnapshot,
    TaxTransmission, TaxTransmissionAttempt, TaxCreditDebitNote, TaxPeriod, TaxItemMapping,
)
from app.services.tax_calculation import calculate_tax_line, money
from app.services.etims_crypto import decrypt_cmc_key, encrypt_cmc_key
from app.services.organization_provider_runtime import require_organization_provider
from app.services.etims_oscu import build_oscu_sales_request
from app.services.etims_outbox import mark_unknown_outcome, normalize_oscu_sales_response, record_provider_result

router = APIRouter(prefix="/api/v1/tax", tags=["KRA eTIMS and Tax Management"])
CENT = Decimal("0.01")


def _admin(membership):
    if (membership.role or "").lower() not in {"org_admin", "finance_controller", "finance_approver"}:
        raise HTTPException(403, "Organization or finance administrator role required")


def _branch(membership, branch_id):
    if branch_id and not can_access_branch(membership, branch_id):
        raise HTTPException(404, "Tax record not found")


def _audit(db, user, membership, action, kind, ident, detail=""):
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
                      action=action, resource_type=kind, resource_id=str(ident), detail=detail))


def _hash(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


def _decimal(value):
    return Decimal(str(value or 0))


class TaxRegistrationIn(BaseModel):
    kra_pin: str = Field(pattern=r"^[A-Z][0-9]{9}[A-Z]$", min_length=11, max_length=11)
    legal_name: str = Field(min_length=2, max_length=200)
    trade_name: str = Field(min_length=2, max_length=20)
    vat_registered: bool = False
    integration_mode: str = Field(default="oscu", pattern=r"^(oscu|vscu)$")
    vat_registration_number: str = Field(default="", max_length=40)
    effective_from: datetime

    @field_validator("kra_pin", mode="before")
    @classmethod
    def normalize_pin(cls, value):
        return value.strip().upper()


class TaxBranchIn(BaseModel):
    branch_id: str = Field(min_length=1, max_length=36)
    kra_branch_code: str = Field(min_length=2, max_length=2)
    device_serial: str = Field(default="", max_length=100)
    effective_from: datetime


class TaxCodeIn(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=2, max_length=120)
    kra_tax_category: str = Field(min_length=2, max_length=80)
    kra_tax_type: str = Field(pattern=r"^[A-E]$")
    treatment: str = Field(pattern=r"^(standard_rated|zero_rated|exempt|out_of_scope)$")
    rate: Decimal = Field(ge=0, le=100, decimal_places=4)
    calculation_mode: str = Field(default="exclusive", pattern=r"^(exclusive|inclusive)$")
    effective_from: datetime
    effective_to: datetime | None = None
    exemption_reason: str = Field(default="", max_length=500)
    output_tax_account_id: int | None = Field(default=None, gt=0)
    input_tax_account_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_treatment(self):
        if self.treatment == "standard_rated" and self.rate <= 0:
            raise ValueError("Standard-rated tax requires a positive rate")
        if self.treatment != "standard_rated" and self.rate != 0:
            raise ValueError("Zero-rated, exempt and out-of-scope tax codes must have a zero rate")
        if self.treatment == "exempt" and not self.exemption_reason.strip():
            raise ValueError("An exemption reason is required for exempt tax codes")
        if self.treatment == "standard_rated" and (self.output_tax_account_id is None or self.input_tax_account_id is None):
            raise ValueError("Standard-rated tax codes require both output-liability and input-tax asset GL mappings")
        if self.effective_to and self.effective_to <= self.effective_from:
            raise ValueError("Tax-code effective_to must be after effective_from")
        return self


class TaxCalculateLineIn(BaseModel):
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    discount: Decimal = Field(default=Decimal("0"), ge=0)
    tax_code_id: int = Field(gt=0)


class TaxCalculateIn(BaseModel):
    lines: list[TaxCalculateLineIn] = Field(min_length=1, max_length=200)


class TaxSourceInvoiceIn(BaseModel):
    source_type: str = Field(pattern=r"^(accounting_invoice|pos_sale)$")
    source_id: int = Field(gt=0)
    customer_pin: str = Field(default="", max_length=16)
    customer_name: str = Field(default="", max_length=60)
    payment_type_code: str = Field(default="", pattern=r"^(|0[1-7])$")

    @field_validator("customer_pin")
    @classmethod
    def valid_customer_pin(cls, value):
        value = value.strip().upper()
        if value and not re.fullmatch(r"[A-Z][0-9]{9}[A-Z]", value):
            raise ValueError("Customer KRA PIN must use the 11-character KRA PIN format")
        return value



class TaxItemMappingIn(BaseModel):
    source_type: str = Field(pattern=r"^(pos_product|accounting_account)$")
    source_id: int = Field(gt=0)
    tax_code_id: int = Field(gt=0)
    kra_item_code: str = Field(min_length=1, max_length=20)
    item_classification_code: str = Field(default="", max_length=10)
    item_name: str = Field(min_length=1, max_length=200)
    product_type: str = Field(pattern=r"^(goods|service)$")
    packaging_unit_code: str = Field(min_length=1, max_length=5)
    package_quantity: Decimal = Field(gt=0, decimal_places=2)
    quantity_unit_code: str = Field(min_length=1, max_length=5)
    country_code: str = Field(default="KE", min_length=2, max_length=5)
    effective_from: datetime
    effective_to: datetime | None = None

    @model_validator(mode="after")
    def valid_window(self):
        if self.effective_to and self.effective_to <= self.effective_from:
            raise ValueError("Item mapping effective_to must be after effective_from")
        return self


class TaxNoteIn(BaseModel):
    invoice_snapshot_id: int = Field(gt=0)
    note_type: str = Field(pattern=r"^(credit|debit)$")
    note_number: str = Field(min_length=2, max_length=80)
    reason: str = Field(min_length=5, max_length=500)
    subtotal: Decimal = Field(gt=0, decimal_places=2)
    tax_total: Decimal = Field(ge=0, decimal_places=2)
    idempotency_key: str = Field(min_length=8, max_length=100)


class TaxPeriodIn(BaseModel):
    period_code: str = Field(min_length=4, max_length=20)
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def valid_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("Tax period end date must not precede start date")
        return self



def _etims_base_url(runtime):
    if not settings.integration_etims_enabled:
        raise HTTPException(503, "eTIMS operations are disabled by the platform safety control")
    config = runtime.config
    environment = str(config.get("environment") or "sandbox").lower()
    if environment not in {"sandbox", "production"}:
        raise HTTPException(503, "Company eTIMS environment must be sandbox or production")
    default_base = "https://etims-api-sbx.kra.go.ke/etims-api" if environment == "sandbox" else "https://etims-api.kra.go.ke/etims-api"
    base_url = str(config.get("base_url") or default_base).strip().rstrip("/")
    expected_host = "etims-api-sbx.kra.go.ke" if environment == "sandbox" else "etims-api.kra.go.ke"
    parsed = urlparse(base_url)
    if (parsed.scheme != "https" or parsed.hostname != expected_host
            or parsed.path.rstrip("/") != "/etims-api"):
        raise HTTPException(503, f"Company eTIMS base URL must use the official KRA {environment} OSCU /etims-api endpoint")
    if environment == "production":
        raise HTTPException(503, "Production eTIMS dispatch remains disabled pending staging acceptance and explicit release approval")
    return base_url, environment

def _tax_codes(db, org_id, at):
    return db.query(TaxCode).filter(
        TaxCode.organization_id == org_id, TaxCode.is_active.is_(True),
        TaxCode.effective_from <= at,
        (TaxCode.effective_to.is_(None) | (TaxCode.effective_to > at)),
    ).order_by(TaxCode.id).all()


def _code_for_rate(codes, rate):
    matches = [row for row in codes if _decimal(row.rate) == _decimal(rate)]
    if len(matches) != 1:
        raise HTTPException(409, "Each source tax rate must map to exactly one active, effective-dated tax code")
    return matches[0]


@router.get("/registration")
def get_tax_registration(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    row = db.query(TaxRegistration).filter_by(organization_id=membership.organization_id).first()
    if not row:
        return {"configured": False}
    return {"configured": True, "id": row.id, "kra_pin": row.kra_pin,
            "legal_name": row.legal_name, "trade_name": row.trade_name, "vat_registered": row.vat_registered,
            "vat_registration_number": row.vat_registration_number,
            "integration_mode": row.integration_mode,
            "effective_from": row.effective_from.isoformat(), "status": row.status}


@router.put("/registration")
def save_tax_registration(payload: TaxRegistrationIn, membership=Depends(active_membership),
                          user=Depends(current_user), db: Session = Depends(get_db)):
    _admin(membership)
    row = db.query(TaxRegistration).filter_by(
        organization_id=membership.organization_id
    ).with_for_update().first()
    if row is None:
        row = TaxRegistration(organization_id=membership.organization_id,
                              created_by=user.id, updated_by=user.id, status="pending_review",
                              **payload.model_dump())
        db.add(row)
    else:
        for key, value in payload.model_dump().items():
            setattr(row, key, value)
        row.status = "pending_review"
        row.updated_by = user.id
    db.flush()
    _audit(db, user, membership, "tax.registration.submitted", "tax_registration", row.id)
    db.commit()
    return {"id": row.id, "status": row.status, "message": "Registration submitted for independent review"}


@router.post("/registration/{registration_id}/approve")
def approve_tax_registration(registration_id: int, membership=Depends(active_membership),
                             user=Depends(current_user), db: Session = Depends(get_db)):
    _admin(membership)
    row = db.query(TaxRegistration).filter_by(
        id=registration_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Tax registration not found")
    if row.updated_by == user.id:
        raise HTTPException(409, "Maker-checker control: the submitter cannot approve their own registration")
    row.status = "approved_internal"
    row.updated_by = user.id
    _audit(db, user, membership, "tax.registration.approved", "tax_registration", row.id)
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/branches")
def register_tax_branch(payload: TaxBranchIn, membership=Depends(active_membership),
                        user=Depends(current_user), db: Session = Depends(get_db)):
    _admin(membership)
    _branch(membership, payload.branch_id)
    branch = db.query(Branch).filter_by(
        id=payload.branch_id, organization_id=membership.organization_id, is_active=True
    ).first()
    if not branch:
        raise HTTPException(404, "Branch not found")
    row = db.query(TaxBranchRegistration).filter_by(
        organization_id=membership.organization_id, branch_id=payload.branch_id
    ).with_for_update().first()
    if row is None:
        row = TaxBranchRegistration(organization_id=membership.organization_id,
                                    created_by=user.id, updated_by=user.id, status="pending_review",
                                    **payload.model_dump())
        db.add(row)
    else:
        row.kra_branch_code = payload.kra_branch_code
        row.device_serial = payload.device_serial
        row.effective_from = payload.effective_from
        row.status = "pending_review"
        row.updated_by = user.id
    db.flush()
    _audit(db, user, membership, "tax.branch.submitted", "tax_branch_registration", row.id)
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/branches/{registration_id}/approve")
def approve_tax_branch(registration_id: int, membership=Depends(active_membership),
                       user=Depends(current_user), db: Session = Depends(get_db)):
    _admin(membership)
    row = db.query(TaxBranchRegistration).filter_by(
        id=registration_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Tax branch registration not found")
    if row.updated_by == user.id:
        raise HTTPException(409, "Maker-checker control: the submitter cannot approve their own registration")
    _branch(membership, row.branch_id)
    row.status = "approved_internal"
    _audit(db, user, membership, "tax.branch.approved", "tax_branch_registration", row.id)
    db.commit()
    return {"id": row.id, "status": row.status}


@router.get("/branches")
def list_tax_branches(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    q = db.query(TaxBranchRegistration).filter_by(organization_id=membership.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        q = q.filter(TaxBranchRegistration.branch_id.in_(allowed))
    return [{"id": r.id, "branch_id": r.branch_id, "kra_branch_code": r.kra_branch_code,
             "device_serial": r.device_serial, "status": r.status,
             "kra_device_id": r.kra_device_id, "kra_scu_id": r.kra_scu_id,
             "kra_mrc_number": r.kra_mrc_number,
             "device_initialized_at": r.device_initialized_at.isoformat() if r.device_initialized_at else None}
            for r in q.order_by(TaxBranchRegistration.id).all()]



@router.post("/branches/{registration_id}/initialize")
def initialize_oscu_device(registration_id: int, membership=Depends(active_membership),
                           user=Depends(current_user), db: Session = Depends(get_db)):
    """Initialize an approved OSCU device against the taxpayer's configured KRA environment."""
    _admin(membership)
    provider_runtime = require_organization_provider(db, membership.organization_id, "kra_etims")
    base_url, etims_environment = _etims_base_url(provider_runtime)
    taxpayer = db.query(TaxRegistration).filter_by(
        organization_id=membership.organization_id, status="approved_internal"
    ).first()
    if not taxpayer:
        raise HTTPException(409, "Taxpayer registration must be internally approved first")
    if str(provider_runtime.credentials.get("taxpayer_pin", "")).strip().upper() != str(taxpayer.kra_pin).strip().upper():
        raise HTTPException(409, "Company eTIMS taxpayer PIN does not match the approved organization taxpayer registration")
    if taxpayer.integration_mode != "oscu":
        raise HTTPException(409, "This organization selected VSCU; OSCU device initialization is not applicable")
    branch = db.query(TaxBranchRegistration).filter_by(
        id=registration_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not branch:
        raise HTTPException(404, "Tax branch registration not found")
    _branch(membership, branch.branch_id)
    if branch.status != "approved_internal":
        raise HTTPException(409, "Branch/till/device registration must be internally approved first")
    if not branch.device_serial.strip():
        raise HTTPException(422, "KRA-issued OSCU device serial is required")
    if str(provider_runtime.credentials.get("device_serial", "")).strip() != branch.device_serial.strip():
        raise HTTPException(409, "Company eTIMS device serial does not match the selected approved branch device")
    try:
        # Validate the encryption key before making a provider request.
        encrypt_cmc_key("preflight-key-validation")
    except (RuntimeError, ValueError):
        raise HTTPException(503, "ETIMS_ENCRYPTION_KEY must be a valid dedicated Fernet key") from None
    request_body = {
        "tin": taxpayer.kra_pin,
        "bhfld": branch.kra_branch_code,
        "dvcSrlNo": branch.device_serial,
    }
    try:
        response = httpx.post(
            f"{base_url}/selectInitOsdcInfo",
            json=request_body,
            timeout=httpx.Timeout(15.0, connect=5.0),
            follow_redirects=False,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.TimeoutException, httpx.TransportError):
        raise HTTPException(502, "KRA OSCU device initialization transport failed; no device credentials were stored") from None
    except (httpx.HTTPStatusError, ValueError):
        raise HTTPException(502, "KRA OSCU device initialization returned an invalid HTTP or JSON response") from None
    if not isinstance(payload, dict) or payload.get("resultCd") != "000":
        # Keep provider response content out of client errors and logs.
        raise HTTPException(502, "KRA OSCU device initialization was not accepted")
    info = ((payload.get("data") or {}).get("info") or {})
    if (str(info.get("tin") or "").upper() != taxpayer.kra_pin
            or str(info.get("bhfId") or "") != branch.kra_branch_code
            or not info.get("cmcKey") or not info.get("sdicId")
            or not info.get("dvcId")):
        raise HTTPException(502, "KRA OSCU initialization response did not match the registered taxpayer, branch and device")
    try:
        encrypted_key = encrypt_cmc_key(str(info["cmcKey"]))
    except (RuntimeError, ValueError):
        raise HTTPException(503, "OSCU communication key could not be encrypted; no device credentials were stored") from None
    branch.kra_device_id = str(info["dvcId"])[:20]
    branch.kra_scu_id = str(info["sdicId"])[:18]
    branch.kra_mrc_number = str(info.get("mrcNo") or "")[:11]
    branch.cmc_key_ciphertext = encrypted_key
    branch.device_initialized_at = datetime.now(timezone.utc)
    _audit(db, user, membership, "tax.oscu.device_initialized", "tax_branch_registration",
           branch.id, f"mode=oscu; environment={etims_environment}; device={branch.kra_device_id}; scu={branch.kra_scu_id}")
    db.commit()
    return {"id": branch.id, "device_initialized": True, "kra_device_id": branch.kra_device_id,
            "kra_scu_id": branch.kra_scu_id, "kra_mrc_number": branch.kra_mrc_number,
            "initialized_at": branch.device_initialized_at.isoformat(),
            "communication_key_stored_encrypted": True}

@router.post("/codes")
def create_tax_code(payload: TaxCodeIn, membership=Depends(active_membership),
                    user=Depends(current_user), db: Session = Depends(get_db)):
    _admin(membership)
    if payload.output_tax_account_id:
        from app.core.models import AccountingAccount
        account = db.query(AccountingAccount).filter_by(
            id=payload.output_tax_account_id, organization_id=membership.organization_id,
            account_type="liability", is_active=True
        ).first()
        if not account:
            raise HTTPException(422, "Output tax account must be an active tenant liability account")
    if payload.input_tax_account_id:
        from app.core.models import AccountingAccount
        account = db.query(AccountingAccount).filter_by(
            id=payload.input_tax_account_id, organization_id=membership.organization_id,
            account_type="asset", is_active=True
        ).first()
        if not account:
            raise HTTPException(422, "Input tax account must be an active tenant asset account")
    existing_versions = db.query(TaxCode).filter_by(
        organization_id=membership.organization_id, code=payload.code
    ).all()
    for existing in existing_versions:
        existing_end = existing.effective_to
        if (existing_end is None or existing_end > payload.effective_from) and (
            payload.effective_to is None or existing.effective_from < payload.effective_to
        ):
            raise HTTPException(409, "Tax-code effective periods for the same code cannot overlap")
    row = TaxCode(organization_id=membership.organization_id, created_by=user.id,
                  approved_by=None, is_active=False, **payload.model_dump())
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Tax code version already exists") from None
    _audit(db, user, membership, "tax.code.created", "tax_code", row.id)
    db.commit()
    return {"id": row.id, "code": row.code, "is_active": False, "status": "pending_approval"}


@router.post("/codes/{tax_code_id}/approve")
def approve_tax_code(tax_code_id: int, membership=Depends(active_membership),
                     user=Depends(current_user), db: Session = Depends(get_db)):
    _admin(membership)
    row = db.query(TaxCode).filter_by(
        id=tax_code_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Tax code not found")
    if row.created_by == user.id:
        raise HTTPException(409, "Maker-checker control: the creator cannot approve their own tax code")
    row.approved_by = user.id
    row.is_active = True
    _audit(db, user, membership, "tax.code.approved", "tax_code", row.id)
    db.commit()
    return {"id": row.id, "code": row.code, "is_active": True}


@router.get("/codes")
def list_tax_codes(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    rows = db.query(TaxCode).filter_by(organization_id=membership.organization_id).order_by(TaxCode.code, TaxCode.effective_from.desc()).all()
    return [{"id": r.id, "code": r.code, "name": r.name, "kra_tax_category": r.kra_tax_category,
             "treatment": r.treatment, "rate": str(r.rate), "kra_tax_type": r.kra_tax_type, "calculation_mode": r.calculation_mode,
             "effective_from": r.effective_from.isoformat(), "effective_to": r.effective_to.isoformat() if r.effective_to else None,
             "is_active": r.is_active, "approved_by": r.approved_by} for r in rows]


@router.post("/calculate")
def calculate_tax(payload: TaxCalculateIn, membership=Depends(active_membership),
                  db: Session = Depends(get_db)):
    require_permission(membership, "create")
    codes = {row.id: row for row in _tax_codes(db, membership.organization_id, datetime.now(timezone.utc))}
    result, subtotal, tax_total, total = [], Decimal("0.00"), Decimal("0.00"), Decimal("0.00")
    for line in payload.lines:
        code = codes.get(line.tax_code_id)
        if not code:
            raise HTTPException(422, "Tax code is inactive or outside its effective period")
        try:
            calc = calculate_tax_line(quantity=line.quantity, unit_price=line.unit_price,
                                      discount=line.discount, rate=code.rate,
                                      calculation_mode=code.calculation_mode)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        subtotal += _decimal(calc["taxable_amount"])
        tax_total += _decimal(calc["tax"])
        total += _decimal(calc["total"])
        result.append({"tax_code_id": code.id, "code": code.code, "treatment": code.treatment,
                       "rate": str(code.rate), **calc})
    return {"lines": result, "subtotal": str(money(subtotal)),
            "tax_total": str(money(tax_total)), "total": str(money(total)),
            "currency": "KES", "statutory_status": "calculation_workpaper_not_tax_advice"}



@router.post("/items/mappings", status_code=201)
def create_tax_item_mapping(payload: TaxItemMappingIn, membership=Depends(active_membership),
                            user=Depends(current_user), db: Session = Depends(get_db)):
    _admin(membership)
    if payload.source_type == "pos_product":
        source = db.query(InventoryProduct).filter_by(
            id=payload.source_id, organization_id=membership.organization_id, is_active=True
        ).first()
    else:
        source = db.query(AccountingAccount).filter_by(
            id=payload.source_id, organization_id=membership.organization_id,
            is_active=True, allow_posting=True
        ).first()
    if not source:
        raise HTTPException(404, "Tenant source product or posting account not found")
    tax_code = db.query(TaxCode).filter_by(
        id=payload.tax_code_id, organization_id=membership.organization_id, is_active=True
    ).filter(TaxCode.effective_from <= payload.effective_from,
             (TaxCode.effective_to.is_(None) | (TaxCode.effective_to > payload.effective_from))).first()
    if not tax_code:
        raise HTTPException(422, "Select an active tenant tax code effective on the item mapping start date")
    versions = db.query(TaxItemMapping).filter_by(
        organization_id=membership.organization_id,
        source_type=payload.source_type, source_id=payload.source_id
    ).all()
    for old in versions:
        if (old.effective_to is None or old.effective_to > payload.effective_from) and (
            payload.effective_to is None or old.effective_from < payload.effective_to
        ):
            raise HTTPException(409, "KRA item mapping effective periods cannot overlap")
    row = TaxItemMapping(organization_id=membership.organization_id,
        created_by=user.id, approved_by=None, is_active=False, **payload.model_dump())
    db.add(row)
    db.flush()
    _audit(db, user, membership, "tax.item_mapping.created", "tax_item_mapping", row.id)
    db.commit()
    return {"id": row.id, "is_active": False, "status": "pending_approval"}


@router.post("/items/mappings/{mapping_id}/approve")
def approve_tax_item_mapping(mapping_id: int, membership=Depends(active_membership),
                             user=Depends(current_user), db: Session = Depends(get_db)):
    _admin(membership)
    row = db.query(TaxItemMapping).filter_by(
        id=mapping_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "KRA item mapping not found")
    if row.created_by == user.id:
        raise HTTPException(409, "Maker-checker control: mapping creator cannot approve their own mapping")
    row.approved_by = user.id
    row.is_active = True
    _audit(db, user, membership, "tax.item_mapping.approved", "tax_item_mapping", row.id)
    db.commit()
    return {"id": row.id, "is_active": True}


@router.get("/items/mappings")
def list_tax_item_mappings(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    rows = db.query(TaxItemMapping).filter_by(
        organization_id=membership.organization_id
    ).order_by(TaxItemMapping.source_type, TaxItemMapping.source_id, TaxItemMapping.effective_from.desc()).all()
    return [{"id": r.id, "source_type": r.source_type, "source_id": r.source_id,
             "tax_code_id": r.tax_code_id, "kra_item_code": r.kra_item_code, "item_name": r.item_name,
             "product_type": r.product_type, "packaging_unit_code": r.packaging_unit_code,
             "package_quantity": str(r.package_quantity), "quantity_unit_code": r.quantity_unit_code,
             "is_active": r.is_active, "approved_by": r.approved_by} for r in rows]


def _item_mapping(db, org_id, source_type, source_id, at):
    rows = db.query(TaxItemMapping).filter(
        TaxItemMapping.organization_id == org_id,
        TaxItemMapping.source_type == source_type,
        TaxItemMapping.source_id == source_id,
        TaxItemMapping.is_active.is_(True),
        TaxItemMapping.effective_from <= at,
        (TaxItemMapping.effective_to.is_(None) | (TaxItemMapping.effective_to > at)),
    ).all()
    if len(rows) != 1:
        raise HTTPException(409, "Every invoice line must have exactly one approved, effective KRA item mapping")
    return rows[0]


@router.post("/invoices/from-source", status_code=201)
def create_tax_invoice_snapshot(payload: TaxSourceInvoiceIn, membership=Depends(active_membership),
                                user=Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "create")
    registration = db.query(TaxRegistration).filter_by(
        organization_id=membership.organization_id, status="approved_internal"
    ).first()
    if not registration:
        raise HTTPException(409, "An internally approved organization tax registration is required")
    now = datetime.now(timezone.utc)
    lines, branch_id, currency, issue_date, invoice_ref, direction = [], None, "KES", now, "", "output"
    if payload.source_type == "accounting_invoice":
        source = db.query(AccountingInvoice).filter_by(
            id=payload.source_id, organization_id=membership.organization_id, status="posted"
        ).first()
        if not source:
            raise HTTPException(404, "Posted accounting invoice not found")
        branch_id = source.branch_id
        _branch(membership, branch_id)
        currency, issue_date, invoice_ref = source.currency, source.issue_date, source.invoice_number
        direction = "input" if source.invoice_type == "payable" else "output"
        if direction == "input":
            supplier = db.query(ProcurementSupplier).filter_by(
                id=source.supplier_id, organization_id=membership.organization_id, is_active=True
            ).first()
            supplier_pin = (supplier.tax_pin or "").strip().upper() if supplier else ""
            if not re.fullmatch(r"[A-Z][0-9]{9}[A-Z]", supplier_pin):
                raise HTTPException(409, "A valid supplier KRA PIN is required on the tenant supplier record before capturing input tax")
            payload.customer_pin = supplier_pin
            payload.customer_name = supplier.name[:60]
        source_lines = db.query(AccountingInvoiceLine).filter_by(
            invoice_id=source.id, organization_id=membership.organization_id
        ).order_by(AccountingInvoiceLine.id).all()
        for line in source_lines:
            mapping = _item_mapping(db, membership.organization_id, "accounting_account", line.account_id, source.issue_date)
            lines.append({"description": line.description, "quantity": str(line.quantity),
                          "unit_price": str(line.unit_price), "subtotal": str(line.subtotal),
                          "tax_rate": str(line.tax_rate), "tax_amount": str(line.tax_amount),
                          "total": str(line.total), "tax_code_id": mapping.tax_code_id, "kra_item_code": mapping.kra_item_code,
                          "item_classification_code": mapping.item_classification_code,
                          "item_name": mapping.item_name, "product_type": mapping.product_type,
                          "packaging_unit_code": mapping.packaging_unit_code,
                          "package_quantity": str(mapping.package_quantity),
                          "quantity_unit_code": mapping.quantity_unit_code,
                          "country_code": mapping.country_code})
        source_subtotal, source_tax, source_total = _decimal(source.subtotal), _decimal(source.tax_total), _decimal(source.total)
    else:
        source = db.query(POSSale).filter_by(
            id=payload.source_id, organization_id=membership.organization_id, status="posted"
        ).first()
        if not source:
            raise HTTPException(404, "Posted POS sale not found")
        branch_id = source.branch_id
        _branch(membership, branch_id)
        branch_reg = db.query(TaxBranchRegistration).filter_by(
            organization_id=membership.organization_id, branch_id=branch_id, status="approved_internal"
        ).first()
        if not branch_reg:
            raise HTTPException(409, "An internally approved KRA branch/till/device registration is required for this POS branch")
        currency, issue_date, invoice_ref = source.currency, source.created_at, f"POS-{source.id}"
        source_lines = db.query(POSSaleLine).filter_by(
            sale_id=source.id, organization_id=membership.organization_id
        ).order_by(POSSaleLine.id).all()
        for line in source_lines:
            mapping = _item_mapping(db, membership.organization_id, "pos_product", line.product_id, source.created_at)
            product = db.query(InventoryProduct).filter_by(
                id=line.product_id, organization_id=membership.organization_id
            ).first()
            lines.append({"description": mapping.item_name, "quantity": str(line.quantity),
                          "unit_price": str(line.unit_price),
                          "subtotal": str(money(_decimal(line.line_total) - _decimal(line.tax_amount))),
                          "tax_rate": str(line.tax_rate), "tax_amount": str(line.tax_amount),
                          "total": str(line.line_total), "tax_code_id": mapping.tax_code_id, "kra_item_code": mapping.kra_item_code,
                          "item_classification_code": mapping.item_classification_code,
                          "item_name": mapping.item_name, "product_type": mapping.product_type,
                          "packaging_unit_code": mapping.packaging_unit_code,
                          "package_quantity": str(mapping.package_quantity),
                          "quantity_unit_code": mapping.quantity_unit_code,
                          "country_code": mapping.country_code})
        source_subtotal, source_tax, source_total = (_decimal(source.subtotal_amount) - _decimal(source.discount_amount), _decimal(source.tax_amount), _decimal(source.total_amount))
    if not lines:
        raise HTTPException(409, "Source invoice has no tax lines")
    if branch_id and not db.query(TaxBranchRegistration).filter_by(
        organization_id=membership.organization_id, branch_id=branch_id, status="approved_internal"
    ).first():
        raise HTTPException(409, "An internally approved KRA branch/till/device registration is required for this invoice branch")
    calculated_subtotal = sum((_decimal(x["subtotal"]) for x in lines), Decimal("0.00"))
    calculated_tax = sum((_decimal(x["tax_amount"]) for x in lines), Decimal("0.00"))
    calculated_total = sum((_decimal(x["total"]) for x in lines), Decimal("0.00"))
    if (money(calculated_subtotal) != money(source_subtotal)
            or money(calculated_tax) != money(source_tax)
            or money(calculated_total) != money(source_total)):
        raise HTTPException(409, "Source invoice line totals do not reconcile to its posted header")
    for line in lines:
        code = db.query(TaxCode).filter_by(
            id=line["tax_code_id"], organization_id=membership.organization_id, is_active=True
        ).filter(TaxCode.effective_from <= issue_date,
                 (TaxCode.effective_to.is_(None) | (TaxCode.effective_to > issue_date))).first()
        if not code:
            raise HTTPException(409, "Invoice line tax code is not approved or not effective on the invoice date")
        if _decimal(code.rate) != _decimal(line["tax_rate"]):
            raise HTTPException(409, "Invoice line tax rate does not match its approved KRA tax code")
        if code.calculation_mode != "exclusive":
            raise HTTPException(409, "POS and accounting source invoices currently supply tax-exclusive amounts; inclusive tax codes require a source workflow that records inclusive totals")
        expected_tax = money(_decimal(line["subtotal"]) * _decimal(code.rate) / Decimal("100"))
        if expected_tax != money(line["tax_amount"]):
            raise HTTPException(409, "Source invoice tax amount does not match the approved tax code calculation")
        line.update({"tax_code": code.code, "kra_tax_category": code.kra_tax_category,
                     "kra_tax_type": code.kra_tax_type, "treatment": code.treatment,
                     "calculation_mode": code.calculation_mode})
    snapshot_payload = {"organization_id": membership.organization_id, "source_type": payload.source_type,
                        "source_id": payload.source_id, "source_revision": 1, "branch_id": branch_id,
                        "invoice_reference": invoice_ref, "issue_date": issue_date.isoformat(),
                        "currency": currency, "customer_pin": payload.customer_pin,
                        "customer_name": payload.customer_name, "payment_type_code": payload.payment_type_code,
                        "lines": lines,
                        "subtotal": str(money(source_subtotal)), "tax_total": str(money(source_tax)),
                        "total": str(money(source_total)), "tax_direction": direction}
    snapshot_hash = _hash(snapshot_payload)
    prior = db.query(TaxInvoiceSnapshot).filter_by(
        organization_id=membership.organization_id, source_type=payload.source_type,
        source_id=payload.source_id, source_revision=1
    ).first()
    if prior:
        if prior.snapshot_hash != snapshot_hash:
            raise HTTPException(409, "Source invoice has changed since its immutable tax snapshot was created")
        return {"id": prior.id, "snapshot_hash": prior.snapshot_hash, "status": prior.etims_status, "idempotent_replay": True}
    row = TaxInvoiceSnapshot(organization_id=membership.organization_id, branch_id=branch_id,
        source_type=payload.source_type, source_id=payload.source_id, source_revision=1,
        tax_direction=direction, invoice_reference=invoice_ref, issue_date=issue_date,
        currency=currency, customer_pin=payload.customer_pin,
        customer_name=payload.customer_name, payment_type_code=payload.payment_type_code, lines=lines,
        subtotal=money(source_subtotal), tax_total=money(source_tax), total=money(source_total),
        snapshot_hash=snapshot_hash,
        etims_status="pending_purchase_confirmation" if direction == "input" else "not_submitted",
        created_by=user.id)
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A tax snapshot already exists for this source invoice") from None
    _audit(db, user, membership, "tax.invoice.snapshot_created", "tax_invoice_snapshot", row.id,
           f"source={payload.source_type}:{payload.source_id}; hash={snapshot_hash}")
    db.commit()
    return {"id": row.id, "snapshot_hash": row.snapshot_hash, "status": row.etims_status,
            "source_type": row.source_type, "source_id": row.source_id, "total": str(row.total)}


@router.get("/invoices")
def list_tax_invoices(start_date: date | None = None, end_date: date | None = None,
                      membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    q = db.query(TaxInvoiceSnapshot).filter_by(organization_id=membership.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        q = q.filter(TaxInvoiceSnapshot.branch_id.in_(allowed))
    if start_date:
        q = q.filter(TaxInvoiceSnapshot.issue_date >= datetime.combine(start_date, time.min, tzinfo=timezone.utc))
    if end_date:
        q = q.filter(TaxInvoiceSnapshot.issue_date < datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc))
    return [{"id": r.id, "source_type": r.source_type, "source_id": r.source_id,
             "direction": r.tax_direction, "invoice_reference": r.invoice_reference,
             "issue_date": r.issue_date.isoformat(), "subtotal": str(r.subtotal),
             "tax_total": str(r.tax_total), "total": str(r.total),
             "etims_status": r.etims_status, "snapshot_hash": r.snapshot_hash,
             "kra_receipt_number": r.kra_receipt_number,
             "kra_current_receipt_number": r.kra_current_receipt_number,
             "kra_total_receipt_number": r.kra_total_receipt_number,
             "kra_scu_id": r.kra_scu_id,
             "kra_sdc_datetime": r.kra_sdc_datetime,
             "qr_payload_available": bool(r.kra_qr_payload)}
            for r in q.order_by(TaxInvoiceSnapshot.issue_date.desc(), TaxInvoiceSnapshot.id.desc()).limit(500).all()]


@router.post("/invoices/{snapshot_id}/enqueue", status_code=202)
def enqueue_etims_transmission(snapshot_id: int, membership=Depends(active_membership),
                               user=Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "create")
    row = db.query(TaxInvoiceSnapshot).filter_by(
        id=snapshot_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Tax invoice snapshot not found")
    _branch(membership, row.branch_id)
    if row.tax_direction != "output":
        raise HTTPException(409, "Supplier input-tax invoices are captured for VAT evidence; they must not be transmitted as your sales invoices")
    if row.etims_status in {"accepted", "rejected"}:
        raise HTTPException(409, "A terminal KRA invoice result cannot be resubmitted")
    registration = db.query(TaxRegistration).filter_by(
        organization_id=membership.organization_id, status="approved_internal"
    ).first()
    if not registration:
        raise HTTPException(409, "Verified taxpayer registration is required")
    if row.branch_id and not db.query(TaxBranchRegistration).filter_by(
        organization_id=membership.organization_id, branch_id=row.branch_id, status="approved_internal"
    ).first():
        raise HTTPException(409, "Verified KRA branch/till/device registration is required")
    key = f"etims-invoice:{row.id}:{row.snapshot_hash}"
    existing = db.query(TaxTransmission).filter_by(
        organization_id=membership.organization_id, invoice_snapshot_id=row.id
    ).first()
    if existing:
        return {"id": existing.id, "status": existing.status, "idempotent_replay": True}
    transmission = TaxTransmission(organization_id=membership.organization_id,
        invoice_snapshot_id=row.id, idempotency_key=key, request_hash=row.snapshot_hash,
        status="queued", created_by=user.id)
    db.add(transmission)
    row.etims_status = "queued"
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate eTIMS transmission prevented") from None
    _audit(db, user, membership, "tax.etims.queued", "tax_transmission", transmission.id,
           f"invoice_snapshot={row.id}; request_hash={row.snapshot_hash}")
    db.commit()
    return {"id": transmission.id, "status": transmission.status, "idempotency_key": transmission.idempotency_key}


@router.get("/transmissions")
def list_transmissions(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    q = db.query(TaxTransmission).filter_by(organization_id=membership.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        q = q.join(TaxInvoiceSnapshot, TaxInvoiceSnapshot.id == TaxTransmission.invoice_snapshot_id).filter(
            TaxInvoiceSnapshot.branch_id.in_(allowed)
        )
    rows = q.order_by(TaxTransmission.created_at.desc()).limit(500).all()
    return [{"id": r.id, "invoice_snapshot_id": r.invoice_snapshot_id, "status": r.status,
             "attempts": r.attempts, "provider_correlation_id": r.provider_correlation_id,
             "last_error": r.last_error, "created_at": r.created_at.isoformat()} for r in rows]



@router.get("/transmissions/{transmission_id}/attempts")
def list_transmission_attempts(transmission_id: int, membership=Depends(active_membership),
                               db: Session = Depends(get_db)):
    require_permission(membership, "read")
    transmission_q = db.query(TaxTransmission).filter_by(
        id=transmission_id, organization_id=membership.organization_id
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        transmission_q = transmission_q.join(
            TaxInvoiceSnapshot, TaxInvoiceSnapshot.id == TaxTransmission.invoice_snapshot_id
        ).filter(TaxInvoiceSnapshot.branch_id.in_(allowed))
    transmission = transmission_q.first()
    if not transmission:
        raise HTTPException(404, "Transmission not found")
    rows = db.query(TaxTransmissionAttempt).filter_by(
        organization_id=membership.organization_id, transmission_id=transmission.id
    ).order_by(TaxTransmissionAttempt.attempt_number).all()
    return [{"attempt_number": r.attempt_number, "outcome": r.outcome,
             "request_hash": r.request_hash, "response_digest": r.response_digest,
             "provider_reference": r.provider_reference, "detail": r.detail,
             "created_at": r.created_at.isoformat()} for r in rows]

@router.post("/transmissions/{transmission_id}/dispatch", status_code=202)
def dispatch_etims_transmission(transmission_id: int, membership=Depends(active_membership),
                                user=Depends(current_user), db: Session = Depends(get_db)):
    """Dispatch one immutable sales snapshot through the approved KRA OSCU v2.0 endpoint."""
    _admin(membership)
    row = db.query(TaxTransmission).filter_by(
        id=transmission_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Transmission not found")
    if row.status != "queued":
        raise HTTPException(409, "Only queued transmissions can be dispatched; unknown outcomes must be reconciled before retry")
    if row.attempts >= 5:
        raise HTTPException(409, "Maximum OSCU attempts reached; manual KRA support review is required")
    if row.attempts:
        previous = db.query(TaxTransmissionAttempt).filter_by(
            transmission_id=row.id, attempt_number=row.attempts
        ).first()
        if (previous is None or previous.outcome != "unknown"
                or not row.last_error.startswith("Provider lookup confirmed the prior request was not received")):
            raise HTTPException(409, "A previous dispatch exists; only provider-confirmed non-receipt can authorize another attempt")
    provider_runtime = require_organization_provider(db, membership.organization_id, "kra_etims")
    base_url, etims_environment = _etims_base_url(provider_runtime)
    taxpayer = db.query(TaxRegistration).filter_by(
        organization_id=membership.organization_id, status="approved_internal",
        integration_mode="oscu"
    ).first()
    if not taxpayer:
        raise HTTPException(409, "An internally approved OSCU taxpayer registration is required")
    if str(provider_runtime.credentials.get("taxpayer_pin", "")).strip().upper() != str(taxpayer.kra_pin).strip().upper():
        raise HTTPException(409, "Company eTIMS taxpayer PIN does not match the approved organization taxpayer registration")
    invoice = db.query(TaxInvoiceSnapshot).filter_by(
        id=row.invoice_snapshot_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not invoice or invoice.tax_direction != "output":
        raise HTTPException(409, "Only a sales/output invoice snapshot can be sent to KRA")
    if not invoice.branch_id:
        raise HTTPException(409, "A KRA-registered branch is required before eTIMS submission")
    _branch(membership, invoice.branch_id)
    branch = db.query(TaxBranchRegistration).filter_by(
        organization_id=membership.organization_id, branch_id=invoice.branch_id,
        status="approved_internal"
    ).with_for_update().first()
    if not branch or not branch.device_initialized_at or not branch.cmc_key_ciphertext or not branch.kra_scu_id:
        raise HTTPException(409, "The KRA-approved OSCU device must be initialized before invoice transmission")
    if str(provider_runtime.credentials.get("device_serial", "")).strip() != branch.device_serial.strip():
        raise HTTPException(409, "Company eTIMS device serial does not match the invoice branch's approved device")
    try:
        cmc_key = decrypt_cmc_key(branch.cmc_key_ciphertext)
        payload = build_oscu_sales_request(
            taxpayer=taxpayer, branch=branch, invoice=invoice, cmc_key=cmc_key,
            register_id=f"OC-{user.id}",
        )
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from None
    safe_payload = {key: value for key, value in payload.items() if key != "cmcKey"}
    request_hash = _hash(safe_payload)
    row.status = "dispatching"
    row.attempts += 1
    row.request_hash = request_hash
    row.last_error = ""
    db.add(TaxTransmissionAttempt(
        organization_id=membership.organization_id, transmission_id=row.id,
        attempt_number=row.attempts, outcome="prepared", request_hash=request_hash,
        detail=f"OSCU {etims_environment} dispatch prepared",
    ))
    _audit(db, user, membership, "tax.etims.dispatch_started", "tax_transmission", row.id,
           f"environment={etims_environment}; request_hash={request_hash}")
    db.commit()
    try:
        response = httpx.post(
            f"{base_url}/saveTrnsSalesOsdc",
            json=payload,
            timeout=httpx.Timeout(25.0, connect=5.0),
            follow_redirects=False,
        )
        response.raise_for_status()
        provider_response = response.json()
    except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError, ValueError):
        mark_unknown_outcome(
            db, row.id,
            "OSCU dispatch may have reached KRA but no definitive response was received; provider reconciliation is required",
        )
        db.commit()
        return {"id": row.id, "status": "unknown",
                "message": "KRA outcome is unknown. Automatic retry is blocked until provider reconciliation."}
    try:
        normalized = normalize_oscu_sales_response(provider_response, branch.kra_scu_id)
    except ValueError:
        mark_unknown_outcome(db, row.id, "KRA returned an incomplete OSCU response; provider reconciliation is required")
        db.commit()
        return {"id": row.id, "status": "unknown",
                "message": "KRA response could not be safely interpreted; automatic retry is blocked."}
    if normalized["status"] != "accepted":
        mark_unknown_outcome(
            db, row.id, normalized.get("rejection_reason", "KRA returned a non-success result"),
            normalized.get("correlation_id", ""),
        )
        db.commit()
        return {"id": row.id, "status": "unknown",
                "message": "KRA returned a non-success result. Reconcile with KRA before any retry.",
                "provider_correlation_id": normalized.get("correlation_id", "")}
    record_provider_result(db, row.id, normalized)
    _audit(db, user, membership, "tax.etims.accepted", "tax_transmission", row.id,
           f"receipt={normalized['current_receipt_number']}; scu={branch.kra_scu_id}")
    db.commit()
    return {"id": row.id, "status": "accepted",
            "current_receipt_number": normalized["current_receipt_number"],
            "total_receipt_number": normalized["total_receipt_number"],
            "scu_id": branch.kra_scu_id,
            "qr_payload_available": False,
            "receipt_signature_stored": True,
            "internal_data_stored": True}


@router.post("/credit-debit-notes", status_code=201)
def create_tax_note(payload: TaxNoteIn, membership=Depends(active_membership),
                    user=Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "create")
    invoice = db.query(TaxInvoiceSnapshot).filter_by(
        id=payload.invoice_snapshot_id, organization_id=membership.organization_id
    ).first()
    if not invoice:
        raise HTTPException(404, "Original tax invoice not found")
    _branch(membership, invoice.branch_id)
    if invoice.tax_direction != "output" or invoice.etims_status != "accepted" or not invoice.kra_receipt_number:
        raise HTTPException(409, "Credit/debit notes require an original KRA-accepted sales invoice and receipt reference")
    total = money(payload.subtotal + payload.tax_total)
    if payload.note_type == "credit":
        prior_credits = db.query(func.coalesce(func.sum(TaxCreditDebitNote.total), 0)).filter(
            TaxCreditDebitNote.organization_id == membership.organization_id,
            TaxCreditDebitNote.invoice_snapshot_id == invoice.id,
            TaxCreditDebitNote.note_type == "credit",
            TaxCreditDebitNote.status.in_(("pending_review", "approved", "queued", "unknown", "accepted")),
        ).scalar() or 0
        prior_credit_tax = db.query(func.coalesce(func.sum(TaxCreditDebitNote.tax_total), 0)).filter(
            TaxCreditDebitNote.organization_id == membership.organization_id,
            TaxCreditDebitNote.invoice_snapshot_id == invoice.id,
            TaxCreditDebitNote.note_type == "credit",
            TaxCreditDebitNote.status.in_(("pending_review", "approved", "queued", "unknown", "accepted")),
        ).scalar() or 0
        if money(_decimal(prior_credits) + total) > money(invoice.total):
            raise HTTPException(422, "Cumulative credit notes cannot exceed the original invoice value")
        if money(_decimal(prior_credit_tax) + _decimal(payload.tax_total)) > money(invoice.tax_total):
            raise HTTPException(422, "Cumulative credit-note tax cannot exceed the original invoice tax")
        if money(payload.tax_total) > money(invoice.tax_total):
            raise HTTPException(422, "Credit-note tax cannot exceed the original invoice tax")
    prior = db.query(TaxCreditDebitNote).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if prior:
        return {"id": prior.id, "status": prior.status, "idempotent_replay": True}
    row = TaxCreditDebitNote(organization_id=membership.organization_id, branch_id=invoice.branch_id,
        invoice_snapshot_id=invoice.id, note_type=payload.note_type, note_number=payload.note_number,
        reason=payload.reason, lines=[{"description": payload.reason, "subtotal": str(money(payload.subtotal)),
                                      "tax_total": str(money(payload.tax_total)), "total": str(total)}],
        subtotal=money(payload.subtotal), tax_total=money(payload.tax_total), total=total,
        idempotency_key=payload.idempotency_key, status="pending_review", created_by=user.id)
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate tax note prevented") from None
    _audit(db, user, membership, "tax.note.created", "tax_credit_debit_note", row.id,
           f"type={row.note_type}; original_invoice={invoice.id}")
    db.commit()
    return {"id": row.id, "status": row.status, "original_invoice_id": invoice.id}



@router.post("/credit-debit-notes/{note_id}/approve")
def approve_tax_note(note_id: int, membership=Depends(active_membership),
                     user=Depends(current_user), db: Session = Depends(get_db)):
    _admin(membership)
    row = db.query(TaxCreditDebitNote).filter_by(
        id=note_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Tax credit/debit note not found")
    _branch(membership, row.branch_id)
    if row.created_by == user.id:
        raise HTTPException(409, "Maker-checker control: the creator cannot approve their own tax note")
    if row.status != "pending_review":
        raise HTTPException(409, "Only pending tax notes can be approved")
    original = db.query(TaxInvoiceSnapshot).filter_by(
        id=row.invoice_snapshot_id, organization_id=membership.organization_id,
        etims_status="accepted"
    ).first()
    if not original or not original.kra_receipt_number:
        raise HTTPException(409, "Original KRA-accepted invoice evidence is required")
    row.status = "approved"
    row.reviewed_by = user.id
    _audit(db, user, membership, "tax.note.approved", "tax_credit_debit_note", row.id)
    db.commit()
    return {"id": row.id, "status": row.status, "original_invoice_id": original.id,
            "message": "Approved note is recorded; KRA submission remains blocked until the authorized adapter is enabled"}

@router.get("/credit-debit-notes")
def list_tax_notes(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    q = db.query(TaxCreditDebitNote).filter_by(organization_id=membership.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        q = q.filter(TaxCreditDebitNote.branch_id.in_(allowed))
    return [{"id": r.id, "invoice_snapshot_id": r.invoice_snapshot_id, "note_type": r.note_type,
             "note_number": r.note_number, "reason": r.reason, "subtotal": str(r.subtotal),
             "tax_total": str(r.tax_total), "total": str(r.total), "status": r.status,
             "reviewed_by": r.reviewed_by} for r in q.order_by(TaxCreditDebitNote.created_at.desc()).limit(500).all()]

def _vat_report(db, membership, start_date, end_date):
    q = db.query(TaxInvoiceSnapshot).filter(
        TaxInvoiceSnapshot.organization_id == membership.organization_id,
        TaxInvoiceSnapshot.issue_date >= datetime.combine(start_date, time.min, tzinfo=timezone.utc),
        TaxInvoiceSnapshot.issue_date < datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc),
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        q = q.filter(TaxInvoiceSnapshot.branch_id.in_(allowed))
    invoices = q.order_by(TaxInvoiceSnapshot.issue_date, TaxInvoiceSnapshot.id).all()
    output_tax = sum((_decimal(r.tax_total) for r in invoices if r.tax_direction == "output"), Decimal("0.00"))
    input_tax = sum((_decimal(r.tax_total) for r in invoices if r.tax_direction == "input" and r.etims_status == "purchase_confirmed"), Decimal("0.00"))
    unconfirmed_input_tax = sum((_decimal(r.tax_total) for r in invoices if r.tax_direction == "input" and r.etims_status != "purchase_confirmed"), Decimal("0.00"))
    breakdown = {}
    for invoice in invoices:
        for line in (invoice.lines or []):
            key = (invoice.tax_direction, str(line.get("tax_code") or "unmapped"),
                   str(line.get("treatment") or "unknown"), str(line.get("tax_rate") or "0"))
            item = breakdown.setdefault(key, {"direction": key[0], "tax_code": key[1],
                "treatment": key[2], "rate": key[3], "invoice_lines": 0,
                "taxable_base": Decimal("0.00"), "tax": Decimal("0.00")})
            item["invoice_lines"] += 1
            item["taxable_base"] += _decimal(line.get("subtotal"))
            item["tax"] += _decimal(line.get("tax_amount"))
    notes_q = db.query(TaxCreditDebitNote).filter(
        TaxCreditDebitNote.organization_id == membership.organization_id,
        TaxCreditDebitNote.created_at >= datetime.combine(start_date, time.min, tzinfo=timezone.utc),
        TaxCreditDebitNote.created_at < datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc),
        TaxCreditDebitNote.status == "accepted",
    )
    if allowed is not None:
        notes_q = notes_q.filter(TaxCreditDebitNote.branch_id.in_(allowed))
    notes = notes_q.all()
    pending_notes_q = db.query(TaxCreditDebitNote).filter(
        TaxCreditDebitNote.organization_id == membership.organization_id,
        TaxCreditDebitNote.created_at >= datetime.combine(start_date, time.min, tzinfo=timezone.utc),
        TaxCreditDebitNote.created_at < datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc),
        TaxCreditDebitNote.status.in_(("pending_review", "approved", "queued", "unknown")),
    )
    if allowed is not None:
        pending_notes_q = pending_notes_q.filter(TaxCreditDebitNote.branch_id.in_(allowed))
    pending_note_count = pending_notes_q.count()
    for note in notes:
        invoice = next((r for r in invoices if r.id == note.invoice_snapshot_id), None)
        if invoice is None:
            invoice = db.query(TaxInvoiceSnapshot).filter_by(
                id=note.invoice_snapshot_id, organization_id=membership.organization_id
            ).first()
        if not invoice:
            continue
        sign = Decimal("-1") if note.note_type == "credit" else Decimal("1")
        if invoice.tax_direction == "output":
            output_tax += sign * _decimal(note.tax_total)
        else:
            input_tax += sign * _decimal(note.tax_total)
    status_counts = {}
    for invoice in invoices:
        status_counts[invoice.etims_status] = status_counts.get(invoice.etims_status, 0) + 1
    pending_sales = sum(count for status, count in status_counts.items() if status not in {"accepted", "purchase_confirmed"})
    return {"period": {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()},
            "invoice_count": len(invoices), "credit_debit_note_count": len(notes),
            "pending_credit_debit_note_count": pending_note_count,
            "etims_status_counts": status_counts,
            "filing_readiness": "ready_for_tax_review" if pending_sales == 0 and pending_note_count == 0 else "blocked_by_pending_etims_or_notes",
            "tax_breakdown": [{**item, "taxable_base": str(money(item["taxable_base"])),
                               "tax": str(money(item["tax"]))} for item in breakdown.values()],
            "output_tax": str(money(output_tax)), "input_tax": str(money(input_tax)),
            "unconfirmed_input_tax": str(money(unconfirmed_input_tax)),
            "net_tax_payable": str(money(output_tax - input_tax)),
            "filing_status": "workpaper_only_not_filed",
            "source": "immutable posted accounting invoice and POS snapshots; approved tax notes"}


@router.get("/reports/vat")
def vat_workpaper(start_date: date, end_date: date, membership=Depends(active_membership),
                  db: Session = Depends(get_db)):
    require_permission(membership, "read")
    if end_date < start_date:
        raise HTTPException(422, "End date must not precede start date")
    return _vat_report(db, membership, start_date, end_date)


@router.post("/periods", status_code=201)
def create_tax_period(payload: TaxPeriodIn, membership=Depends(active_membership),
                      user=Depends(current_user), db: Session = Depends(get_db)):
    _admin(membership)
    row = TaxPeriod(organization_id=membership.organization_id, period_code=payload.period_code,
        start_date=datetime.combine(payload.start_date, time.min, tzinfo=timezone.utc),
        end_date=datetime.combine(payload.end_date, time.max, tzinfo=timezone.utc),
        created_by=user.id, status="open")
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Tax period code already exists") from None
    _audit(db, user, membership, "tax.period.created", "tax_period", row.id)
    db.commit()
    return {"id": row.id, "period_code": row.period_code, "status": row.status}


@router.get("/periods")
def list_tax_periods(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    rows = db.query(TaxPeriod).filter_by(organization_id=membership.organization_id).order_by(TaxPeriod.start_date.desc()).all()
    return [{"id": r.id, "period_code": r.period_code, "start_date": r.start_date.date().isoformat(),
             "end_date": r.end_date.date().isoformat(), "status": r.status,
             "output_tax": str(r.output_tax), "input_tax": str(r.input_tax), "net_tax": str(r.net_tax)} for r in rows]


@router.get("/periods/{period_id}/report")
def tax_period_report(period_id: int, membership=Depends(active_membership),
                      db: Session = Depends(get_db)):
    require_permission(membership, "read")
    period = db.query(TaxPeriod).filter_by(
        id=period_id, organization_id=membership.organization_id
    ).first()
    if not period:
        raise HTTPException(404, "Tax period not found")
    result = _vat_report(db, membership, period.start_date.date(), period.end_date.date())
    return {**result, "period_id": period.id, "period_code": period.period_code, "period_status": period.status}


@router.post("/periods/{period_id}/review")
def review_tax_period(period_id: int, membership=Depends(active_membership),
                      user=Depends(current_user), db: Session = Depends(get_db)):
    _admin(membership)
    period = db.query(TaxPeriod).filter_by(
        id=period_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not period:
        raise HTTPException(404, "Tax period not found")
    if period.status == "locked":
        raise HTTPException(409, "Locked tax periods cannot be changed")
    result = _vat_report(db, membership, period.start_date.date(), period.end_date.date())
    if period.created_by == user.id:
        raise HTTPException(409, "Maker-checker control: the period creator cannot independently review it")
    period.reviewed_by = user.id
    period.output_tax = money(result["output_tax"])
    period.input_tax = money(result["input_tax"])
    period.net_tax = money(result["net_tax_payable"])
    period.status = "reviewed"
    _audit(db, user, membership, "tax.period.reviewed", "tax_period", period.id,
           f"output={period.output_tax}; input={period.input_tax}; net={period.net_tax}")
    db.commit()
    return {"id": period.id, "status": period.status, "output_tax": str(period.output_tax),
            "input_tax": str(period.input_tax), "net_tax": str(period.net_tax),
            "filing_status": "not_filed"}


@router.post("/periods/{period_id}/lock")
def lock_tax_period(period_id: int, membership=Depends(active_membership),
                    user=Depends(current_user), db: Session = Depends(get_db)):
    _admin(membership)
    period = db.query(TaxPeriod).filter_by(
        id=period_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not period:
        raise HTTPException(404, "Tax period not found")
    if period.status != "reviewed":
        raise HTTPException(409, "Review and reconcile the tax period before locking")
    if period.reviewed_by == user.id:
        raise HTTPException(409, "Maker-checker control: the period reviewer cannot lock their own review")
    readiness = _vat_report(db, membership, period.start_date.date(), period.end_date.date())
    if readiness["filing_readiness"] != "ready_for_tax_review":
        raise HTTPException(409, "Resolve unaccepted eTIMS sales invoices and pending tax notes before locking the VAT period")
    period.status = "locked"
    period.locked_by = user.id
    period.locked_at = datetime.now(timezone.utc)
    _audit(db, user, membership, "tax.period.locked", "tax_period", period.id)
    db.commit()
    return {"id": period.id, "status": period.status, "locked_at": period.locked_at.isoformat()}


@router.get("/reconciliation")
def tax_reconciliation(start_date: date, end_date: date, membership=Depends(active_membership),
                       db: Session = Depends(get_db)):
    require_permission(membership, "read")
    if end_date < start_date:
        raise HTTPException(422, "End date must not precede start date")
    report = _vat_report(db, membership, start_date, end_date)
    codes = db.query(TaxCode).filter(
        TaxCode.organization_id == membership.organization_id,
        TaxCode.effective_from < datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc),
        (TaxCode.effective_to.is_(None) | (TaxCode.effective_to > datetime.combine(start_date, time.min, tzinfo=timezone.utc))),
    ).all()
    output_ids = [c.output_tax_account_id for c in codes if c.output_tax_account_id]
    input_ids = [c.input_tax_account_id for c in codes if c.input_tax_account_id]
    account_ids = list(set(output_ids + input_ids))
    ledger = Decimal("0.00")
    if account_ids:
        q = db.query(AccountingJournalLine).join(
            AccountingJournal, AccountingJournal.id == AccountingJournalLine.journal_id
        ).filter(
            AccountingJournalLine.organization_id == membership.organization_id,
            AccountingJournal.organization_id == membership.organization_id,
            AccountingJournal.status == "posted",
            AccountingJournal.entry_date >= datetime.combine(start_date, time.min, tzinfo=timezone.utc),
            AccountingJournal.entry_date < datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc),
            AccountingJournalLine.account_id.in_(account_ids),
        )
        allowed = branch_scope_ids(membership)
        if allowed is not None:
            q = q.filter((AccountingJournalLine.branch_id.is_(None)) |
                         (AccountingJournalLine.branch_id.in_(allowed)))
        for line in q.all():
            account = next((c for c in codes if line.account_id in {c.output_tax_account_id, c.input_tax_account_id}), None)
            if account:
                if line.account_id == account.output_tax_account_id:
                    ledger += _decimal(line.credit) - _decimal(line.debit)
                else:
                    ledger -= _decimal(line.debit) - _decimal(line.credit)
    expected = _decimal(report["net_tax_payable"])
    return {**report, "gl_net_tax_movement": str(money(ledger)),
            "difference": str(money(expected - ledger)),
            "reconciliation_status": "matched" if money(expected - ledger) == 0 else "difference_requires_review",
            "warning": "Ledger comparison uses currently effective tax-code account mappings; review historical mapping changes and source postings."}