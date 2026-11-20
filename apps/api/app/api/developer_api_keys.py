"""Real organization-scoped developer API key lifecycle and authenticated API example."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.developer_access_models import DeveloperAccessRequest
from app.core.platform_catalog_models import TenantEntitlement
from app.core.models import (
    AccountingAccount, AccountingInvoice, AccountingInvoicePayment, AuditEvent, DeveloperApiKey,
    DeveloperApiKeyUsage, DeveloperWebhookDelivery, DeveloperWebhookEndpoint, POSSale,
    InventoryProduct, InventoryStockMovement, Membership, Organization,
    ProcurementPurchaseOrder, ProcurementSupplier, User,
)
from app.core.authorization import branch_scope_ids
from app.core.hr_payroll_models import HREmployee
from app.core.security import current_user
from app.core.tenancy import active_membership

router = APIRouter(prefix="/api/v1/developer", tags=["developer API credentials"])

ALLOWED_SCOPES = {
    "organization:read",
    "inventory:read",
    "procurement:read",
    "invoices:read",
    "payments:read",
    "procurement:suppliers:read",
    "finance:accounts:read",
    "inventory:products:read",
    "hr:employees:read",
    "pos:sales:read",
}


class DeveloperApiKeyCreate(BaseModel):
    organization_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=120)
    environment: str = Field(default="sandbox", pattern=r"^(sandbox|production)$")
    scopes: list[str] = Field(default_factory=lambda: ["organization:read"], min_length=1, max_length=10)
    expires_in_days: int = Field(default=90, ge=1, le=365)


def _now():
    return datetime.now(timezone.utc)


def _key_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _membership(db: Session, user: User, organization_id: int) -> Membership:
    membership = db.query(Membership).filter_by(
        user_id=user.id, organization_id=organization_id, is_active=True
    ).first()
    if not membership or membership.role not in {"org_admin", "developer"}:
        raise HTTPException(404, "Developer resource not found")
    return membership


def _can_manage_key(db: Session, key: DeveloperApiKey, user: User) -> bool:
    membership = db.query(Membership).filter_by(
        user_id=user.id, organization_id=key.organization_id, is_active=True
    ).first()
    if not membership or membership.role not in {"org_admin", "developer"}:
        return False
    return membership.role == "org_admin" or key.created_by_user_id == user.id


def _approval_window_active(starts_at, expires_at, now):
    starts = starts_at.replace(tzinfo=timezone.utc) if starts_at is not None and starts_at.tzinfo is None else starts_at
    expires = expires_at.replace(tzinfo=timezone.utc) if expires_at is not None and expires_at.tzinfo is None else expires_at
    return (starts is None or starts <= now) and (expires is None or expires > now)


def _approved_access(db: Session, organization_id: int, scopes: list[str] | None = None, environment: str | None = None):
    """Require both a live platform approval and a live tenant entitlement."""
    rows = db.query(DeveloperAccessRequest).filter_by(
        organization_id=organization_id, status="approved"
    ).order_by(DeveloperAccessRequest.reviewed_at.desc()).all()
    now = _now()
    approval = next((row for row in rows if _approval_window_active(row.created_at, row.expires_at, now)), None)
    entitlement = db.query(TenantEntitlement).filter_by(
        organization_id=organization_id, entitlement_key="developer"
    ).first()
    if (not approval or not entitlement or not entitlement.enabled or
            not _approval_window_active(entitlement.starts_at, entitlement.expires_at, now)):
        raise HTTPException(403, "Developer API access has not been approved or its entitlement is inactive")
    approved_scopes = set(approval.requested_scopes or [])
    requested = set(scopes or [])
    denied = sorted(requested - approved_scopes)
    if denied:
        raise HTTPException(403, {"message": "Requested API key scopes exceed the approved access", "scopes": denied})
    if environment == "production" and approval.requested_environment != "production":
        raise HTTPException(403, "Production API access requires explicit production approval")
    return approval


def _key_out(key: DeveloperApiKey, usage_count: int = 0) -> dict:
    return {
        "id": key.id, "organization_id": key.organization_id, "name": key.name,
        "key_prefix": key.key_prefix, "environment": key.environment,
        "scopes": key.scopes, "expires_at": key.expires_at.isoformat() if key.expires_at else None,
        "last_used_at": key.last_used_at.isoformat() if key.last_used_at else None,
        "revoked_at": key.revoked_at.isoformat() if key.revoked_at else None,
        "created_at": key.created_at.isoformat(), "usage_count": usage_count,
    }




@router.get("/overview")
def developer_application_overview(
    organization_id: int = Query(gt=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    active=Depends(active_membership),
):
    if getattr(active, "organization_id", None) != organization_id:
        raise HTTPException(404, "Developer resource not found")
    membership = _membership(db, user, organization_id)
    key_query = db.query(DeveloperApiKey).filter_by(organization_id=organization_id)
    if membership.role != "org_admin":
        key_query = key_query.filter_by(created_by_user_id=user.id)
    keys = key_query.all()
    key_ids = [key.id for key in keys]
    now = _now()
    since = now - timedelta(hours=24)
    usage_query = db.query(DeveloperApiKeyUsage).filter(
        DeveloperApiKeyUsage.organization_id == organization_id,
        DeveloperApiKeyUsage.occurred_at >= since,
    )
    if membership.role != "org_admin":
        usage_query = usage_query.filter(DeveloperApiKeyUsage.api_key_id.in_(key_ids)) if key_ids else usage_query.filter(DeveloperApiKeyUsage.id == -1)
    total = usage_query.count()
    errors = usage_query.filter(DeveloperApiKeyUsage.status_code >= 400).count()
    endpoints = db.query(DeveloperWebhookEndpoint).filter_by(organization_id=organization_id).all()
    endpoint_ids = [endpoint.id for endpoint in endpoints]
    delivery_counts = {}
    if endpoint_ids:
        delivery_counts = dict(db.query(
            DeveloperWebhookDelivery.status, func.count(DeveloperWebhookDelivery.id)
        ).filter(
            DeveloperWebhookDelivery.organization_id == organization_id,
            DeveloperWebhookDelivery.endpoint_id.in_(endpoint_ids),
        ).group_by(DeveloperWebhookDelivery.status).all())
    active_keys = 0
    for key in keys:
        expires = key.expires_at
        if expires is not None and expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if key.revoked_at is None and (expires is None or expires > now):
            active_keys += 1
    return {
        "generated_at": now.isoformat(),
        "api_keys": {"total": len(keys), "active": active_keys, "revoked_or_expired": len(keys) - active_keys},
        "requests_last_24h": total,
        "errors_last_24h": errors,
        "error_rate_percent": round(errors / total * 100, 2) if total else 0.0,
        "webhooks": {
            "total_endpoints": len(endpoints),
            "active_endpoints": sum(1 for endpoint in endpoints if endpoint.active),
            "delivery_counts_by_status": delivery_counts,
        },
    }


@router.get("/documentation")
def developer_documentation(
    user: User = Depends(current_user),
    active=Depends(active_membership),
):
    if (active.role or "").lower() not in {"org_admin", "developer"}:
        raise HTTPException(404, "Developer documentation not found")
    return {
        "openapi_spec_path": "/openapi.json",
        "interactive_api_docs_path": "/docs",
        "authentication_header": "X-OneCore-API-Key",
        "key_prefixes": {"sandbox": "oc_test_", "production": "oc_live_"},
        "supported_scopes": sorted(ALLOWED_SCOPES),
        "organization_read_endpoint": "GET /api/v1/developer/v1/organization",
        "finance_accounts_read_endpoint": "GET /api/v1/developer/v1/finance/accounts",
        "hr_employees_read_endpoint": "GET /api/v1/developer/v1/hr/employees",
        "pos_sales_read_endpoint": "GET /api/v1/developer/v1/pos/sales",
        "integration_api_families": [
            {"name": "M-Pesa", "api_prefix": "/api/v1/integrations/mpesa", "module": "billing"},
            {"name": "Accounting", "api_prefix": "/api/v1/accounting", "module": "finance"},
            {"name": "Documents", "api_prefix": "/api/v1/files", "module": "documents"},
            {"name": "Approval workflows", "api_prefix": "/api/v1/workflows", "module": "workflows"},
            {"name": "Developer webhooks", "api_prefix": "/api/v1/developer/webhooks", "module": "developer"},
        ],
        "scope_note": "Each API endpoint requires its exact least-privilege scope and rechecks the key owner's active module entitlement, server-side module permission, organization and branch access. This release exposes read-only inventory, procurement, invoice and payment resources; write scopes are not issued until idempotent write endpoints are implemented.",
        "scoped_endpoints": [
            {"method": "GET", "path": "/api/v1/developer/v1/organization", "scope": "organization:read"},
            {"method": "GET", "path": "/api/v1/developer/v1/inventory/movements", "scope": "inventory:read"},
            {"method": "GET", "path": "/api/v1/developer/v1/inventory/products", "scope": "inventory:read"},
            {"method": "GET", "path": "/api/v1/developer/v1/procurement/orders", "scope": "procurement:read"},
            {"method": "GET", "path": "/api/v1/developer/v1/procurement/suppliers", "scope": "procurement:read"},
            {"method": "GET", "path": "/api/v1/developer/v1/invoices", "scope": "invoices:read"},
            {"method": "GET", "path": "/api/v1/developer/v1/payments", "scope": "payments:read"},
            {"method": "GET", "path": "/api/v1/developer/v1/inventory/products", "scope": "inventory:products:read"},
            {"method": "GET", "path": "/api/v1/developer/v1/procurement/suppliers", "scope": "procurement:suppliers:read"},
            {"method": "GET", "path": "/api/v1/developer/v1/finance/accounts", "scope": "finance:accounts:read"},
            {"method": "GET", "path": "/api/v1/developer/v1/hr/employees", "scope": "hr:employees:read"},
            {"method": "GET", "path": "/api/v1/developer/v1/pos/sales", "scope": "pos:sales:read"},
        ],
        "webhook_signature_headers": {
            "event": "X-OneCore-Event",
            "event_id": "X-OneCore-Event-Id",
            "timestamp": "X-OneCore-Timestamp",
            "signature": "X-OneCore-Signature",
            "signature_format": "sha256=<hex HMAC-SHA256(timestamp + '.' + raw_body)>",
        },
        "webhook_events": ["organization.updated", "application.created", "application.updated", "sandbox.created", "sandbox.updated"],
        "security_notes": [
            "API key plaintext is displayed only once at issuance.",
            "Production API keys can only be issued by an organization administrator.",
            "Webhook endpoints must use public HTTPS destinations.",
            "Webhook deliveries are signed, idempotent per endpoint/event and retried with bounded backoff.",
        ],
    }


@router.post("/api-keys", status_code=201)
def create_developer_api_key(
    payload: DeveloperApiKeyCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    membership=Depends(active_membership),
):
    active = membership if isinstance(membership, Membership) else _membership(db, user, payload.organization_id)
    if payload.organization_id != active.organization_id:
        raise HTTPException(404, "Developer resource not found")
    membership = _membership(db, user, payload.organization_id)
    _approved_access(db, payload.organization_id, payload.scopes, payload.environment)
    if payload.environment == "production" and membership.role != "org_admin":
        raise HTTPException(403, "Only an organization administrator may issue production API keys")
    invalid = sorted(set(payload.scopes) - ALLOWED_SCOPES)
    if invalid:
        raise HTTPException(422, {"message": "Unsupported API key scopes", "scopes": invalid})
    organization = db.query(Organization).filter_by(
        id=payload.organization_id, is_active=True
    ).first()
    if not organization:
        raise HTTPException(404, "Developer resource not found")
    raw_key = f"oc_{'live' if payload.environment == 'production' else 'test'}_{secrets.token_urlsafe(36)}"
    key = DeveloperApiKey(
        organization_id=organization.id, created_by_user_id=user.id,
        name=payload.name.strip(), key_prefix=raw_key[:16],
        secret_hash=_key_hash(raw_key), scopes=sorted(set(payload.scopes)),
        environment=payload.environment,
        expires_at=_now() + timedelta(days=payload.expires_in_days),
    )
    db.add(key)
    db.flush()
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=organization.id,
        action="developer.api_key.created", resource_type="developer_api_key",
        resource_id=str(key.id), detail=f"prefix={key.key_prefix};environment={key.environment}",
    ))
    db.commit()
    db.refresh(key)
    # Plaintext is deliberately returned exactly once and never persisted.
    return {**_key_out(key), "secret": raw_key}


@router.get("/api-keys")
def list_developer_api_keys(
    organization_id: int = Query(gt=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    active=Depends(active_membership),
):
    if isinstance(active, Membership) and organization_id != active.organization_id:
        raise HTTPException(404, "Developer resource not found")
    membership = _membership(db, user, organization_id)
    query = db.query(DeveloperApiKey).filter_by(organization_id=organization_id)
    if membership.role != "org_admin":
        query = query.filter_by(created_by_user_id=user.id)
    rows = query.order_by(DeveloperApiKey.created_at.desc()).all()
    counts = dict(db.query(
        DeveloperApiKeyUsage.api_key_id, func.count(DeveloperApiKeyUsage.id)
    ).filter(DeveloperApiKeyUsage.api_key_id.in_([row.id for row in rows])).group_by(
        DeveloperApiKeyUsage.api_key_id
    ).all()) if rows else {}
    return [_key_out(row, counts.get(row.id, 0)) for row in rows]


@router.post("/api-keys/{key_id}/revoke")
def revoke_developer_api_key(
    key_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    membership=Depends(active_membership),
):
    query = db.query(DeveloperApiKey).filter_by(id=key_id)
    active_org_id = getattr(membership, "organization_id", None)
    if active_org_id is not None:
        query = query.filter_by(organization_id=active_org_id)
    key = query.with_for_update().first()
    if not key or not _can_manage_key(db, key, user):
        raise HTTPException(404, "Developer API key not found")
    if key.revoked_at is None:
        key.revoked_at = _now()
        db.add(AuditEvent(
            actor_user_id=user.id, organization_id=key.organization_id,
            action="developer.api_key.revoked", resource_type="developer_api_key",
            resource_id=str(key.id), detail=f"prefix={key.key_prefix}",
        ))
        db.commit()
    return {"id": key.id, "revoked": True, "revoked_at": key.revoked_at.isoformat()}


@router.get("/api-keys/{key_id}/usage")
def get_developer_api_key_usage(
    key_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    membership=Depends(active_membership),
):
    query = db.query(DeveloperApiKey).filter_by(id=key_id)
    active_org_id = getattr(membership, "organization_id", None)
    if active_org_id is not None:
        query = query.filter_by(organization_id=active_org_id)
    key = query.first()
    if not key or not _can_manage_key(db, key, user):
        raise HTTPException(404, "Developer API key not found")
    rows = db.query(DeveloperApiKeyUsage).filter_by(api_key_id=key.id).order_by(
        DeveloperApiKeyUsage.occurred_at.desc()
    ).limit(limit).all()
    total = db.query(func.count(DeveloperApiKeyUsage.id)).filter_by(api_key_id=key.id).scalar() or 0
    return {
        "api_key_id": key.id, "total_requests": total,
        "last_used_at": key.last_used_at.isoformat() if key.last_used_at else None,
        "items": [{
            "endpoint": row.endpoint, "method": row.method,
            "status_code": row.status_code, "occurred_at": row.occurred_at.isoformat(),
        } for row in rows],
    }


def current_developer_api_key(
    request: Request,
    x_onecore_api_key: str = Header(default="", alias="X-OneCore-API-Key"),
    db: Session = Depends(get_db),
) -> DeveloperApiKey:
    """Authenticate a dedicated developer credential and bind its identity to RLS."""
    if not x_onecore_api_key or len(x_onecore_api_key) < 40 or len(x_onecore_api_key) > 256:
        raise HTTPException(401, "A valid X-OneCore-API-Key header is required")
    digest = _key_hash(x_onecore_api_key)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.developer_api_key_hash', :digest, true)"),
                   {"digest": digest})
    key = db.query(DeveloperApiKey).filter_by(secret_hash=digest).first()
    now = _now()
    if not key or key.revoked_at is not None:
        raise HTTPException(401, "Developer API key is invalid or revoked")
    expires_at = key.expires_at
    if expires_at is not None:
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= now:
            raise HTTPException(401, "Developer API key has expired")
    from app.core.security import set_verified_user_context, set_verified_organization_context, set_verified_branch_scope
    from app.core.tenancy import _has_active_module_entitlement
    from app.core.authorization import has_effective_permission
    # The valid secret hash has resolved the key, so its stored owner and tenant
    # are now the trusted identity used for subsequent RLS-protected lookups.
    set_verified_user_context(db, key.created_by_user_id)
    set_verified_organization_context(db, key.organization_id)
    organization = db.query(Organization).filter_by(id=key.organization_id, is_active=True).first()
    owner = db.get(User, key.created_by_user_id)
    membership = db.query(Membership).filter_by(
        user_id=key.created_by_user_id, organization_id=key.organization_id, is_active=True
    ).first()
    if not organization or not owner or not owner.is_active or not membership or membership.role not in {"org_admin", "developer"}:
        raise HTTPException(401, "Developer API key owner no longer has active organization access")
    set_verified_branch_scope(db, getattr(membership, "branch_scope", "") or "")
    if not _has_active_module_entitlement(db, key.organization_id, "developer"):
        raise HTTPException(403, "Developer module is not included in the organization's active subscription")
    if not has_effective_permission(db, membership, "developer", "read"):
        raise HTTPException(403, "Developer API key owner no longer has developer module access")
    _approved_access(db, key.organization_id, key.scopes, key.environment)
    request.state.developer_api_key_id = key.id
    return key


def _developer_scope_membership(db: Session, key: DeveloperApiKey, scope: str | tuple[str, ...], module: str):
    accepted_scopes = (scope,) if isinstance(scope, str) else scope
    if not any(item in (key.scopes or []) for item in accepted_scopes):
        raise HTTPException(403, f"API key does not grant one of: {', '.join(accepted_scopes)}")
    if key.environment == "sandbox":
        raise HTTPException(
            403,
            "Sandbox credentials cannot read live organization records; synthetic fixtures are not enabled for this resource",
        )
    membership = _membership(db, db.get(User, key.created_by_user_id), key.organization_id)
    from app.core.tenancy import _has_active_module_entitlement
    from app.core.authorization import has_effective_permission
    if not _has_active_module_entitlement(db, key.organization_id, module):
        raise HTTPException(403, f"The {module} module is not included in the organization's active subscription")
    if not has_effective_permission(db, membership, module, "read"):
        raise HTTPException(403, f"API key owner does not have {module}:read permission")
    return membership


@router.get("/v1/inventory/movements")
def developer_api_inventory_movements(
    limit: int = Query(default=100, ge=1, le=500),
    key: DeveloperApiKey = Depends(current_developer_api_key),
    db: Session = Depends(get_db),
):
    membership = _developer_scope_membership(db, key, "inventory:read", "inventory")
    query = db.query(InventoryStockMovement, InventoryProduct).join(
        InventoryProduct, InventoryProduct.id == InventoryStockMovement.product_id
    ).filter(InventoryStockMovement.organization_id == key.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(InventoryStockMovement.branch_id.in_(allowed)) if allowed else query.filter(False)
    rows = query.order_by(InventoryStockMovement.created_at.desc()).limit(limit).all()
    db.add(DeveloperApiKeyUsage(api_key_id=key.id, organization_id=key.organization_id,
        endpoint="/api/v1/developer/v1/inventory/movements", method="GET", status_code=200))
    key.last_used_at = _now()
    db.commit()
    return [{"id": movement.id, "product_id": product.id, "sku": product.sku,
        "product_name": product.name, "branch_id": movement.branch_id,
        "warehouse_id": movement.warehouse_id, "quantity_delta": str(movement.quantity_delta),
        "movement_type": movement.movement_type, "reference": movement.reference,
        "created_at": movement.created_at.isoformat()} for movement, product in rows]


@router.get("/v1/procurement/orders")
def developer_api_procurement_orders(
    limit: int = Query(default=100, ge=1, le=500),
    key: DeveloperApiKey = Depends(current_developer_api_key),
    db: Session = Depends(get_db),
):
    membership = _developer_scope_membership(db, key, "procurement:read", "procurement")
    query = db.query(ProcurementPurchaseOrder).filter_by(organization_id=key.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(ProcurementPurchaseOrder.branch_id.in_(allowed)) if allowed else query.filter(False)
    rows = query.order_by(ProcurementPurchaseOrder.created_at.desc()).limit(limit).all()
    db.add(DeveloperApiKeyUsage(api_key_id=key.id, organization_id=key.organization_id,
        endpoint="/api/v1/developer/v1/procurement/orders", method="GET", status_code=200))
    key.last_used_at = _now()
    db.commit()
    return [{"id": row.id, "branch_id": row.branch_id, "supplier_id": row.supplier_id,
        "order_number": row.order_number, "status": row.status, "currency": row.currency,
        "created_at": row.created_at.isoformat()} for row in rows]


@router.get("/v1/invoices")
def developer_api_invoices(
    limit: int = Query(default=100, ge=1, le=500),
    key: DeveloperApiKey = Depends(current_developer_api_key),
    db: Session = Depends(get_db),
):
    membership = _developer_scope_membership(db, key, "invoices:read", "finance")
    query = db.query(AccountingInvoice).filter_by(organization_id=key.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(AccountingInvoice.branch_id.in_(allowed)) if allowed else query.filter(False)
    rows = query.order_by(AccountingInvoice.created_at.desc()).limit(limit).all()
    db.add(DeveloperApiKeyUsage(api_key_id=key.id, organization_id=key.organization_id,
        endpoint="/api/v1/developer/v1/invoices", method="GET", status_code=200))
    key.last_used_at = _now()
    db.commit()
    return [{"id": row.id, "branch_id": row.branch_id, "invoice_type": row.invoice_type,
        "invoice_number": row.invoice_number, "supplier_id": row.supplier_id,
        "contact_id": row.contact_id, "currency": row.currency, "total": str(row.total),
        "amount_paid": str(row.amount_paid),
        "balance": str(row.total - row.amount_paid), "status": row.status,
        "due_date": row.due_date.isoformat()} for row in rows]


@router.get("/v1/payments")
def developer_api_payments(
    limit: int = Query(default=100, ge=1, le=500),
    key: DeveloperApiKey = Depends(current_developer_api_key),
    db: Session = Depends(get_db),
):
    membership = _developer_scope_membership(db, key, "payments:read", "finance")
    query = db.query(AccountingInvoicePayment, AccountingInvoice).join(
        AccountingInvoice, AccountingInvoice.id == AccountingInvoicePayment.invoice_id
    ).filter(AccountingInvoicePayment.organization_id == key.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(AccountingInvoice.branch_id.in_(allowed)) if allowed else query.filter(False)
    rows = query.order_by(AccountingInvoicePayment.created_at.desc()).limit(limit).all()
    db.add(DeveloperApiKeyUsage(api_key_id=key.id, organization_id=key.organization_id,
        endpoint="/api/v1/developer/v1/payments", method="GET", status_code=200))
    key.last_used_at = _now()
    db.commit()
    return [{"id": payment.id, "invoice_id": payment.invoice_id,
        "payment_account_id": payment.payment_account_id, "amount": str(payment.amount),
        "payment_date": payment.payment_date.isoformat(), "reference": payment.reference,
        "journal_id": payment.journal_id, "branch_id": invoice.branch_id}
        for payment, invoice in rows]


@router.get("/v1/inventory/products")
def developer_api_inventory_products(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    key: DeveloperApiKey = Depends(current_developer_api_key),
    db: Session = Depends(get_db),
):
    _developer_scope_membership(db, key, ("inventory:read", "inventory:products:read"), "inventory")
    if key.environment == "sandbox":
        products = []
        data_mode = "synthetic"
    else:
        rows = db.query(InventoryProduct).filter_by(
            organization_id=key.organization_id, is_active=True,
        ).order_by(InventoryProduct.id).limit(limit).all()
        products = [{
            "id": row.id, "sku": row.sku, "name": row.name,
            "description": row.description, "unit": row.unit,
            "sale_price": str(row.sale_price), "currency": "organization_base",
        } for row in rows]
        data_mode = "live"
    _record_api_usage(db, key, request)
    db.commit()
    return {"items": products, "count": len(products), "data_mode": data_mode,
            "limit": limit, "next_cursor": None}


@router.get("/v1/procurement/suppliers")
def developer_api_procurement_suppliers(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    key: DeveloperApiKey = Depends(current_developer_api_key),
    db: Session = Depends(get_db),
):
    _developer_scope_membership(db, key, ("procurement:read", "procurement:suppliers:read"), "procurement")
    if key.environment == "sandbox":
        suppliers = []
        data_mode = "synthetic"
    else:
        rows = db.query(ProcurementSupplier).filter_by(
            organization_id=key.organization_id, is_active=True,
        ).order_by(ProcurementSupplier.id).limit(limit).all()
        suppliers = [{"id": row.id, "name": row.name, "is_active": row.is_active} for row in rows]
        data_mode = "live"
    _record_api_usage(db, key, request)
    db.commit()
    return {"items": suppliers, "count": len(suppliers), "data_mode": data_mode,
            "limit": limit, "next_cursor": None}



@router.get("/v1/organization")
def developer_api_organization(
    request: Request,
    key: DeveloperApiKey = Depends(current_developer_api_key),
    db: Session = Depends(get_db),
):
    if "organization:read" not in (key.scopes or []):
        raise HTTPException(403, "API key does not grant organization:read")
    if key.environment == "sandbox":
        # Sandbox credentials must never read or serialize the real tenant record.
        organization_data = {
            "id": "sandbox-organization",
            "name": "OneCore Sandbox Organization",
            "slug": "onecore-sandbox",
            "industry": "sandbox",
            "country": "KE",
            "currency": "KES",
        }
    else:
        organization = db.query(Organization).filter_by(id=key.organization_id, is_active=True).first()
        if not organization:
            raise HTTPException(404, "Organization not found")
        organization_data = {
            "id": organization.id, "name": organization.name,
            "slug": organization.slug, "industry": organization.industry,
            "country": organization.country, "currency": organization.currency,
        }
    db.add(DeveloperApiKeyUsage(
        api_key_id=key.id, organization_id=key.organization_id,
        endpoint=request.url.path[:255], method=request.method,
        status_code=200,
    ))
    key.last_used_at = _now()
    db.commit()
    return {
        "organization": organization_data,
        "api_key": {
            "prefix": key.key_prefix,
            "environment": key.environment,
            "data_mode": "synthetic" if key.environment == "sandbox" else "live",
        },
    }


@router.get("/v1/finance/accounts")
def developer_api_finance_accounts(
    request: Request,
    key: DeveloperApiKey = Depends(current_developer_api_key),
    db: Session = Depends(get_db),
):
    """Read-only tenant-scoped chart of accounts; no balances or journal access."""
    if "finance:accounts:read" not in (key.scopes or []):
        raise HTTPException(403, "API key does not grant finance:accounts:read")

    from app.core.tenancy import _has_active_module_entitlement
    from app.core.authorization import has_effective_permission

    membership = db.query(Membership).filter_by(
        user_id=key.created_by_user_id,
        organization_id=key.organization_id,
        is_active=True,
    ).first()
    if (
        not membership
        or membership.role not in {"org_admin", "developer"}
        or not _has_active_module_entitlement(db, key.organization_id, "finance")
        or not has_effective_permission(db, membership, "finance", "read")
    ):
        raise HTTPException(403, "API key owner no longer has finance read access")

    if key.environment == "sandbox":
        accounts = [{
            "id": "sandbox-account-1000",
            "code": "1000",
            "name": "Sandbox Cash",
            "account_type": "asset",
            "is_active": True,
        }]
        data_mode = "synthetic"
    else:
        rows = db.query(AccountingAccount).filter_by(
            organization_id=key.organization_id,
            is_active=True,
        ).order_by(AccountingAccount.code.asc()).limit(500).all()
        accounts = [{
            "id": row.id,
            "code": row.code,
            "name": row.name,
            "account_type": row.account_type,
            "is_active": row.is_active,
        } for row in rows]
        data_mode = "live"

    db.add(DeveloperApiKeyUsage(
        api_key_id=key.id,
        organization_id=key.organization_id,
        endpoint=request.url.path[:255],
        method=request.method,
        status_code=200,
    ))
    key.last_used_at = _now()
    db.commit()
    return {
        "count": len(accounts),
        "accounts": accounts,
        "api_key": {"prefix": key.key_prefix, "environment": key.environment, "data_mode": data_mode},
    }



@router.get("/v1/hr/employees")
def developer_api_hr_employees(
    request: Request,
    key: DeveloperApiKey = Depends(current_developer_api_key),
    db: Session = Depends(get_db),
):
    """Read-only minimal employee directory; salary, contact and payroll data are excluded."""
    if "hr:employees:read" not in (key.scopes or []):
        raise HTTPException(403, "API key does not grant hr:employees:read")

    from app.core.tenancy import _has_active_module_entitlement
    from app.core.authorization import has_effective_permission

    membership = db.query(Membership).filter_by(
        user_id=key.created_by_user_id,
        organization_id=key.organization_id,
        is_active=True,
    ).first()
    allowed_roles = {
        "org_admin", "branch_admin", "manager", "accountant",
        "hr_admin", "hr_manager", "payroll_manager",
        "payroll_approver", "payroll_payment", "payroll_accounting",
    }
    if (
        not membership
        or membership.role not in allowed_roles
        or not _has_active_module_entitlement(db, key.organization_id, "hr")
        or not has_effective_permission(db, membership, "hr", "read")
    ):
        raise HTTPException(403, "API key owner no longer has HR read access")

    if key.environment == "sandbox":
        employees = [{
            "id": "sandbox-employee-1", "employee_number": "DEMO-001",
            "first_name": "Demo", "last_name": "Employee",
            "department": "Operations", "job_title": "Sample Role",
            "employment_type": "permanent", "employment_status": "active",
            "branch_id": "sandbox-branch",
        }]
        data_mode = "synthetic"
    else:
        query = db.query(HREmployee).filter_by(organization_id=key.organization_id)
        branch_ids = branch_scope_ids(membership)
        if branch_ids is not None:
            query = query.filter(HREmployee.branch_id.in_(branch_ids)) if branch_ids else query.filter(False)
        rows = query.order_by(HREmployee.employee_number.asc(), HREmployee.id.asc()).limit(500).all()
        employees = [{
            "id": row.id,
            "employee_number": row.employee_number,
            "first_name": row.first_name,
            "last_name": row.last_name,
            "department": row.department,
            "job_title": row.job_title,
            "employment_type": row.employment_type,
            "employment_status": row.employment_status,
            "branch_id": row.branch_id,
        } for row in rows]
        data_mode = "live"

    db.add(DeveloperApiKeyUsage(
        api_key_id=key.id, organization_id=key.organization_id,
        endpoint=request.url.path[:255], method=request.method, status_code=200,
    ))
    key.last_used_at = _now()
    db.commit()
    return {
        "employees": employees,
        "count": len(employees),
        "api_key": {"prefix": key.key_prefix, "environment": key.environment, "data_mode": data_mode},
    }


@router.get("/v1/pos/sales")
def developer_api_pos_sales(request: Request, key: DeveloperApiKey = Depends(current_developer_api_key), db: Session = Depends(get_db)):
    """Read-only, branch-scoped sale summaries; excludes customer and tender details."""
    if "pos:sales:read" not in (key.scopes or []):
        raise HTTPException(403, "API key does not grant pos:sales:read")
    from app.core.tenancy import _has_active_module_entitlement
    from app.core.authorization import has_effective_permission
    membership = db.query(Membership).filter_by(user_id=key.created_by_user_id, organization_id=key.organization_id, is_active=True).first()
    if not membership or membership.role not in {"org_admin", "developer"} or not _has_active_module_entitlement(db, key.organization_id, "pos") or not has_effective_permission(db, membership, "pos", "read"):
        raise HTTPException(403, "API key owner no longer has POS read access")
    if key.environment == "sandbox":
        sales = [{"id": "sandbox-sale-1", "branch_id": "sandbox-branch", "shift_id": "sandbox-shift-1", "status": "posted", "subtotal_amount": "100.00", "discount_amount": "0.00", "tax_amount": "16.00", "total_amount": "116.00", "currency": "KES", "created_at": "2026-01-01T10:00:00+00:00"}]
        data_mode = "synthetic"
    else:
        query = db.query(POSSale).filter_by(organization_id=key.organization_id)
        branch_ids = branch_scope_ids(membership)
        if branch_ids is not None:
            query = query.filter(POSSale.branch_id.in_(branch_ids)) if branch_ids else query.filter(False)
        rows = query.order_by(POSSale.created_at.desc(), POSSale.id.desc()).limit(500).all()
        sales = [{"id": row.id, "branch_id": row.branch_id, "shift_id": row.shift_id, "status": row.status, "subtotal_amount": str(row.subtotal_amount), "discount_amount": str(row.discount_amount), "tax_amount": str(row.tax_amount), "total_amount": str(row.total_amount), "currency": row.currency, "created_at": row.created_at.isoformat() if row.created_at else None} for row in rows]
        data_mode = "live"
    db.add(DeveloperApiKeyUsage(api_key_id=key.id, organization_id=key.organization_id, endpoint=request.url.path[:255], method=request.method, status_code=200))
    key.last_used_at = _now()
    db.commit()
    return {"sales": sales, "count": len(sales), "api_key": {"prefix": key.key_prefix, "environment": key.environment, "data_mode": data_mode}}
