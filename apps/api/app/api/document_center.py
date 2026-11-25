"""Tenant-scoped document templates, controlled publication and signed-file records.

This module deliberately reuses the existing organisation membership, branch scope,
Record/audit tables, ManagedFile storage and workflow engine.
"""
from datetime import date, datetime, timezone
import hashlib
import json
import re
import uuid
from xml.sax.saxutils import escape

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy.orm import Session

from app.core.authorization import can_access_branch, require_permission
from app.core.database import get_db
from app.core.integration_registry_models import OrganizationBrandProfile
from app.core.models import AuditEvent, Membership, Record, User
from app.core.identity_models import IdentityEmailDelivery
from app.core.platform_commerce_models import ManagedFile, ManagedFileVersion
from app.services.document_retention import document_has_active_legal_hold, effective_retention_days, file_is_under_legal_hold, resolve_referenced_file_ids
from app.services.document_source_registry import CATEGORY_SOURCES, source_is_allowed, solution_category_for_template
from app.core.security import current_user, set_verified_user_context
from app.core.tenancy import active_membership
from app.api.workflow_engine import start_workflow, INSTANCE_TYPE, DEFINITION_TYPE
from app.core.pdf_branding import organization_pdf_page

router = APIRouter(prefix="/api/v1/workspace/documents", tags=["document centre"])
TEMPLATE_TYPE = "document.template"
DOCUMENT_TYPE = "document"
DOCUMENT_MODULE = "document_center"
ALLOWED_CATEGORIES = {
    "employment_contract", "offer_letter", "appointment_letter", "nda",
    "service_agreement", "partnership_agreement", "supplier_agreement",
    "customer_agreement", "leave_approval", "warning_letter",
    "termination_letter", "clearance_form", "policy", "procedure",
    "invoice", "receipt", "credit_note", "payment_voucher", "purchase_order",
    "goods_receipt", "official_letter", "meeting_minutes", "privacy_notice",
    "terms_and_conditions", "data_processing_agreement", "other", "payroll_payslip", "attendance_report", "stocktake_report",
    "stock_movement", "sales_order", "sales_receipt", "quotation", "customer_statement",
    "student_report_card", "student_transcript", "fee_statement", "admissions_letter",
    "patient_discharge_summary", "clinical_note", "lab_report", "prescription",
    "insurance_claim", "hotel_booking_confirmation", "guest_invoice", "lease_agreement",
    "maintenance_work_order", "sacco_member_statement", "loan_agreement", "loan_statement",
    "platform_audit_report", "integration_report",
}
PLACEHOLDER = re.compile(r"{{\s*([a-zA-Z][a-zA-Z0-9_]*)\s*}}")


def _pdf_escape(value):
    safe = str(value or "").encode("latin-1", "replace").decode("latin-1")
    return escape(safe)


def _now():
    return datetime.now(timezone.utc)


def _audit(db, user, organization_id, action, resource_type, resource_id, detail=""):
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=organization_id, action=action,
        resource_type=resource_type, resource_id=str(resource_id), detail=str(detail)[:1000],
    ))


def _org_admin(membership):
    if (membership.role or "").lower() != "org_admin":
        raise HTTPException(403, "Organisation administrator role required")


def _record(db, membership, record_id, record_type):
    row = db.query(Record).filter_by(
        id=record_id, organization_id=membership.organization_id,
        module_key=DOCUMENT_MODULE, record_type=record_type,
    ).first()
    if row is None or (record_type != TEMPLATE_TYPE and not can_access_branch(membership, row.branch_id)):
        raise HTTPException(404, "Document record not found")
    return row

SENSITIVE_CATEGORIES = {
    "employment_contract", "offer_letter", "appointment_letter", "nda",
    "warning_letter", "termination_letter", "clearance_form", "payroll_payslip",
}
EDUCATION_DOCUMENT_CATEGORIES = {
    "student_report_card", "student_transcript", "fee_statement", "admissions_letter",
}
FINANCIAL_INSTITUTION_DOCUMENT_CATEGORIES = {
    "sacco_member_statement", "loan_agreement", "loan_statement",
}
HEALTHCARE_DOCUMENT_CATEGORIES = {
    "patient_discharge_summary", "clinical_note", "lab_report", "prescription", "insurance_claim",
}
HR_MANAGED_CATEGORIES = SENSITIVE_CATEGORIES | {"leave_approval", "policy", "procedure"}


def _require_document_access(membership, user, row, db=None):
    data = row.data or {}
    if (data.get("source_category") == "healthcare_management"
            or data.get("clinical_access_required")
            or data.get("category") in HEALTHCARE_DOCUMENT_CATEGORIES):
        patient_id = data.get("source_patient_id")
        if not db or not patient_id:
            raise HTTPException(404, "Clinical document not found")
        try:
            from app.api.healthcare_privacy import _require as require_healthcare_access
            require_healthcare_access(
                db, membership, user, "clinical.read",
                branch_id=row.branch_id, patient_id=int(patient_id),
            )
        except HTTPException:
            raise HTTPException(404, "Clinical document not found")
        return
    role = (membership.role or "").lower()
    data = row.data or {}
    category = data.get("category")
    if category in EDUCATION_DOCUMENT_CATEGORIES:
        if role not in {"org_admin", "school_admin", "principal", "registrar", "accountant"} and row.created_by != user.id:
            raise HTTPException(404, "Education document not found")
    if category in FINANCIAL_INSTITUTION_DOCUMENT_CATEGORIES:
        if role not in {"org_admin", "sacco_admin", "sacco_officer", "loan_officer", "accountant", "finance_manager"} and row.created_by != user.id:
            raise HTTPException(404, "Financial institution document not found")
    if category in SENSITIVE_CATEGORIES:
        if role not in {"org_admin", "hr_admin", "hr_manager", "payroll_manager"} and row.created_by != user.id:
            raise HTTPException(404, "Document not found")
    elif role not in {"org_admin", "branch_admin", "manager", "accountant", "hr_admin",
                      "hr_manager", "payroll_manager"} and row.created_by != user.id:
        raise HTTPException(404, "Document not found")

def _require_document_manager(membership, row):
    role = (membership.role or "").lower()
    if (row.data or {}).get("category") in HR_MANAGED_CATEGORIES:
        allowed = {"org_admin", "hr_admin", "hr_manager"}
    else:
        allowed = {"org_admin", "branch_admin", "manager", "accountant"}
    if role not in allowed:
        raise HTTPException(403, "Your organisation role cannot manage this document")


def _workflow_approved(db, membership, workflow_id, resource_type, resource_id):
    workflow = db.query(Record).filter_by(
        id=workflow_id, organization_id=membership.organization_id,
        module_key="workflow_engine", record_type=INSTANCE_TYPE,
    ).first()
    if not workflow:
        raise HTTPException(409, "A valid approval workflow is required")
    data = workflow.data or {}
    if (data.get("status") != "approved" or data.get("module_key") != DOCUMENT_MODULE
            or data.get("resource_type") != resource_type
            or str(data.get("resource_id")) != str(resource_id)):
        raise HTTPException(409, "The independent approval workflow is not approved for this document")
    return workflow

def _start_or_reuse_review(db, membership, user, definition_id, resource_type,
                           resource_id, title, description, branch_id):
    definition = db.query(Record).filter_by(
        id=definition_id, organization_id=membership.organization_id,
        module_key="workflow_engine", record_type=DEFINITION_TYPE,
    ).first()
    if not definition or definition.data.get("status") != "active":
        raise HTTPException(404, "Active approval workflow not found")
    if not definition.data.get("maker_checker"):
        raise HTTPException(422, "Document publication requires an independent maker/checker workflow")
    existing_rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="workflow_engine",
        record_type=INSTANCE_TYPE,
    ).order_by(Record.id.desc()).limit(500).all()
    for existing in existing_rows:
        data = existing.data or {}
        if (data.get("module_key") == DOCUMENT_MODULE
                and data.get("resource_type") == resource_type
                and str(data.get("resource_id")) == str(resource_id)
                and data.get("definition_id") == definition_id
                and data.get("status") in {"pending", "approved"}):
            return {"id": existing.id}
    return start_workflow({
        "definition_id": definition_id, "module_key": DOCUMENT_MODULE,
        "resource_type": resource_type, "resource_id": str(resource_id),
        "title": title, "description": description, "branch_id": branch_id,
    }, membership=membership, user=user, db=db)


class CompanyIdentityIn(BaseModel):
    legal_name: str = Field(default="", max_length=180)
    trading_name: str = Field(default="", max_length=180)
    registration_number: str = Field(default="", max_length=100)
    tax_pin: str = Field(default="", max_length=80)
    address_line1: str = Field(default="", max_length=180)
    address_line2: str = Field(default="", max_length=180)
    city: str = Field(default="", max_length=100)
    postal_code: str = Field(default="", max_length=32)
    country: str = Field(default="Kenya", max_length=80)
    contact_email: str = Field(default="", max_length=320)
    contact_phone: str = Field(default="", max_length=40)
    website_url: str = Field(default="", max_length=500)
    currency: str = Field(default="KES", max_length=3)
    timezone: str = Field(default="Africa/Nairobi", max_length=80)


@router.get("/identity")
def get_company_identity(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    row = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
        record_type="company_identity",
    ).first()
    if row is None:
        return {"configured": False, "country": "Kenya", "currency": "KES", "timezone": "Africa/Nairobi"}
    return {"configured": True, **(row.data or {})}


@router.put("/identity")
def save_company_identity(payload: CompanyIdentityIn, membership=Depends(active_membership),
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    _org_admin(membership)
    values = {key: str(value or "").strip() for key, value in payload.model_dump().items()}
    if values["website_url"] and not values["website_url"].startswith("https://"):
        raise HTTPException(422, "Company website must use HTTPS")
    if values["currency"] and not re.fullmatch(r"[A-Z]{3}", values["currency"]):
        raise HTTPException(422, "Currency must be a three-letter ISO code")
    row = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
        record_type="company_identity",
    ).with_for_update().first()
    if row is None:
        row = Record(
            organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
            record_type="company_identity", data=values, branch_id=None, created_by=user.id,
        )
        db.add(row)
    else:
        row.data = values
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=membership.organization_id,
        action="organization.company_identity_updated", resource_type="company_identity",
        resource_id=str(membership.organization_id),
        detail="Organisation legal and document identity details updated.",
    ))
    db.commit()
    return {"configured": True, **values}


class TemplateIn(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    category: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=1000)
    body: str = Field(min_length=1, max_length=30000)
    placeholders: list[str] = Field(default_factory=list, max_length=100)


class ReviewIn(BaseModel):
    workflow_definition_id: int = Field(gt=0)
    description: str = Field(default="", max_length=1000)


class DocumentCreateIn(BaseModel):
    template_id: int = Field(gt=0)
    title: str = Field(min_length=2, max_length=180)
    values: dict = Field(default_factory=dict)
    branch_id: str | None = Field(default=None, max_length=100)


class DocumentVersionIn(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    values: dict = Field(default_factory=dict)


class SignedFileIn(BaseModel):
    file_id: int = Field(gt=0)
    signer_name: str = Field(min_length=2, max_length=180)
    signed_at: datetime | None = None
    signature_reference: str = Field(default="", max_length=180)


class ContractAssignmentIn(BaseModel):
    recipient_user_id: int = Field(gt=0)
    due_at: datetime | None = None
    contract_start_date: date | None = None
    contract_end_date: date | None = None
    renewal_terms: str = Field(default="", max_length=1200)
    notice_period_days: int = Field(default=0, ge=0, le=365)


class AcknowledgementIn(BaseModel):
    accepted: bool


def _template_placeholders(body):
    return sorted(set(PLACEHOLDER.findall(body)))


def _validate_template(payload):
    if payload.category not in ALLOWED_CATEGORIES:
        raise HTTPException(422, "Unsupported document template category")
    found = _template_placeholders(payload.body)
    declared = sorted(set(payload.placeholders))
    if found != declared:
        raise HTTPException(422, "Declared placeholders must exactly match the template body")
    if any(not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", key) for key in declared):
        raise HTTPException(422, "Invalid placeholder name")
    return found


def _template_view(row):
    data = row.data or {}
    return {
        "id": row.id, "template_key": data.get("template_key"),
        "version": data.get("version", 1), "name": data.get("name"),
        "category": data.get("category"), "description": data.get("description", ""),
        "body": data.get("body", ""), "placeholders": data.get("placeholders", []),
        "status": data.get("status", "draft"), "previous_version_id": data.get("previous_version_id"),
        "approval_workflow_id": data.get("approval_workflow_id"),
        "automation": data.get("automation"),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _document_view(row):
    data = row.data or {}
    return {
        "id": row.id, "document_key": data.get("document_key"),
        "version": data.get("version", 1), "template_id": data.get("template_id"),
        "title": data.get("title"), "category": data.get("category"),
        "status": data.get("status", "draft"), "branch_id": row.branch_id,
        "values": data.get("values", {}),
        "previous_version_id": data.get("previous_version_id"),
        "approval_workflow_id": data.get("approval_workflow_id"),
        "signed_file_id": data.get("signed_file_id"),
        "signed_file_version_id": data.get("signed_file_version_id"),
        "signed_file_version_number": data.get("signed_file_version_number"),
        "signer_name": data.get("signer_name"), "signed_at": data.get("signed_at"),
        "signature_reference": data.get("signature_reference"),
        "retention_archive_record_id": data.get("retention_archive_record_id"),
        "retention_archived_at": data.get("retention_archived_at"),
        "retention_recovery_verification_status": data.get("retention_recovery_verification_status"),
        "recipient_assignment": {
            key: (data.get("recipient_assignment") or {}).get(key)
            for key in ("recipient_user_id", "status", "assigned_at", "due_at", "viewed_at", "acknowledged_at")
        } if data.get("recipient_assignment") else None,
        "contract_terms": data.get("contract_terms"),
        "acknowledgement": {
            key: (data.get("acknowledgement") or {}).get(key)
            for key in ("recipient_user_id", "recipient_name", "accepted_at", "document_version", "content_hash")
        } if data.get("acknowledgement") else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/templates")
def list_templates(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
        record_type=TEMPLATE_TYPE,
    ).order_by(Record.id.desc()).limit(500).all()
    return [_template_view(row) for row in rows]


@router.post("/templates", status_code=201)
def create_template(payload: TemplateIn, membership=Depends(active_membership),
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    _org_admin(membership)
    placeholders = _validate_template(payload)
    template_key = str(uuid.uuid4())
    data = {
        "template_key": template_key, "version": 1, "name": payload.name.strip(),
        "category": payload.category, "description": payload.description.strip(),
        "body": payload.body, "placeholders": placeholders, "status": "draft",
        "created_by_user_id": user.id, "created_at": _now().isoformat(),
    }
    row = Record(organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
                 record_type=TEMPLATE_TYPE, data=data, branch_id=None, created_by=user.id)
    db.add(row); db.flush()
    _audit(db, user, membership.organization_id, "document.template_created", "document_template", row.id,
           f"category={payload.category};version=1")
    db.commit(); db.refresh(row)
    return _template_view(row)


@router.post("/templates/{template_id}/versions", status_code=201)
def create_template_version(template_id: int, payload: TemplateIn,
                            membership=Depends(active_membership), user: User = Depends(current_user),
                            db: Session = Depends(get_db)):
    _org_admin(membership)
    previous = _record(db, membership, template_id, TEMPLATE_TYPE)
    old = dict(previous.data or {})
    if old.get("status") not in {"published", "rejected", "draft"}:
        raise HTTPException(409, "This template cannot be revised in its current state")
    placeholders = _validate_template(payload)
    data = {
        "template_key": old["template_key"], "version": int(old.get("version", 1)) + 1,
        "name": payload.name.strip(), "category": payload.category,
        "description": payload.description.strip(), "body": payload.body,
        "placeholders": placeholders, "status": "draft",
        "previous_version_id": previous.id, "created_by_user_id": user.id,
        "created_at": _now().isoformat(),
    }
    row = Record(organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
                 record_type=TEMPLATE_TYPE, data=data, branch_id=None, created_by=user.id)
    db.add(row); db.flush()
    _audit(db, user, membership.organization_id, "document.template_version_created",
           "document_template", row.id, f"previous={previous.id};version={data['version']}")
    db.commit(); db.refresh(row)
    return _template_view(row)


@router.post("/templates/{template_id}/submit-review", status_code=201)
def submit_template_for_review(template_id: int, payload: ReviewIn,
                               membership=Depends(active_membership), user: User = Depends(current_user),
                               db: Session = Depends(get_db)):
    _org_admin(membership)
    row = _record(db, membership, template_id, TEMPLATE_TYPE)
    data = dict(row.data or {})
    if data.get("status") != "draft":
        raise HTTPException(409, "Only draft templates can be submitted for review")
    workflow = _start_or_reuse_review(
        db, membership, user, payload.workflow_definition_id, "document_template", row.id,
        f"Approve document template: {data['name']}",
        payload.description or f"Review template version {data.get('version', 1)}",
        getattr(membership, "_active_branch_id", None),
    )
    data["status"] = "in_review"
    data["approval_workflow_id"] = workflow["id"]
    row.data = data
    _audit(db, user, membership.organization_id, "document.template_submitted",
           "document_template", row.id, f"workflow={workflow['id']}")
    db.commit(); db.refresh(row)
    return _template_view(row)


@router.post("/templates/{template_id}/publish")
def publish_template(template_id: int, membership=Depends(active_membership),
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    _org_admin(membership)
    row = _record(db, membership, template_id, TEMPLATE_TYPE)
    data = dict(row.data or {})
    if data.get("status") != "in_review" or not data.get("approval_workflow_id"):
        raise HTTPException(409, "Template must complete independent review before publication")
    _workflow_approved(db, membership, data["approval_workflow_id"], "document_template", row.id)
    data["status"] = "published"
    data["published_at"] = _now().isoformat()
    data["published_by_user_id"] = user.id
    row.data = data
    _audit(db, user, membership.organization_id, "document.template_published",
           "document_template", row.id, f"version={data.get('version', 1)}")
    db.commit(); db.refresh(row)
    return _template_view(row)


@router.get("")
def list_documents(membership=Depends(active_membership), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
        record_type=DOCUMENT_TYPE,
    ).order_by(Record.id.desc()).limit(500).all()
    visible = []
    for row in rows:
        if not can_access_branch(membership, row.branch_id):
            continue
        try:
            _require_document_access(membership, user, row, db)
        except HTTPException:
            continue
        visible.append(_document_view(row))
    return visible


@router.post("", status_code=201)
def create_document(payload: DocumentCreateIn, membership=Depends(active_membership),
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    template = _record(db, membership, payload.template_id, TEMPLATE_TYPE)
    template_data = template.data or {}
    if template_data.get("status") != "published":
        raise HTTPException(409, "Only published templates can be used to create official documents")
    placeholders = template_data.get("placeholders") or []
    if not isinstance(payload.values, dict) or set(payload.values) != set(placeholders):
        raise HTTPException(422, "Document values must exactly match the published template placeholders")
    if any(not isinstance(value, (str, int, float, bool)) for value in payload.values.values()):
        raise HTTPException(422, "Document placeholder values must be simple text or numeric values")
    branch_id = payload.branch_id or getattr(membership, "_active_branch_id", None)
    if not can_access_branch(membership, branch_id):
        raise HTTPException(404, "Branch not found")
    category = template_data["category"]
    role = (membership.role or "").lower()
    if category in HEALTHCARE_DOCUMENT_CATEGORIES:
        raise HTTPException(409, "Clinical documents must be generated from a patient-authorised healthcare workflow")
    if category in HR_MANAGED_CATEGORIES:
        if role not in {"org_admin", "hr_admin", "hr_manager"}:
            raise HTTPException(403, "HR-authorised role required for this document category")
    else:
        require_permission(membership, "create")
    data = {
        "document_key": str(uuid.uuid4()), "version": 1, "template_id": template.id,
        "template_version": template_data.get("version", 1), "title": payload.title.strip(),
        "category": template_data["category"], "template_body": template_data["body"],
        "values": payload.values, "status": "draft", "created_by_user_id": user.id,
        "created_at": _now().isoformat(),
    }
    row = Record(organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
                 record_type=DOCUMENT_TYPE, data=data, branch_id=branch_id, created_by=user.id)
    db.add(row); db.flush()
    _audit(db, user, membership.organization_id, "document.created", "document", row.id,
           f"template={template.id};version=1")
    db.commit(); db.refresh(row)
    return _document_view(row)


@router.post("/{document_id}/versions", status_code=201)
def create_document_version(document_id: int, payload: DocumentVersionIn,
                            membership=Depends(active_membership), user: User = Depends(current_user),
                            db: Session = Depends(get_db)):
    previous = _record(db, membership, document_id, DOCUMENT_TYPE)
    _require_document_access(membership, user, previous, db)
    _require_document_manager(membership, previous)
    old = dict(previous.data or {})
    if old.get("status") not in {"published", "rejected", "draft"}:
        raise HTTPException(409, "This document cannot be revised while it is in review")
    template = _record(db, membership, old["template_id"], TEMPLATE_TYPE)
    placeholders = template.data.get("placeholders") or []
    if set(payload.values) != set(placeholders):
        raise HTTPException(422, "Document values must exactly match the template placeholders")
    if any(not isinstance(value, (str, int, float, bool)) for value in payload.values.values()):
        raise HTTPException(422, "Document placeholder values must be simple text or numeric values")
    data = {
        **old, "version": int(old.get("version", 1)) + 1, "title": payload.title.strip(),
        "values": payload.values, "status": "draft", "previous_version_id": previous.id,
        "approval_workflow_id": None, "signed_file_id": None, "signed_file_version_id": None,
        "signed_file_version_number": None, "signer_name": None, "signed_at": None,
        "signature_reference": None, "signed_uploaded_by_user_id": None,
        "recipient_assignment": None, "contract_terms": None, "acknowledgement": None,
        "created_by_user_id": user.id,
        "created_at": _now().isoformat(),
    }
    row = Record(organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
                 record_type=DOCUMENT_TYPE, data=data, branch_id=previous.branch_id, created_by=user.id)
    db.add(row); db.flush()
    _audit(db, user, membership.organization_id, "document.version_created", "document",
           row.id, f"previous={previous.id};version={data['version']}")
    db.commit(); db.refresh(row)
    return _document_view(row)


@router.post("/{document_id}/submit-review", status_code=201)
def submit_document_for_review(document_id: int, payload: ReviewIn,
                               membership=Depends(active_membership), user: User = Depends(current_user),
                               db: Session = Depends(get_db)):
    require_permission(membership, "update")
    row = _record(db, membership, document_id, DOCUMENT_TYPE)
    _require_document_access(membership, user, row, db)
    data = dict(row.data or {})
    if data.get("status") != "draft":
        raise HTTPException(409, "Only draft documents can be submitted for review")
    workflow = _start_or_reuse_review(
        db, membership, user, payload.workflow_definition_id, "document", row.id,
        f"Approve document: {data['title']}",
        payload.description or f"Review {data.get('category')} document version {data.get('version', 1)}",
        row.branch_id,
    )
    data["status"] = "in_review"
    data["approval_workflow_id"] = workflow["id"]
    row.data = data
    _audit(db, user, membership.organization_id, "document.submitted",
           "document", row.id, f"workflow={workflow['id']}")
    db.commit(); db.refresh(row)
    return _document_view(row)


@router.post("/{document_id}/publish")
def publish_document(document_id: int, membership=Depends(active_membership),
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = _record(db, membership, document_id, DOCUMENT_TYPE)
    _require_document_access(membership, user, row, db)
    _require_document_manager(membership, row)
    data = dict(row.data or {})
    if data.get("status") != "in_review" or not data.get("approval_workflow_id"):
        raise HTTPException(409, "Document must complete independent review before publication")
    _workflow_approved(db, membership, data["approval_workflow_id"], "document", row.id)
    data["status"] = "published"
    data["published_at"] = _now().isoformat()
    data["published_by_user_id"] = user.id
    row.data = data
    _audit(db, user, membership.organization_id, "document.published", "document",
           row.id, f"version={data.get('version', 1)}")
    db.commit(); db.refresh(row)
    return _document_view(row)


def _contract_content_hash(data: dict) -> str:
    canonical = {
        "version": data.get("version", 1),
        "title": data.get("title", ""),
        "category": data.get("category", ""),
        "template_version": data.get("template_version", 1),
        "template_body": data.get("template_body", ""),
        "values": data.get("values", {}),
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@router.get("/recipients")
def list_contract_recipients(
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    require_permission(membership, "read")
    if (membership.role or "").lower() not in {"org_admin", "hr_admin", "hr_manager"}:
        raise HTTPException(403, "HR or organisation administrator role required")
    pairs = db.query(Membership, User).join(User, User.id == Membership.user_id).filter(
        Membership.organization_id == membership.organization_id,
        Membership.is_active.is_(True), User.is_active.is_(True),
    ).order_by(User.full_name.asc()).limit(500).all()
    result = []
    for member, account in pairs:
        if not can_access_branch(member, getattr(membership, "_active_branch_id", None)):
            continue
        result.append({
            "id": account.id, "full_name": account.full_name,
            "email": account.email, "role": member.role,
        })
    return result


@router.post("/{document_id}/assign")
def assign_contract_document(
    document_id: int,
    payload: ContractAssignmentIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_permission(membership, "update")
    row = db.query(Record).filter_by(
        id=document_id, organization_id=membership.organization_id,
        module_key=DOCUMENT_MODULE, record_type=DOCUMENT_TYPE,
    ).with_for_update().first()
    if row is None or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Document record not found")
    _require_document_access(membership, user, row, db)
    _require_document_manager(membership, row)
    data = dict(row.data or {})
    if data.get("category") not in {"employment_contract", "offer_letter", "appointment_letter", "nda",
                                    "service_agreement", "partnership_agreement", "supplier_agreement",
                                    "customer_agreement"}:
        raise HTTPException(422, "Only contract and agreement documents can be assigned for acknowledgement")
    if data.get("status") != "published":
        raise HTTPException(409, "Only independently approved and published documents can be assigned")
    if data.get("recipient_assignment"):
        raise HTTPException(409, "This document version already has a recipient assignment; create a new version to reissue it")
    recipient = db.query(Membership).join(User, User.id == Membership.user_id).filter(
        Membership.organization_id == membership.organization_id,
        Membership.user_id == payload.recipient_user_id,
        Membership.is_active.is_(True), User.is_active.is_(True),
    ).first()
    if not recipient or (row.branch_id and not can_access_branch(recipient, row.branch_id)):
        raise HTTPException(404, "Active recipient membership not found for this organisation and branch")
    if (payload.contract_start_date and payload.contract_end_date
            and payload.contract_end_date < payload.contract_start_date):
        raise HTTPException(422, "Contract end date cannot be earlier than its start date")
    now = _now()
    content_hash = _contract_content_hash(data)
    terms = {
        "start_date": payload.contract_start_date.isoformat() if payload.contract_start_date else None,
        "end_date": payload.contract_end_date.isoformat() if payload.contract_end_date else None,
        "renewal_terms": payload.renewal_terms.strip(),
        "notice_period_days": payload.notice_period_days,
    }
    assignment = {
        "assignment_id": str(uuid.uuid4()),
        "recipient_user_id": payload.recipient_user_id,
        "assigned_by_user_id": user.id,
        "assigned_at": now.isoformat(),
        "due_at": payload.due_at.isoformat() if payload.due_at else None,
        "status": "assigned",
        "document_version": int(data.get("version", 1)),
        "content_hash": content_hash,
    }
    data["recipient_assignment"] = assignment
    data["contract_terms"] = terms
    row.data = data
    _audit(db, user, membership.organization_id, "document.contract_assigned",
           "document", row.id, f"recipient_user_id={payload.recipient_user_id};version={assignment['document_version']}")
    db.commit()
    db.refresh(row)
    return _document_view(row)


@router.get("/my-assignments")
def list_my_document_assignments(
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_permission(membership, "read")
    rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
        record_type=DOCUMENT_TYPE,
    ).order_by(Record.id.desc()).limit(1000).all()
    assigned = []
    for row in rows:
        assignment = (row.data or {}).get("recipient_assignment") or {}
        if assignment.get("recipient_user_id") != user.id:
            continue
        if row.branch_id and not can_access_branch(membership, row.branch_id):
            continue
        assigned.append(_document_view(row))
    return assigned


def _assigned_document(db, membership, user, document_id):
    row = db.query(Record).filter_by(
        id=document_id, organization_id=membership.organization_id,
        module_key=DOCUMENT_MODULE, record_type=DOCUMENT_TYPE,
    ).with_for_update().first()
    if not row or (row.branch_id and not can_access_branch(membership, row.branch_id)):
        raise HTTPException(404, "Assigned document not found")
    assignment = (row.data or {}).get("recipient_assignment") or {}
    if assignment.get("recipient_user_id") != user.id:
        raise HTTPException(404, "Assigned document not found")
    return row


@router.post("/{document_id}/mark-viewed")
def mark_assigned_document_viewed(
    document_id: int,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_permission(membership, "read")
    row = _assigned_document(db, membership, user, document_id)
    data = dict(row.data or {})
    assignment = dict(data.get("recipient_assignment") or {})
    if assignment.get("status") == "acknowledged":
        return _document_view(row)
    if assignment.get("status") not in {"assigned", "viewed"}:
        raise HTTPException(409, "This assignment is no longer available")
    if assignment.get("status") == "assigned":
        assignment["status"] = "viewed"
        assignment["viewed_at"] = _now().isoformat()
        data["recipient_assignment"] = assignment
        row.data = data
        _audit(db, user, membership.organization_id, "document.contract_viewed",
               "document", row.id, f"version={assignment.get('document_version')}")
        db.commit()
        db.refresh(row)
    return _document_view(row)


@router.post("/{document_id}/acknowledge")
def acknowledge_contract_document(
    document_id: int,
    payload: AcknowledgementIn,
    request: Request,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_permission(membership, "read")
    if payload.accepted is not True:
        raise HTTPException(422, "Explicit acceptance is required")
    row = _assigned_document(db, membership, user, document_id)
    data = dict(row.data or {})
    assignment = dict(data.get("recipient_assignment") or {})
    content_hash = _contract_content_hash(data)
    expected_version = int(data.get("version", 1))
    if assignment.get("document_version") != expected_version or assignment.get("content_hash") != content_hash:
        raise HTTPException(409, "The assigned document has changed; request a newly approved version")
    existing = data.get("acknowledgement")
    if existing:
        if (existing.get("recipient_user_id") == user.id
                and existing.get("content_hash") == content_hash
                and existing.get("document_version") == expected_version):
            return _document_view(row)
        raise HTTPException(409, "An acknowledgement already exists for this document version")
    if data.get("status") != "published" or assignment.get("status") != "viewed":
        raise HTTPException(409, "Review the assigned document before acknowledging it")
    accepted_at = _now()
    evidence = {
        "recipient_user_id": user.id,
        "recipient_email": user.email,
        "recipient_name": user.full_name,
        "accepted_at": accepted_at.isoformat(),
        "document_version": expected_version,
        "content_hash": content_hash,
        "consent_text": "I confirm that I have reviewed this document and acknowledge its contents.",
        "user_agent": request.headers.get("user-agent", "")[:300],
        "authentication_method": "authenticated_onecore_account",
    }
    assignment["status"] = "acknowledged"
    assignment["acknowledged_at"] = accepted_at.isoformat()
    data["recipient_assignment"] = assignment
    data["acknowledgement"] = evidence
    row.data = data
    _audit(db, user, membership.organization_id, "document.contract_acknowledged",
           "document", row.id, f"version={expected_version};content_hash={content_hash}")
    db.commit()
    db.refresh(row)
    return _document_view(row)


@router.post("/{document_id}/signed-file/upload", status_code=201)
async def upload_signed_document(
    document_id: int,
    file: UploadFile = File(...),
    signer_name: str = Form(..., min_length=2, max_length=180),
    signature_reference: str = Form(default="", max_length=180),
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Store a scanned, restricted signed PDF and pin the document to its immutable version."""
    row = _record(db, membership, document_id, DOCUMENT_TYPE)
    _require_document_access(membership, user, row, db)
    _require_document_manager(membership, row)
    data = dict(row.data or {})
    if data.get("status") != "published":
        raise HTTPException(409, "A signed copy can be attached only to a published document")
    name = (file.filename or "signed-document.pdf").replace(chr(92), "/").split("/")[-1].strip()
    if not name or len(name) > 255:
        raise HTTPException(422, "Invalid signed PDF filename")
    raw = await file.read(20 * 1024 * 1024 + 1)
    if not raw or len(raw) > 20 * 1024 * 1024:
        raise HTTPException(413, "Signed PDF must be between 1 byte and 20 MB")
    if not raw.startswith(b"%PDF-"):
        raise HTTPException(415, "The uploaded signed document is not a valid PDF")
    try:
        from app.api.platform_commerce import _scan, _s3
        from app.core.config import settings
        _scan(raw)
        client = _s3()
        object_key = f"organizations/{membership.organization_id}/files/{uuid.uuid4().hex}"
        digest = __import__("hashlib").sha256(raw).hexdigest()
        client.put_object(
            Bucket=settings.s3_bucket, Key=object_key, Body=raw,
            ContentType="application/pdf",
            Metadata={"sha256": digest, "organization_id": str(membership.organization_id)},
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "Private storage could not accept the signed PDF")
    managed = ManagedFile(
        organization_id=membership.organization_id, parent_id=None, uploaded_by=user.id,
        name=name, object_key=object_key, content_type="application/pdf",
        size_bytes=len(raw), sha256=digest, classification="restricted",
        scan_status="clean", is_folder=False,
    )
    db.add(managed); db.flush()
    version = ManagedFileVersion(
        organization_id=membership.organization_id, file_id=managed.id, version_number=1,
        uploaded_by=user.id, object_key=object_key, content_type="application/pdf",
        size_bytes=len(raw), sha256=digest, scan_status="clean",
    )
    db.add(version)
    data.update({
        "signed_file_id": managed.id, "signed_file_version_id": version.id,
        "signed_file_version_number": 1, "signer_name": signer_name.strip(),
        "signed_at": _now().isoformat(), "signature_reference": signature_reference.strip(),
        "signed_uploaded_by_user_id": user.id,
    })
    row.data = data
    _audit(db, user, membership.organization_id, "document.signed_copy_uploaded",
           "document", row.id, f"file={managed.id};version=1;signer={signer_name.strip()}")
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            client.delete_object(Bucket=settings.s3_bucket, Key=object_key)
        except Exception:
            pass
        raise
    db.refresh(row)
    return _document_view(row)


@router.post("/{document_id}/signed-file")
def attach_signed_document(document_id: int, payload: SignedFileIn,
                           membership=Depends(active_membership), user: User = Depends(current_user),
                           db: Session = Depends(get_db)):
    row = _record(db, membership, document_id, DOCUMENT_TYPE)
    _require_document_access(membership, user, row, db)
    _require_document_manager(membership, row)
    data = dict(row.data or {})
    if data.get("status") != "published":
        raise HTTPException(409, "A signed copy can be attached only to a published document")
    signed_file = db.query(ManagedFile).filter_by(
        id=payload.file_id, organization_id=membership.organization_id, is_folder=False,
        deleted_at=None, scan_status="clean", classification="restricted",
        content_type="application/pdf",
    ).first()
    if signed_file is None:
        raise HTTPException(404, "Signed PDF not found in this organisation's private restricted files")
    signed_version = db.query(ManagedFileVersion).filter_by(
        file_id=signed_file.id, organization_id=membership.organization_id, scan_status="clean",
    ).order_by(ManagedFileVersion.version_number.desc()).first()
    if signed_version is None:
        raise HTTPException(404, "A verified signed PDF version is required")
    try:
        from app.api.platform_commerce import _s3
        from app.core.config import settings
        stored = _s3().get_object(
            Bucket=settings.s3_bucket, Key=signed_file.object_key, Range="bytes=0-4",
        )
        if stored["Body"].read(5) != b"%PDF-":
            raise HTTPException(415, "The uploaded signed document is not a valid PDF")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Private signed-document storage could not be verified")
    if not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Document not found")
    data.update({
        "signed_file_id": signed_file.id, "signed_file_version_id": signed_version.id,
        "signed_file_version_number": signed_version.version_number, "signer_name": payload.signer_name.strip(),
        "signed_at": (payload.signed_at or _now()).isoformat(),
        "signature_reference": payload.signature_reference.strip(),
        "signed_uploaded_by_user_id": user.id,
    })
    row.data = data
    _audit(db, user, membership.organization_id, "document.signed_copy_attached",
           "document", row.id, f"signed_file={signed_file.id};signer={payload.signer_name.strip()}")
    db.commit(); db.refresh(row)
    return _document_view(row)


@router.get("/{document_id}/signed-file")
def download_signed_document(document_id: int, membership=Depends(active_membership),
                             user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    row = _record(db, membership, document_id, DOCUMENT_TYPE)
    _require_document_access(membership, user, row, db)
    data = row.data or {}
    file_id = data.get("signed_file_id")
    version_id = data.get("signed_file_version_id")
    if not file_id or not version_id:
        raise HTTPException(404, "No signed PDF is attached to this document")
    file_row = db.query(ManagedFile).filter_by(
        id=file_id, organization_id=membership.organization_id, is_folder=False,
        deleted_at=None, scan_status="clean", classification="restricted",
        content_type="application/pdf",
    ).first()
    version = db.query(ManagedFileVersion).filter_by(
        id=version_id, file_id=file_id, organization_id=membership.organization_id,
        scan_status="clean", content_type="application/pdf",
    ).first()
    if not file_row or not version:
        raise HTTPException(404, "Signed PDF version is no longer available")
    try:
        from app.api.platform_commerce import _s3
        from app.core.config import settings
        url = _s3().generate_presigned_url(
            "get_object", Params={"Bucket": settings.s3_bucket, "Key": version.object_key},
            ExpiresIn=300,
        )
    except Exception:
        raise HTTPException(502, "Private storage could not issue the signed PDF link")
    return {"url": url, "expires_in": 300, "file_id": file_id,
            "version_id": version_id, "version_number": data.get("signed_file_version_number")}


@router.get("/{document_id}/pdf")
def download_document_pdf(document_id: int, membership=Depends(active_membership),
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    row = _record(db, membership, document_id, DOCUMENT_TYPE)
    _require_document_access(membership, user, row, db)
    data = row.data or {}
    if data.get("status") not in {"published", "in_review"}:
        raise HTTPException(409, "Only reviewed or published documents can be rendered")
    body = data.get("template_body") or ""
    values = data.get("values") or {}
    rendered = PLACEHOLDER.sub(lambda match: str(values.get(match.group(1), "")), body)
    output = __import__("io").BytesIO()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("DocumentTitle", parent=styles["Title"], fontSize=16, leading=20)
    story = [Paragraph(_pdf_escape(data.get("title", "Document")), title_style), Spacer(1, 6 * mm)]
    for line in rendered.splitlines():
        story.append(Paragraph(_pdf_escape(line) or " ", styles["BodyText"]))
        story.append(Spacer(1, 2 * mm))
    page_brand = organization_pdf_page(db, membership.organization_id)
    document = SimpleDocTemplate(
        output, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=24 * mm, bottomMargin=20 * mm,
        title=str(data.get("title", "Organisation document")),
        author="Organisation",
    )
    document.build(story, onFirstPage=page_brand, onLaterPages=page_brand)
    output.seek(0)
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "-", str(data.get("title", "document"))).strip("-")[:60] or "document"
    return StreamingResponse(output, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{safe_name}-v{data.get("version", 1)}.pdf"',
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
    })


class DocumentRetentionHoldIn(BaseModel):
    hold: bool = True
    reason: str = Field(min_length=5, max_length=1000)


class DocumentRetentionPolicyIn(BaseModel):
    category: str
    retention_days: int = Field(ge=30, le=36500)
    archive_on_expiry: bool = True


@router.get("/{document_id}/lifecycle")
def get_document_lifecycle(document_id: int, membership=Depends(active_membership),
                           user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    row = db.query(Record).filter_by(
        id=document_id, organization_id=membership.organization_id,
        module_key=DOCUMENT_MODULE, record_type=DOCUMENT_TYPE,
    ).first()
    if row is None or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Document record not found")
    _require_document_access(membership, user, row, db)
    data = row.data or {}
    assignment = data.get("recipient_assignment") or {}
    acknowledgement = data.get("acknowledgement") or {}
    archive = db.query(Record).filter_by(
        id=data.get("retention_archive_record_id"), organization_id=membership.organization_id,
        module_key=DOCUMENT_MODULE, record_type="retention_archive",
    ).first() if data.get("retention_archive_record_id") else None
    archive_data = (archive.data or {}) if archive else {}
    return {
        "document_id": row.id,
        "document_key": data.get("document_key"),
        "version": data.get("version", 1),
        "status": data.get("status"),
        "created_at": data.get("created_at"),
        "published_at": data.get("published_at"),
        "published_by_user_id": data.get("published_by_user_id"),
        "contract_terms": data.get("contract_terms"),
        "recipient_status": assignment.get("status"),
        "assigned_at": assignment.get("assigned_at"),
        "viewed_at": assignment.get("viewed_at"),
        "acknowledged_at": acknowledgement.get("accepted_at"),
        "retention_hold": bool(data.get("retention_hold")),
        "retention_hold_reason": data.get("retention_hold_reason") if data.get("retention_hold") else None,
        "retention_archive_record_id": archive.id if archive else None,
        "retention_archived_at": data.get("retention_archived_at"),
        "recovery_verification_status": archive_data.get("recovery_verification_status"),
    }


@router.post("/{document_id}/retention-hold")
def set_document_retention_hold(document_id: int, payload: DocumentRetentionHoldIn,
                                membership=Depends(active_membership), user: User = Depends(current_user),
                                db: Session = Depends(get_db)):
    _org_admin(membership)
    row = db.query(Record).filter_by(
        id=document_id, organization_id=membership.organization_id,
        module_key=DOCUMENT_MODULE, record_type=DOCUMENT_TYPE,
    ).with_for_update().first()
    if row is None or not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Document record not found")
    data = dict(row.data or {})
    data["retention_hold"] = bool(payload.hold)
    data["retention_hold_reason"] = payload.reason.strip() if payload.hold else None
    data["retention_hold_at"] = _now().isoformat() if payload.hold else None
    data["retention_hold_by_user_id"] = user.id if payload.hold else None
    row.data = data
    _audit(db, user, membership.organization_id,
           "document.retention_hold_placed" if payload.hold else "document.retention_hold_released",
           "document", row.id, payload.reason.strip())
    db.commit()
    return {"document_id": row.id, "retention_hold": bool(payload.hold)}


@router.get("/retention-policy")
def get_document_retention_policy(membership=Depends(active_membership),
                                  db: Session = Depends(get_db)):
    require_permission(membership, "read")
    row = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
        record_type="retention_policy",
    ).first()
    return {"policies": (row.data or {}).get("policies", {}) if row else {}}


@router.put("/retention-policy")
def set_document_retention_policy(payload: DocumentRetentionPolicyIn,
                                  membership=Depends(active_membership),
                                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    _org_admin(membership)
    category = payload.category.strip().lower()
    if category not in ALLOWED_CATEGORIES:
        raise HTTPException(422, "Unsupported document category")
    row = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
        record_type="retention_policy",
    ).with_for_update().first()
    if row is None:
        row = Record(organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
                     record_type="retention_policy", data={"policies": {}},
                     branch_id=None, created_by=user.id)
        db.add(row)
    data = dict(row.data or {})
    policies = dict(data.get("policies") or {})
    policies[category] = {
        "retention_days": payload.retention_days,
        "archive_on_expiry": payload.archive_on_expiry,
        "updated_at": _now().isoformat(),
        "updated_by_user_id": user.id,
    }
    data["policies"] = policies
    row.data = data
    _audit(db, user, membership.organization_id, "document.retention_policy_updated",
           "document_retention_policy", category,
           f"retention_days={payload.retention_days};archive_on_expiry={payload.archive_on_expiry}")
    db.commit()
    return {"category": category, **policies[category]}



def _lifecycle_reminder_event_key(document_id: int, event_kind: str, due_date: str) -> str:
    material = f"document:{int(document_id)}:{event_kind}:{due_date}"
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    return f"document_lifecycle_reminder:{digest}"


def _document_reminder_event_keys(data: dict, document_id: int) -> set[str]:
    terms = data.get("contract_terms") or {}
    assignment = data.get("recipient_assignment") or {}
    keys = set()
    end_date = str(terms.get("end_date") or "")[:10]
    if end_date:
        for kind in ("contract_expiry_30d", "contract_expiry_7d", "contract_expiry_1d", "contract_expired"):
            keys.add(_lifecycle_reminder_event_key(document_id, kind, end_date))
    due_date = str(assignment.get("due_at") or "")[:10]
    if due_date:
        keys.add(_lifecycle_reminder_event_key(document_id, "acknowledgement_due", due_date))
    return keys


@router.get("/{document_id}/deliveries")
def list_document_deliveries(document_id: int, membership=Depends(active_membership),
                             user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Expose reminder delivery metadata without revealing encrypted email content."""
    require_permission(membership, "manage")
    row = _record(db, membership, document_id, DOCUMENT_TYPE)
    _require_document_access(membership, user, row, db)
    _require_document_manager(membership, row)
    event_keys = _document_reminder_event_keys(row.data or {}, row.id)
    if not event_keys:
        return []
    member_rows = db.query(Membership).filter(
        Membership.organization_id == membership.organization_id,
        Membership.is_active.is_(True),
    ).all()
    member_ids = [member.user_id for member in member_rows if can_access_branch(member, row.branch_id)]
    results = []
    try:
        for member_id in member_ids:
            set_verified_user_context(db, member_id)
            deliveries = db.query(IdentityEmailDelivery).filter(
                IdentityEmailDelivery.user_id == member_id,
                IdentityEmailDelivery.purpose == "document_lifecycle_reminder",
                IdentityEmailDelivery.event_key.in_(event_keys),
            ).order_by(IdentityEmailDelivery.created_at.desc()).all()
            results.extend({
                "id": item.id,
                "recipient_user_id": member_id,
                "status": item.status,
                "attempts": item.attempts,
                "next_attempt_at": item.next_attempt_at.isoformat() if item.next_attempt_at else None,
                "provider_message_id": item.provider_message_id,
                "provider_delivery_status": item.provider_delivery_status,
                "delivered_at": item.delivered_at.isoformat() if item.delivered_at else None,
                "last_error": item.last_error,
                "created_at": item.created_at.isoformat() if item.created_at else None,
                "updated_at": item.updated_at.isoformat() if item.updated_at else None,
            } for item in deliveries)
    finally:
        set_verified_user_context(db, user.id)
    return sorted(results, key=lambda item: item["created_at"] or "", reverse=True)[:200]


@router.post("/{document_id}/deliveries/{delivery_id}/retry")
def retry_document_delivery(document_id: int, delivery_id: int,
                            membership=Depends(active_membership), user: User = Depends(current_user),
                            db: Session = Depends(get_db)):
    """Retry a failed reminder only when its outbox key belongs to this tenant document."""
    require_permission(membership, "manage")
    row = _record(db, membership, document_id, DOCUMENT_TYPE)
    _require_document_access(membership, user, row, db)
    _require_document_manager(membership, row)
    event_keys = _document_reminder_event_keys(row.data or {}, row.id)
    member_rows = db.query(Membership).filter(
        Membership.organization_id == membership.organization_id,
        Membership.is_active.is_(True),
    ).all()
    member_ids = [member.user_id for member in member_rows if can_access_branch(member, row.branch_id)]
    delivery = None
    try:
        for member_id in member_ids:
            set_verified_user_context(db, member_id)
            delivery = db.query(IdentityEmailDelivery).filter(
                IdentityEmailDelivery.id == delivery_id,
                IdentityEmailDelivery.user_id == member_id,
                IdentityEmailDelivery.purpose == "document_lifecycle_reminder",
                IdentityEmailDelivery.event_key.in_(event_keys),
            ).with_for_update().first()
            if delivery is not None:
                break
    finally:
        set_verified_user_context(db, user.id)
    if delivery is None:
        raise HTTPException(404, "Document delivery not found")
    if delivery.status != "failed":
        raise HTTPException(409, "Only failed document reminders can be retried")
    now = _now()
    expires_at = delivery.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(410, "Document reminder has expired")
    delivery.status = "pending"
    delivery.next_attempt_at = now
    delivery.last_error = "manual_retry_requested"
    delivery.updated_at = now
    _audit(db, user, membership.organization_id, "document.reminder_delivery_retried",
           "identity_email_delivery", delivery.id,
           f"document_id={row.id};recipient_user_id={delivery.user_id}")
    db.commit()
    return {"id": delivery.id, "status": delivery.status, "next_attempt_at": now.isoformat()}



class DocumentAutomationIn(BaseModel):
    enabled: bool = True
    source_module_key: str = Field(min_length=2, max_length=100)
    source_record_types: list[str] = Field(min_length=1, max_length=30)
    field_map: dict[str, str] = Field(min_length=1, max_length=100)
    title_template: str = Field(min_length=2, max_length=180)
    allowed_statuses: list[str] = Field(default_factory=list, max_length=20)


@router.put("/templates/{template_id}/automation")
def configure_document_automation(template_id: int, payload: DocumentAutomationIn,
                                  membership=Depends(active_membership), user: User = Depends(current_user),
                                  db: Session = Depends(get_db)):
    _org_admin(membership)
    template = _record(db, membership, template_id, TEMPLATE_TYPE)
    data = dict(template.data or {})
    if data.get("status") != "published":
        raise HTTPException(409, "Publish the template before enabling automatic generation")
    template_category = data.get("category")
    category = solution_category_for_template(template_category)
    if category not in CATEGORY_SOURCES:
        raise HTTPException(422, "This template category has no registered source adapter")
    if not set(data.get("placeholders") or []) == set(payload.field_map):
        raise HTTPException(422, "Map every template placeholder exactly once")
    if any(not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*(?:\\.[a-zA-Z][a-zA-Z0-9_]*)*", path)
           for path in payload.field_map.values()):
        raise HTTPException(422, "Source field paths must be safe dotted field names")
    if any(not source_is_allowed(category, payload.source_module_key, item)
           for item in payload.source_record_types):
        raise HTTPException(422, "One or more source record types are not permitted for this solution category")
    title_fields = set(_template_placeholders(payload.title_template))
    if not title_fields.issubset(set(payload.field_map)):
        raise HTTPException(422, "Title placeholders must also exist in the template field map")
    data["automation"] = {
        "enabled": payload.enabled, "source_module_key": payload.source_module_key,
        "source_record_types": sorted(set(payload.source_record_types)),
        "field_map": payload.field_map, "title_template": payload.title_template,
        "allowed_statuses": sorted(set(payload.allowed_statuses)),
        "category": template_category, "solution_category": category, "configured_by_user_id": user.id,
        "configured_at": _now().isoformat(),
    }
    template.data = data
    _audit(db, user, membership.organization_id, "document.template_automation_configured",
           "document_template", template.id,
           f"category={category};module={payload.source_module_key};enabled={payload.enabled}")
    db.commit()
    return {"template_id": template.id, "template_category": template_category, "solution_category": category, "automation": data["automation"]}


@router.get("/source-adapters")
def list_document_source_adapters(membership=Depends(active_membership),
                                  db: Session = Depends(get_db)):
    require_permission(membership, "read")
    return [{
        "category": key, "label": value["label"],
        "source_modules": sorted(value["modules"]),
        "restricted": bool(value.get("restricted", False)),
    } for key, value in CATEGORY_SOURCES.items()]

class DocumentDisposalRequestIn(BaseModel):
    reason: str = Field(min_length=10, max_length=1200)



@router.get("/disposal-requests")
def list_document_disposal_requests(membership=Depends(active_membership),
                                    db: Session = Depends(get_db)):
    _org_admin(membership)
    rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
        record_type="retention_disposal_request",
    ).order_by(Record.id.desc()).limit(200).all()
    result = []
    for row in rows:
        data = row.data or {}
        document = db.query(Record).filter_by(
            id=data.get("document_id"), organization_id=membership.organization_id,
            module_key=DOCUMENT_MODULE, record_type=DOCUMENT_TYPE,
        ).first()
        result.append({
            "id": row.id, "document_id": data.get("document_id"),
            "document_title": (document.data or {}).get("title") if document else "Disposed document",
            "status": data.get("status"), "reason": data.get("reason"),
            "requested_by_user_id": data.get("requested_by_user_id"),
            "requested_at": data.get("requested_at"),
            "approved_by_user_id": data.get("approved_by_user_id"),
            "approved_at": data.get("approved_at"),
            "failure_reason": data.get("failure_reason"),
            "completed_at": data.get("completed_at"),
        })
    return result


@router.post("/{document_id}/disposal-request", status_code=201)
def request_document_disposal(document_id: int, payload: DocumentDisposalRequestIn,
                              membership=Depends(active_membership), user: User = Depends(current_user),
                              db: Session = Depends(get_db)):
    _org_admin(membership)
    document = db.query(Record).filter_by(
        id=document_id, organization_id=membership.organization_id,
        module_key=DOCUMENT_MODULE, record_type=DOCUMENT_TYPE,
    ).with_for_update().first()
    if document is None or not can_access_branch(membership, document.branch_id):
        raise HTTPException(404, "Document record not found")
    data = dict(document.data or {})
    if data.get("status") != "published":
        raise HTTPException(409, "Only published documents can enter retention disposal")
    archive_id = data.get("retention_archive_record_id")
    archive = db.query(Record).filter_by(
        id=archive_id, organization_id=membership.organization_id,
        module_key=DOCUMENT_MODULE, record_type="retention_archive",
    ).with_for_update().first() if archive_id else None
    if not archive or (archive.data or {}).get("status") != "verified":
        raise HTTPException(409, "A verified archive is required before disposal")
    if (archive.data or {}).get("recovery_verification_status") != "passed":
        raise HTTPException(409, "A successful archive recovery verification is required before disposal")
    linked_file_ids = resolve_referenced_file_ids(db, membership.organization_id, data)
    if document_has_active_legal_hold(
        db, membership.organization_id, data, document.branch_id, linked_file_ids
    ):
        raise HTTPException(409, "An active document, healthcare or linked-source legal hold prevents disposal")
    policy_row = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
        record_type="retention_policy",
    ).first()
    policy = ((policy_row.data or {}).get("policies") or {}).get(data.get("category"), {}) if policy_row else {}
    retention_days = effective_retention_days(
        db, membership.organization_id, data.get("category"), document.branch_id,
        int(policy.get("retention_days", 36500)),
    )
    created = document.created_at or _now()
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    if (_now() - created).days < retention_days:
        raise HTTPException(409, "The configured retention period has not elapsed")
    existing = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
        record_type="retention_disposal_request",
    ).all()
    if any((item.data or {}).get("document_id") == document.id
           and (item.data or {}).get("status") in {"pending", "approved"} for item in existing):
        raise HTTPException(409, "A disposal request is already pending or approved")
    request_data = {
        "document_id": document.id, "archive_record_id": archive.id,
        "status": "pending", "reason": payload.reason.strip(),
        "requested_by_user_id": user.id, "requested_at": _now().isoformat(),
        "retention_days": retention_days,
    }
    request = Record(
        organization_id=membership.organization_id, module_key=DOCUMENT_MODULE,
        record_type="retention_disposal_request", data=request_data,
        branch_id=document.branch_id, created_by=user.id,
    )
    db.add(request)
    db.flush()
    _audit(db, user, membership.organization_id, "document.disposal_requested",
           "document", document.id, f"request_id={request.id};reason={payload.reason.strip()}")
    db.commit()
    return {"request_id": request.id, **request_data}


@router.post("/{document_id}/disposal-request/{request_id}/approve")
def approve_document_disposal(document_id: int, request_id: int,
                              membership=Depends(active_membership), user: User = Depends(current_user),
                              db: Session = Depends(get_db)):
    _org_admin(membership)
    request = db.query(Record).filter_by(
        id=request_id, organization_id=membership.organization_id,
        module_key=DOCUMENT_MODULE, record_type="retention_disposal_request",
    ).with_for_update().first()
    if not request or (request.data or {}).get("document_id") != document_id:
        raise HTTPException(404, "Disposal request not found")
    request_data = dict(request.data or {})
    if request_data.get("status") != "pending":
        raise HTTPException(409, "Only pending disposal requests can be approved")
    if request_data.get("requested_by_user_id") == user.id:
        raise HTTPException(403, "Disposal approval must be performed by a different organisation administrator")
    document = db.query(Record).filter_by(
        id=document_id, organization_id=membership.organization_id,
        module_key=DOCUMENT_MODULE, record_type=DOCUMENT_TYPE,
    ).with_for_update().first()
    archive = db.query(Record).filter_by(
        id=request_data.get("archive_record_id"), organization_id=membership.organization_id,
        module_key=DOCUMENT_MODULE, record_type="retention_archive",
    ).with_for_update().first()
    if not document or not archive or (archive.data or {}).get("status") != "verified":
        raise HTTPException(409, "The source document or verified archive is unavailable")
    if (archive.data or {}).get("recovery_verification_status") != "passed":
        raise HTTPException(409, "Archive recovery verification must pass before approval")
    linked_file_ids = resolve_referenced_file_ids(db, membership.organization_id, document.data or {})
    if document_has_active_legal_hold(
        db, membership.organization_id, document.data or {}, document.branch_id, linked_file_ids
    ):
        raise HTTPException(409, "An active document, healthcare or linked-source legal hold prevents disposal")
    request_data.update({
        "status": "approved", "approved_by_user_id": user.id,
        "approved_at": _now().isoformat(),
    })
    request.data = request_data
    _audit(db, user, membership.organization_id, "document.disposal_approved",
           "document", document.id, f"request_id={request.id};maker={request_data.get('requested_by_user_id')}")
    db.commit()
    return {"request_id": request.id, "status": "approved", "execution": "scheduled"}
