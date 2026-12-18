"""White-label public websites and tenant-scoped website administration."""
import re
import secrets
from datetime import datetime, timezone
from urllib.parse import urlparse, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, CustomDomain, Membership, Organization, Record, User
from app.core.security import current_user, set_verified_user_context, set_verified_organization_context
from app.core.tenancy import active_membership
from app.core.authorization import require_permission

router = APIRouter(prefix="/api/v1/website", tags=["website builder"])
MODULE = "website"
SETTINGS_TYPE = "site_settings"
PAGE_TYPE = "site_page"
RESERVED_HOSTS = {"localhost", "127.0.0.1", "onecore.co.ke", "www.onecore.co.ke"}


def _host(value: str) -> str:
    raw = (value or "").strip().lower().rstrip(".")
    if "://" in raw:
        parsed = urlparse(raw)
        if parsed.port is not None:
            raise HTTPException(422, "Enter a domain name without a port")
        raw = parsed.hostname or ""
    if ":" in raw:
        raise HTTPException(422, "Enter a domain name without a port")
    raw = raw.split("/", 1)[0]
    try:
        raw = raw.encode("idna").decode("ascii")
    except UnicodeError:
        raise HTTPException(422, "Enter a valid internationalized domain name")
    if len(raw) > 253 or not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", raw):
        raise HTTPException(422, "Enter a fully qualified domain, for example www.example.co.ke")
    if raw in RESERVED_HOSTS or raw.endswith(".onecore.co.ke"):
        raise HTTPException(409, "This domain is reserved for OneCore")
    return raw


def _manage(membership):
    require_permission(membership, "manage")


def _record(db: Session, org_id: int, record_type: str):
    return db.query(Record).filter_by(
        organization_id=org_id, module_key=MODULE, record_type=record_type, branch_id=None
    ).first()


def _settings(db: Session, org_id: int):
    row = _record(db, org_id, SETTINGS_TYPE)
    return (row.data or {}) if row else {}

def _feature_state(db: Session, organization_id: int, entitlement_key: str):
    from app.api.platform_admin import tenant_entitlement_state
    return tenant_entitlement_state(db, organization_id, entitlement_key)


def _require_feature(db: Session, organization_id: int, entitlement_key: str):
    state = _feature_state(db, organization_id, entitlement_key)
    if not state.get("enabled"):
        label = "custom domains" if entitlement_key == "custom-domain" else "white-label branding"
        raise HTTPException(403, f"{label.capitalize()} is not enabled for this organisation's subscription")
    return state


class WebsiteSettingsIn(BaseModel):
    site_name: str = Field(default="", max_length=160)
    tagline: str = Field(default="", max_length=240)
    logo_url: str = Field(default="", max_length=1000)
    favicon_url: str = Field(default="", max_length=1000)
    primary_color: str = Field(default="#173b67", pattern=r"^#[0-9a-fA-F]{6}$")
    accent_color: str = Field(default="#e6a23c", pattern=r"^#[0-9a-fA-F]{6}$")
    font_family: str = Field(default="system", max_length=60)
    contact_email: str = Field(default="", max_length=254)
    contact_phone: str = Field(default="", max_length=40)
    address: str = Field(default="", max_length=500)
    about: str = Field(default="", max_length=5000)
    social_links: dict[str, str] = Field(default_factory=dict)
    seo_title: str = Field(default="", max_length=180)
    seo_description: str = Field(default="", max_length=320)
    animation_style: str = Field(default="none", pattern=r"^(none|fade|rise|slide|float)$")
    published: bool = False


class WebsitePageIn(BaseModel):
    slug: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    title: str = Field(min_length=1, max_length=180)
    summary: str = Field(default="", max_length=500)
    body: str = Field(default="", max_length=20000)
    page_type: str = Field(default="content", pattern=r"^(home|content|contact|landing|blog)$")
    published: bool = False
    sort_order: int = Field(default=0, ge=0, le=10000)
    animation_style: str = Field(default="none", pattern=r"^(none|fade|rise|slide|float)$")


class DomainIn(BaseModel):
    hostname: str = Field(min_length=4, max_length=253)

    @field_validator("hostname")
    @classmethod
    def normalize_hostname(cls, value):
        return _host(value)


def _page_payload(row: Record):
    data = row.data if isinstance(row.data, dict) else {}
    return {
        "id": row.id, "slug": data.get("slug", ""), "title": data.get("title", ""),
        "summary": data.get("summary", ""), "body": data.get("body", ""),
        "page_type": data.get("page_type", "content"), "published": bool(data.get("published")),
        "sort_order": int(data.get("sort_order") or 0),
        "animation_style": data.get("animation_style", "none"),
    }


@router.get("/resolve-host")
def resolve_website_host(
    request: Request,
    host: str | None = Query(default=None, min_length=1, max_length=253),
    db: Session = Depends(get_db),
):
    """Public, non-sensitive branding lookup for a verified custom-domain login page."""
    hostname = _host(host or request.headers.get("host", ""))
    domain = db.query(CustomDomain).filter_by(
        hostname=hostname, status="active", tls_status="active"
    ).first()
    if not domain:
        raise HTTPException(404, "This domain is not active in OneCore")
    org = db.query(Organization).filter_by(id=domain.organization_id, is_active=True).first()
    if not org:
        raise HTTPException(404, "Organisation is unavailable")
    set_verified_organization_context(db, org.id)
    _require_feature(db, org.id, "custom-domain")
    branding_enabled = bool(_feature_state(db, org.id, "white-label-branding").get("enabled"))
    settings = _settings(db, org.id) if branding_enabled else {}
    return {
        "custom_domain": True,
        "brand": {
            "name": str(settings.get("site_name") or org.name)[:160],
            "logo_url": str(settings.get("logo_url") or "")[:1000],
            "favicon_url": str(settings.get("favicon_url") or "")[:1000],
            "primary_color": str(settings.get("primary_color") or "#173b67"),
            "accent_color": str(settings.get("accent_color") or "#e6a23c"),
        },
        "footer_attribution": "Powered by OneCore Solutions Ltd",
    }


@router.get("/host-context")
def get_website_host_context(
    request: Request,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Resolve the signed-in staff member's organisation from its verified portal origin."""
    origin = request.headers.get("origin", "")
    forwarded_host = request.headers.get("x-forwarded-host", "")
    host_header = forwarded_host or request.headers.get("host", "")
    try:
        origin_host = urlsplit(origin).hostname if origin else None
        if not origin_host and host_header:
            origin_host = urlsplit("//" + host_header).hostname
    except ValueError:
        origin_host = None
    if not origin_host:
        return {"custom_domain": False}
    origin_host = origin_host.lower().rstrip(".")
    if origin_host in RESERVED_HOSTS or origin_host.endswith(".onecore.co.ke") or origin_host.endswith(".vercel.app"):
        return {"custom_domain": False}
    hostname = _host(origin_host)
    domain = db.query(CustomDomain).filter_by(
        hostname=hostname, status="active", tls_status="active"
    ).first()
    if not domain:
        raise HTTPException(404, "This staff domain is not active in OneCore")
    organization = db.query(Organization).filter_by(
        id=domain.organization_id, is_active=True
    ).first()
    if not organization:
        raise HTTPException(404, "Organization is unavailable")
    membership = db.query(Membership).filter_by(
        user_id=user.id, organization_id=organization.id, is_active=True
    ).first()
    if not membership:
        raise HTTPException(403, "Your account does not have access to this organization's staff portal")
    set_verified_user_context(db, user.id)
    set_verified_organization_context(db, organization.id)
    _require_feature(db, organization.id, "custom-domain")
    branding_enabled = bool(_feature_state(db, organization.id, "white-label-branding").get("enabled"))
    brand_settings = _settings(db, organization.id) if branding_enabled else {}
    return {
        "custom_domain": True,
        "organization_id": organization.id,
        "organization_name": organization.name,
        "brand": {
            "name": str((brand_settings.get("site_name") or organization.name))[:160],
            "logo_url": str(brand_settings.get("logo_url") or "")[:1000],
            "favicon_url": str(brand_settings.get("favicon_url") or "")[:1000],
            "primary_color": str(brand_settings.get("primary_color") or "#173b67"),
            "accent_color": str(brand_settings.get("accent_color") or "#e6a23c"),
        },
    }


@router.get("/public")
def get_public_website(
    request: Request,
    host: str | None = Query(default=None, min_length=1, max_length=253),
    db: Session = Depends(get_db),
):
    """Return published content for a verified customer hostname.

    The explicit host query remains supported for the shared OneCore frontend,
    which calls the shared API origin. Direct same-origin deployments may omit
    it and use the request Host header. The hostname is never accepted as an
    organization ID and must resolve to an active, TLS-ready CustomDomain.
    """
    hostname = _host(host or request.headers.get("host", ""))
    domain = db.query(CustomDomain).filter_by(
        hostname=hostname, status="active", tls_status="active"
    ).first()
    if not domain:
        raise HTTPException(404, "No published website is connected to this domain")
    org = db.query(Organization).filter_by(id=domain.organization_id, is_active=True).first()
    if not org:
        raise HTTPException(404, "Website is unavailable")
    set_verified_organization_context(db, org.id)
    _require_feature(db, org.id, "custom-domain")
    _require_feature(db, org.id, "white-label-branding")
    settings = _settings(db, org.id)
    if settings.get("published") is not True:
        raise HTTPException(404, "This website has not been published")
    pages = db.query(Record).filter_by(
        organization_id=org.id, module_key=MODULE, record_type=PAGE_TYPE, branch_id=None
    ).all()
    public_pages = [_page_payload(row) for row in pages if isinstance(row.data, dict) and row.data.get("published") is True]
    public_pages.sort(key=lambda page: (page["sort_order"], page["title"].lower()))
    # Strict public allow-list: no tenant IDs, internal records, staff or subscription data.
    # Customer-owned domains retain the contractual OneCore footer attribution.
    return {
        "brand": {
            "name": str(settings.get("site_name") or org.name)[:160],
            "tagline": str(settings.get("tagline") or "")[:240],
            "logo_url": str(settings.get("logo_url") or "")[:1000],
            "favicon_url": str(settings.get("favicon_url") or "")[:1000],
            "primary_color": str(settings.get("primary_color") or "#173b67"),
            "accent_color": str(settings.get("accent_color") or "#e6a23c"),
            "font_family": str(settings.get("font_family") or "system")[:60],
            "contact_email": str(settings.get("contact_email") or "")[:254],
            "contact_phone": str(settings.get("contact_phone") or "")[:40],
            "address": str(settings.get("address") or "")[:500],
            "about": str(settings.get("about") or "")[:5000],
            "social_links": settings.get("social_links") if isinstance(settings.get("social_links"), dict) else {},
            "seo_title": str(settings.get("seo_title") or settings.get("site_name") or org.name)[:180],
            "seo_description": str(settings.get("seo_description") or settings.get("tagline") or "")[:320],
            "animation_style": str(settings.get("animation_style") or "none"),
        },
        "pages": public_pages,
        "footer_attribution": "Powered by OneCore Solutions Ltd",
    }



@router.get("/settings")
def get_website_settings(membership=Depends(active_membership), db: Session = Depends(get_db)):
    return _settings(db, membership.organization_id)


@router.get("/pages")
def list_website_pages(membership=Depends(active_membership), db: Session = Depends(get_db)):
    rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=MODULE,
        record_type=PAGE_TYPE, branch_id=None
    ).order_by(Record.id.desc()).all()
    return [_page_payload(row) for row in rows]


@router.get("/domains")
def list_website_domains(membership=Depends(active_membership), db: Session = Depends(get_db)):
    rows = db.query(CustomDomain).filter_by(
        organization_id=membership.organization_id
    ).order_by(CustomDomain.created_at.desc()).all()
    return [{
        "id": row.id, "hostname": row.hostname, "status": row.status,
        "tls_status": row.tls_status, "is_primary": row.is_primary,
        "verification_txt_name": f"_onecore-verification.{row.hostname}",
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]


@router.get("/admin")
def get_website_admin(membership=Depends(active_membership), db: Session = Depends(get_db)):
    rows = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=MODULE,
        record_type=PAGE_TYPE, branch_id=None
    ).all()
    domains = db.query(CustomDomain).filter_by(organization_id=membership.organization_id).order_by(CustomDomain.created_at.desc()).all()
    return {
        "settings": _settings(db, membership.organization_id),
        "pages": [_page_payload(row) for row in rows],
        "domains": [{
            "id": row.id, "hostname": row.hostname, "status": row.status,
            "tls_status": row.tls_status, "is_primary": row.is_primary,
            "verification_txt_name": f"_onecore-verification.{row.hostname}",
            "verification_txt_value": f"onecore-verification={row.verification_token}",
            "created_at": row.created_at.isoformat() if row.created_at else None,
        } for row in domains],
        "powered_by": "Powered by OneCore Solutions Ltd",
        "features": {
            "white_label_branding": bool(_feature_state(db, membership.organization_id, "white-label-branding").get("enabled")),
            "custom_domain": bool(_feature_state(db, membership.organization_id, "custom-domain").get("enabled")),
        },
    }


@router.put("/settings")
def save_website_settings(payload: WebsiteSettingsIn, membership=Depends(active_membership),
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    _manage(membership)
    _require_feature(db, membership.organization_id, "white-label-branding")
    row = _record(db, membership.organization_id, SETTINGS_TYPE)
    data = payload.model_dump()
    if row is None:
        row = Record(organization_id=membership.organization_id, module_key=MODULE,
                     record_type=SETTINGS_TYPE, branch_id=None, created_by=user.id, data=data)
        db.add(row)
    else:
        row.data = data
    db.flush()
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="website.settings.updated", resource_type="website_settings", resource_id=str(row.id),
        detail=f"published={payload.published}"))
    db.commit()
    return {"updated": True, "settings": data}


@router.post("/pages")
def create_website_page(payload: WebsitePageIn, membership=Depends(active_membership),
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    _manage(membership)
    _require_feature(db, membership.organization_id, "white-label-branding")
    existing = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key=MODULE,
        record_type=PAGE_TYPE, branch_id=None
    ).all()
    if any((row.data or {}).get("slug") == payload.slug for row in existing):
        raise HTTPException(409, "A page with this URL slug already exists")
    row = Record(organization_id=membership.organization_id, module_key=MODULE,
                 record_type=PAGE_TYPE, branch_id=None, created_by=user.id, data=payload.model_dump())
    db.add(row)
    db.flush()
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="website.page.created", resource_type="website_page", resource_id=str(row.id),
        detail=f"slug={payload.slug}"))
    db.commit()
    return _page_payload(row)


@router.put("/pages/{page_id}")
def update_website_page(page_id: int, payload: WebsitePageIn, membership=Depends(active_membership),
                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    _manage(membership)
    _require_feature(db, membership.organization_id, "white-label-branding")
    row = db.query(Record).filter_by(
        id=page_id, organization_id=membership.organization_id,
        module_key=MODULE, record_type=PAGE_TYPE, branch_id=None
    ).first()
    if not row:
        raise HTTPException(404, "Website page not found")
    duplicates = db.query(Record).filter(
        Record.organization_id == membership.organization_id, Record.module_key == MODULE,
        Record.record_type == PAGE_TYPE, Record.id != page_id
    ).all()
    if any((item.data or {}).get("slug") == payload.slug for item in duplicates):
        raise HTTPException(409, "A page with this URL slug already exists")
    row.data = payload.model_dump()
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="website.page.updated", resource_type="website_page", resource_id=str(row.id),
        detail=f"slug={payload.slug}"))
    db.commit()
    return _page_payload(row)


@router.delete("/pages/{page_id}")
def delete_website_page(page_id: int, membership=Depends(active_membership),
                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    _manage(membership)
    row = db.query(Record).filter_by(
        id=page_id, organization_id=membership.organization_id,
        module_key=MODULE, record_type=PAGE_TYPE, branch_id=None
    ).first()
    if not row:
        raise HTTPException(404, "Website page not found")
    db.delete(row)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="website.page.deleted", resource_type="website_page", resource_id=str(page_id)))
    db.commit()
    return {"deleted": True}


@router.post("/domains")
def add_website_domain(payload: DomainIn, membership=Depends(active_membership),
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    _manage(membership)
    _require_feature(db, membership.organization_id, "custom-domain")
    if db.query(CustomDomain).filter_by(hostname=payload.hostname).first():
        raise HTTPException(409, "This domain is already registered")
    row = CustomDomain(
        organization_id=membership.organization_id, hostname=payload.hostname,
        verification_token=secrets.token_urlsafe(24), status="pending_verification",
        tls_status="pending_dns", is_primary=False,
    )
    db.add(row)
    db.flush()
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="website.domain.added", resource_type="custom_domain", resource_id=str(row.id),
        detail=f"hostname={payload.hostname}"))
    db.commit()
    return {
        "id": row.id, "hostname": row.hostname, "status": row.status,
        "dns_records": [{"type": "TXT", "name": f"_onecore-verification.{row.hostname}",
                         "value": f"onecore-verification={row.verification_token}"}],
        "note": "Add the TXT ownership record. After verification, use the hosting-specific A/CNAME target shown in the OneCore Vercel project. Do not change existing MX or email records.",
    }


@router.post("/domains/{domain_id}/verify")
def verify_website_domain(domain_id: int, membership=Depends(active_membership),
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    _manage(membership)
    _require_feature(db, membership.organization_id, "custom-domain")
    row = db.query(CustomDomain).filter_by(
        id=domain_id, organization_id=membership.organization_id
    ).first()
    if not row:
        raise HTTPException(404, "Domain not found")
    try:
        import dns.resolver
        answers = dns.resolver.resolve(f"_onecore-verification.{row.hostname}", "TXT", lifetime=5)
        values = {part.decode("utf-8") if isinstance(part, bytes) else str(part)
                  for answer in answers for part in answer.strings}
    except ImportError:
        raise HTTPException(503, "DNS TXT verification is not available on this API deployment yet")
    except Exception:
        raise HTTPException(409, "DNS verification record was not found yet; allow DNS propagation and retry")
    if f"onecore-verification={row.verification_token}" not in values:
        raise HTTPException(409, "The DNS TXT value does not match this domain's verification token")
    row.status = "verified"
    row.verified_at = datetime.now(timezone.utc)
    row.tls_status = "pending_vercel"
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="website.domain.verified", resource_type="custom_domain", resource_id=str(row.id),
        detail=f"hostname={row.hostname};tls=pending_vercel"))
    db.commit()
    return {"verified": True, "status": row.status, "tls_status": row.tls_status,
            "next_step": "Attach this hostname to the OneCore production Vercel project, apply the exact DNS target Vercel displays, wait for HTTPS certificate issuance, then ask Superadmin to activate it."}


@router.post("/domains/{domain_id}/primary")
def set_primary_website_domain(domain_id: int, membership=Depends(active_membership),
                              user: User = Depends(current_user), db: Session = Depends(get_db)):
    _manage(membership)
    _require_feature(db, membership.organization_id, "custom-domain")
    row = db.query(CustomDomain).filter_by(
        id=domain_id, organization_id=membership.organization_id,
        status="active", tls_status="active",
    ).first()
    if not row:
        raise HTTPException(409, "Only an active HTTPS domain can be primary")
    db.query(CustomDomain).filter_by(organization_id=membership.organization_id).update({"is_primary": False})
    row.is_primary = True
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="website.domain.primary_changed", resource_type="custom_domain",
        resource_id=str(row.id), detail=row.hostname))
    db.commit()
    return {"id": row.id, "hostname": row.hostname, "is_primary": True}


@router.delete("/domains/{domain_id}")
def remove_website_domain(domain_id: int, membership=Depends(active_membership),
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    _manage(membership)
    row = db.query(CustomDomain).filter_by(
        id=domain_id, organization_id=membership.organization_id
    ).first()
    if not row:
        raise HTTPException(404, "Domain not found")
    db.delete(row)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="website.domain.removed", resource_type="custom_domain", resource_id=str(domain_id)))
    db.commit()
    return {"deleted": True}
