"""Effective workspace access: subscription modules intersected with membership role and branch scope.

This endpoint is the UI's source of truth. It does not replace endpoint-level
authorization; business APIs must continue enforcing their own permissions.
"""
from datetime import datetime, timezone
import re
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, Branch, Organization, Record, User
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.platform_catalog_models import PlatformModule
from app.core.platform_product_models import TenantProductProfile
from app.core.platform_solution_models import PlatformSolutionCategory, PlatformSolutionCapability
from app.core.module_registry import grouped_module_catalog, missing_module_dependencies
from app.core.product_registry import build_client_product_profile_payload
from app.core.authorization import module_for_request_path
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import ALL_TENANT_MODULES, ROLE_PERMISSIONS, branch_scope_ids, has_effective_permission
from app.core.tenancy import _has_active_module_entitlement

router = APIRouter(prefix="/api/v1/workspace", tags=["workspace access"])

ALWAYS_AVAILABLE = {"support", "customer-admin"}
PLATFORM_ROLES = {"root_superadmin", "platform_admin"}


def _entitled_modules(entitlements: dict | None) -> set[str]:
    """Read an explicit module allow-list; absent/invalid lists fail closed."""
    value = (entitlements or {}).get("modules", (entitlements or {}).get("module_keys"))
    if value == "*":
        return set(ALL_TENANT_MODULES)
    if isinstance(value, dict):
        return {str(key).strip().lower() for key, enabled in value.items() if enabled is True}
    if isinstance(value, list):
        return {str(item).strip().lower() for item in value if isinstance(item, str) and item.strip()}
    return set()


def _active_subscription(db: Session, organization_id: int):
    now = datetime.now(timezone.utc)
    rows = db.query(OrganizationSubscription).filter(
        OrganizationSubscription.organization_id == organization_id,
        OrganizationSubscription.status.in_(("active", "trialing")),
    ).order_by(OrganizationSubscription.created_at.desc()).all()
    for row in rows:
        # Match the API entitlement guard: a future-dated subscription is not
        # active yet, and a naive database timestamp is interpreted as UTC.
        start = row.starts_at
        end = row.ends_at
        if start is not None and start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if end is not None and end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        if (start is not None and start > now) or (end is not None and end <= now):
            continue
        plan = db.get(SubscriptionPlan, row.plan_id)
        if plan and plan.is_active:
            return row, plan
    return None, None



class OrganizationProfileUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    industry: str | None = Field(default=None, min_length=2, max_length=100)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    timezone: str | None = Field(default=None, min_length=1, max_length=80)
    mfa_required: bool | None = None

    @field_validator("name", "industry", "country", "currency", "timezone", mode="before")
    @classmethod
    def normalize_profile_strings(cls, value):
        if value is None:
            return value
        if not isinstance(value, str):
            raise ValueError("Organization profile fields must be strings")
        value = value.strip()
        if not value:
            raise ValueError("Organization profile fields cannot be blank")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value):
        if value is None:
            return value
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Timezone must be a valid IANA timezone") from exc
        return value


@router.get("/organization")
def get_organization_profile(membership=Depends(active_membership), db: Session = Depends(get_db)):
    _require_org_admin(membership)
    organization = db.get(Organization, membership.organization_id)
    if organization is None or not organization.is_active:
        raise HTTPException(404, "Organization not found")
    return {
        "id": organization.id, "name": organization.name, "slug": organization.slug,
        "industry": organization.industry, "country": organization.country,
        "currency": organization.currency, "timezone": organization.timezone,
        "mfa_required": bool(organization.mfa_required),
        "created_at": organization.created_at.isoformat(),
    }


@router.put("/organization")
def update_organization_profile(
    payload: OrganizationProfileUpdateIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    organization = db.query(Organization).filter_by(
        id=membership.organization_id, is_active=True
    ).with_for_update().first()
    if organization is None:
        raise HTTPException(404, "Organization not found")
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(422, "Provide at least one organization profile field to update")
    before = {key: getattr(organization, key) for key in changes}
    for key, value in changes.items():
        setattr(organization, key, value.strip() if isinstance(value, str) else value)
    db.flush()
    after = {key: getattr(organization, key) for key in changes}
    changed = {key: {"from": before[key], "to": after[key]} for key in changes if before[key] != after[key]}
    if changed:
        db.add(AuditEvent(
            actor_user_id=user.id, organization_id=organization.id,
            action="workspace.organization_security_setting_updated" if "mfa_required" in changed else "workspace.organization_profile_updated",
            resource_type="organization", resource_id=str(organization.id),
            detail=str(changed),
        ))
    db.commit()
    db.refresh(organization)
    return {
        "id": organization.id, "name": organization.name, "slug": organization.slug,
        "industry": organization.industry, "country": organization.country,
        "currency": organization.currency, "timezone": organization.timezone,
        "mfa_required": bool(organization.mfa_required),
        "updated": bool(changed),
    }


class OrganizationFirstLoginSetupIn(BaseModel):
    branch_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    branch_name: str = Field(min_length=2, max_length=180)
    branch_address: str = Field(default="", max_length=500)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    timezone: str = Field(min_length=1, max_length=80)
    financial_year_start_month: int = Field(ge=1, le=12)
    financial_year_start_day: int = Field(ge=1, le=31)
    departments: list[str] = Field(default_factory=list, max_length=30)
    mfa_required: bool = False
    institution_type: str = Field(default="", max_length=40)
    academic_year_label: str = Field(default="2026", min_length=2, max_length=64)
    calendar_cycle_type: str = Field(default="terms", max_length=40)
    period_names: list[str] = Field(default_factory=list, max_length=30)
    grading_system: str = Field(default="cbc", max_length=32)
    academic_structure_config: dict[str, object] = Field(default_factory=dict)
    logo_url: str = Field(default="", max_length=1000)
    primary_color: str = Field(default="#b91c2b", pattern=r"^#[0-9a-fA-F]{6}$")
    secondary_color: str = Field(default="#0f172a", pattern=r"^#[0-9a-fA-F]{6}$")
    website_url: str = Field(default="", max_length=300)


@router.get("/setup")
def get_organization_first_login_setup(
    membership=Depends(active_membership), db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    setup = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="customer-admin",
        record_type="organization_setup", branch_id=None,
    ).order_by(Record.id.desc()).first()
    branches = db.query(Branch).filter_by(
        organization_id=membership.organization_id, is_active=True
    ).order_by(Branch.created_at.asc()).all()
    departments = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="hr",
        record_type="department",
    ).order_by(Record.id.asc()).all()
    organization = db.get(Organization, membership.organization_id)
    profile = db.query(TenantProductProfile).filter_by(
        organization_id=membership.organization_id
    ).first()
    return {
        "completed": bool((setup.data or {}).get("completed")) if setup else False,
        "settings": (setup.data or {}) if setup else {},
        "organization": {
            "name": organization.name, "industry": organization.industry,
            "currency": organization.currency, "timezone": organization.timezone,
            "mfa_required": bool(organization.mfa_required),
        },
        "branches": [{"id": item.id, "code": item.code, "name": item.name, "address": item.address} for item in branches],
        "departments": [{"id": item.id, "name": (item.data or {}).get("name"), "code": (item.data or {}).get("code")} for item in departments],
        "product_profile": (
            {
                "institution_type": profile.institution_type,
                "academic_year_label": profile.academic_year_label,
                "calendar_cycle_type": (profile.academic_structure_config or {}).get("calendar_cycle_type", "terms"),
                "period_names": (profile.academic_structure_config or {}).get("period_names", []),
                "grading_system": profile.grading_system,
                "academic_structure_config": profile.academic_structure_config or {},
                "logo_url": profile.logo_url,
                "primary_color": profile.primary_color,
                "secondary_color": profile.secondary_color,
                "website_url": profile.website_url,
            }
            if profile else None
        ),
    }


@router.put("/setup")
def save_organization_first_login_setup(
    payload: OrganizationFirstLoginSetupIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Atomically save first-login settings; retries do not duplicate branches or departments."""
    _require_org_admin(membership)
    try:
        ZoneInfo(payload.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(422, "Timezone must be a valid IANA timezone") from exc
    import calendar
    if payload.financial_year_start_day > calendar.monthrange(2024, payload.financial_year_start_month)[1]:
        raise HTTPException(422, "Financial year start day is invalid for the selected month")
    normalized_departments = []
    seen = set()
    for name in payload.departments:
        clean = name.strip()
        if len(clean) < 2:
            raise HTTPException(422, "Department names must contain at least two characters")
        code = re.sub(r"[^A-Za-z0-9]+", "-", clean).strip("-").upper()[:30]
        if not code or code in seen:
            raise HTTPException(422, "Department names must produce unique department codes")
        seen.add(code)
        normalized_departments.append((clean, code))
    organization = db.query(Organization).filter_by(
        id=membership.organization_id, is_active=True
    ).with_for_update().first()
    if not organization:
        raise HTTPException(404, "Organization not found")
    organization.currency = payload.currency
    organization.timezone = payload.timezone
    organization.mfa_required = payload.mfa_required
    branch = db.query(Branch).filter_by(
        organization_id=organization.id, code=payload.branch_code.strip()
    ).with_for_update().first()
    if branch is None:
        branch = Branch(
            id=str(uuid.uuid4()), organization_id=organization.id,
            code=payload.branch_code.strip(), name=payload.branch_name.strip(),
            address=payload.branch_address.strip(), is_active=True,
        )
        db.add(branch)
        db.flush()
    elif not branch.is_active:
        raise HTTPException(409, "The selected default branch code belongs to an inactive branch")
    existing_departments = db.query(Record).filter_by(
        organization_id=organization.id, module_key="hr", record_type="department"
    ).all()
    existing_codes = {(row.data or {}).get("code") for row in existing_departments}
    for name, code in normalized_departments:
        if code in existing_codes:
            continue
        db.add(Record(
            organization_id=organization.id, module_key="hr", record_type="department",
            branch_id=branch.id, created_by=user.id,
            data={"name": name, "code": code, "description": "Created during OneCore first-login setup",
                  "manager_user_ids": [], "is_active": True},
        ))
    setup = db.query(Record).filter_by(
        organization_id=organization.id, module_key="customer-admin",
        record_type="organization_setup", branch_id=None,
    ).with_for_update().first()
    setup_data = {
        "completed": True, "financial_year_start_month": payload.financial_year_start_month,
        "financial_year_start_day": payload.financial_year_start_day,
        "default_branch_code": branch.code, "default_branch_id": branch.id,
        "departments": [{"name": name, "code": code} for name, code in normalized_departments],
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if setup is None:
        setup = Record(
            organization_id=organization.id, module_key="customer-admin",
            record_type="organization_setup", branch_id=None, created_by=user.id,
            data=setup_data,
        )
        db.add(setup)
    else:
        setup.data = setup_data

    if organization.industry and organization.industry.lower() in {
        "education", "school", "university", "college", "tvet", "higher education"
    }:
        from app.core.product_registry import (
            EDUCATION_INSTITUTION_TYPES,
            MANDATORY_EDUCATION_MODULES,
        )
        institution_types = {item["key"]: item for item in EDUCATION_INSTITUTION_TYPES}
        institution_type = payload.institution_type.strip() if payload.institution_type.strip() else "combined_school"
        if institution_type not in institution_types:
            raise HTTPException(422, f"Unsupported education institution type '{institution_type}'")
        institution = institution_types[institution_type]
        period_names = [
            name.strip() for name in payload.period_names
            if isinstance(name, str) and name.strip()
        ] or institution["default_period_names"]
        academic_config = {
            **payload.academic_structure_config,
            "calendar_cycle_type": payload.calendar_cycle_type or institution["default_calendar_type"],
            "period_names": period_names,
        }
        enabled_modules = sorted(set(
            list(MANDATORY_EDUCATION_MODULES) + institution.get("default_modules", [])
        ))
        profile = db.query(TenantProductProfile).filter_by(
            organization_id=organization.id
        ).with_for_update().first()
        profile_was_missing = profile is None
        if profile is None:
            profile = TenantProductProfile(
                organization_id=organization.id,
                product_key="onecore-education",
                institution_type=institution_type,
                legal_name=organization.name,
                display_name=organization.name,
                package_code="standard",
                status="active",
                provisioned_by_user_id=user.id,
                provisioned_at=datetime.now(timezone.utc),
            )
            db.add(profile)
            db.flush()
        profile.institution_type = institution_type
        profile.display_name = organization.name
        profile.legal_name = organization.name
        profile.academic_year_label = payload.academic_year_label
        profile.grading_system = payload.grading_system or institution["default_grading_system"]
        profile.academic_structure_config = academic_config
        profile.logo_url = payload.logo_url.strip()
        profile.primary_color = payload.primary_color
        profile.secondary_color = payload.secondary_color
        profile.website_url = payload.website_url.strip()
        profile.contact_email = ""
        profile.enabled_education_modules = enabled_modules
        profile.status = "active"

        if profile_was_missing:
            from app.api.product_centre import _seed_initial_education_structure
            _seed_initial_education_structure(
                db,
                organization=organization,
                branch=branch,
                institution_type=institution_type,
                academic_year_label=payload.academic_year_label,
                calendar_cycle_type=payload.calendar_cycle_type or institution["default_calendar_type"],
                period_names=period_names,
                academic_config=payload.academic_structure_config,
                actor_user_id=user.id,
            )

        website_settings = db.query(Record).filter_by(
            organization_id=organization.id,
            module_key="website",
            record_type="site_settings",
            branch_id=None,
        ).with_for_update().first()
        website_data = {
            "site_name": organization.name,
            "tagline": f"{institution['name']} management portal",
            "logo_url": payload.logo_url.strip(),
            "favicon_url": "",
            "primary_color": payload.primary_color,
            "accent_color": payload.secondary_color,
            "font_family": "system",
            "contact_email": "",
            "contact_phone": "",
            "address": payload.branch_address.strip(),
            "about": f"{organization.name} is managed through OneCore.",
            "social_links": {},
            "published": True,
        }
        if website_settings is None:
            db.add(Record(
                organization_id=organization.id,
                module_key="website",
                record_type="site_settings",
                branch_id=None,
                created_by=user.id,
                data=website_data,
            ))
        else:
            website_settings.data = website_data
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=organization.id,
        action="workspace.organization_first_login_setup_completed",
        resource_type="organization", resource_id=str(organization.id),
        detail=f"branch={branch.code};currency={organization.currency};financial_year={payload.financial_year_start_month:02d}-{payload.financial_year_start_day:02d};departments={len(normalized_departments)};mfa_required={organization.mfa_required}",
    ))
    db.commit()
    return {"completed": True, "branch": {"id": branch.id, "code": branch.code, "name": branch.name},
            "currency": organization.currency, "timezone": organization.timezone,
            "financial_year_start_month": payload.financial_year_start_month,
            "financial_year_start_day": payload.financial_year_start_day,
            "departments_created": len(normalized_departments), "mfa_required": organization.mfa_required}


class ModuleActivationIn(BaseModel):
    modules: list[str] = Field(default_factory=list, max_length=100)


def _organization_module_activation(db: Session, organization_id: int, entitled: set[str]) -> set[str]:
    row = db.query(Record).filter_by(
        organization_id=organization_id, module_key="customer-admin",
        record_type="module_activation", branch_id=None,
    ).first()
    if row is None:
        return set(entitled)
    configured = (row.data or {}).get("enabled_modules", [])
    if not isinstance(configured, list):
        return set()
    return set(configured) & set(entitled)


def _role_administration_modules(role: str) -> set[str]:
    """Organization-wide administration screens belong only to org_admin."""
    if (role or "").lower() == "org_admin":
        return {"customer-admin", "permissions"}
    return set()


def _require_org_admin(membership):
    if (membership.role or "").lower() != "org_admin":
        raise HTTPException(403, "Organization administrator role required")


@router.get("/audit")
def get_organization_audit(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=100000),
    action: str | None = Query(default=None, max_length=120),
    resource_type: str | None = Query(default=None, max_length=80),
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    query = db.query(AuditEvent).filter_by(organization_id=membership.organization_id)
    if action:
        query = query.filter(AuditEvent.action == action.strip())
    if resource_type:
        query = query.filter(AuditEvent.resource_type == resource_type.strip())
    rows = query.order_by(AuditEvent.id.desc()).offset(offset).limit(limit).all()
    return [
        {
            "id": row.id, "actor_user_id": row.actor_user_id, "action": row.action,
            "resource_type": row.resource_type, "resource_id": row.resource_id,
            "detail": row.detail, "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


@router.get("/modules/catalog")
def get_organization_module_catalog(
    request: Request,
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Return canonical groups with independent entitlement, activation and user access flags."""
    entitled = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, membership.organization_id, module)
    }
    enabled = _organization_module_activation(db, membership.organization_id, entitled)
    readable = {
        module for module in enabled
        if has_effective_permission(db, membership, module, "read")
    }
    platform_rows = db.query(PlatformModule).filter(
        PlatformModule.module_key.in_(list(ALL_TENANT_MODULES))
    ).all()
    platform_status = {row.module_key: row.status for row in platform_rows}
    groups = grouped_module_catalog(entitled, enabled, readable, platform_status)
    modules_by_key = {
        module["key"]: module
        for group in groups
        for module in group["modules"]
    }
    # Each BOS solution is the customer-facing workspace boundary. Legacy
    # module keys remain internal capability routes and keep their own API
    # entitlement/permission checks.
    api_operations_by_module = {}
    for route in request.app.routes:
        route_path = getattr(route, "path", "")
        if not route_path.startswith("/api/v1/"):
            continue
        route_module = module_for_request_path(route_path)
        if route_module not in ALL_TENANT_MODULES:
            continue
        methods = sorted(method for method in (getattr(route, "methods", None) or set())
                         if method not in {"HEAD", "OPTIONS"})
        if methods:
            api_operations_by_module.setdefault(route_module, []).append({
                "path": route_path,
                "methods": methods,
            })
    for operations in api_operations_by_module.values():
        operations.sort(key=lambda item: (item["path"], item["methods"]))

    solution_categories = db.query(PlatformSolutionCategory).filter(
        PlatformSolutionCategory.status == "active"
    ).order_by(PlatformSolutionCategory.sort_order, PlatformSolutionCategory.category_key).all()
    category_ids = {category.id for category in solution_categories}
    configured_capabilities = (
        db.query(PlatformSolutionCapability)
        .filter(PlatformSolutionCapability.category_id.in_(category_ids))
        .all()
        if category_ids else []
    )
    capabilities_by_category = {}
    for capability in configured_capabilities:
        capabilities_by_category.setdefault(capability.category_id, []).append(capability.module_key)

    solutions = []
    for category in solution_categories:
        capabilities = []
        for capability_key in sorted(set(capabilities_by_category.get(category.id, []))):
            module = modules_by_key.get(capability_key)
            api_operations = api_operations_by_module.get(capability_key, [])
            if (not module or not api_operations
                    or module["platform_status"] not in {"active", "beta", "deprecated"}):
                continue
            # A capability is exposed only when its persisted ownership has
            # at least one registered API operation classified to that key.
            capabilities.append({
                "key": capability_key,
                "name": module["name"],
                "description": module["description"],
                "workspace_path": f"/app/{capability_key}",
                "api_operations": api_operations,
                "entitled": module["entitled"],
                "organization_enabled": module["organization_enabled"],
                "user_can_read": module["user_can_read"],
                "available": module["available"],
            })
        solutions.append({
            "key": category.category_key,
            "name": category.name,
            "capabilities": capabilities,
            "available_capabilities": sum(1 for item in capabilities if item["available"]),
        })
    return {
        "groups": groups,
        "solutions": solutions,
        "access_model": {
            "entitlement": "platform_subscription_or_superadmin_grant",
            "organization_activation": "organization_admin_configuration",
            "user_permission": "membership_role_and_individual_override",
            "module_activation_grants_user_access": False,
        },
    }


@router.get("/modules")
def list_organization_modules(membership=Depends(active_membership), db: Session = Depends(get_db)):
    _require_org_admin(membership)
    subscription, plan = _active_subscription(db, membership.organization_id)
    entitled = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, membership.organization_id, module)
    }
    enabled = _organization_module_activation(db, membership.organization_id, entitled)
    return {
        "subscription_status": subscription.status if subscription else "no_active_subscription",
        "plan_code": plan.code if plan else None,
        "entitled_modules": sorted(entitled),
        "enabled_modules": sorted(enabled),
        "available_to_activate": sorted(entitled - enabled),
        "not_entitled": sorted(set(ALL_TENANT_MODULES) - entitled),
    }


@router.put("/modules")
def replace_organization_modules(payload: ModuleActivationIn, membership=Depends(active_membership),
                                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_org_admin(membership)
    normalized = [value.strip().lower() for value in payload.modules]
    if any(not value for value in normalized) or len(normalized) != len(set(normalized)):
        raise HTTPException(422, "Module keys must be non-empty and unique")
    subscription, plan = _active_subscription(db, membership.organization_id)
    entitled = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, membership.organization_id, module)
    }
    requested = set(normalized)
    unsupported = requested - entitled
    if unsupported:
        raise HTTPException(403, f"Modules are not included in the active subscription: {', '.join(sorted(unsupported))}")
    missing_dependencies = missing_module_dependencies(requested)
    if missing_dependencies:
        raise HTTPException(422, f"Enable required shared modules first: {', '.join(sorted(missing_dependencies))}")
    # Serialize first-write and update operations per organization.
    db.query(Organization).filter_by(id=membership.organization_id).with_for_update().first()
    row = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="customer-admin",
        record_type="module_activation", branch_id=None,
    ).with_for_update().first()
    if row is None:
        row = Record(organization_id=membership.organization_id, module_key="customer-admin",
                     record_type="module_activation", branch_id=None, created_by=user.id,
                     data={"enabled_modules": sorted(requested), "updated_by_user_id": user.id,
                           "updated_at": datetime.now(timezone.utc).isoformat()})
        db.add(row)
    else:
        row.data = {"enabled_modules": sorted(requested), "updated_by_user_id": user.id,
                    "updated_at": datetime.now(timezone.utc).isoformat()}
    db.flush()
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
                      action="workspace.organization_modules_updated", resource_type="module_activation",
                      resource_id=str(row.id or "new"), detail=f"enabled={','.join(sorted(requested))}"))
    db.commit()
    return {"enabled_modules": sorted(requested), "entitled_modules": sorted(entitled), "updated": True}


@router.get("/access")
def workspace_access(
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    role = (membership.role or "").lower()
    subscription, plan = _active_subscription(db, membership.organization_id)
    entitlements = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, membership.organization_id, module)
    }
    enabled_modules = _organization_module_activation(db, membership.organization_id, entitlements)
    allowed_modules = {
        module for module in ALL_TENANT_MODULES
        if module in enabled_modules and has_effective_permission(db, membership, module, "read")
    }
    allowed_modules.update(_role_administration_modules(role))
    allowed = sorted(allowed_modules | {"support"})
    if role == "school_student":
        allowed = sorted(allowed_modules)

    if user.platform_role in PLATFORM_ROLES:
        allowed = sorted(set(allowed) | {"platform-admin"})

    branch_ids = branch_scope_ids(membership, include_selected=False)
    branch_query = db.query(Branch).filter_by(
        organization_id=membership.organization_id, is_active=True
    )
    if role == "school_student":
        branch_ids = []
        branch_query = branch_query.filter(False)
    elif branch_ids is not None:
        branch_query = branch_query.filter(Branch.id.in_(branch_ids)) if branch_ids else branch_query.filter(False)
    branches = branch_query.order_by(Branch.name).all()

    product_profile_row = db.query(TenantProductProfile).filter_by(
        organization_id=membership.organization_id
    ).first()
    product_profile_payload = None
    if product_profile_row is not None:
        nav_payload = build_client_product_profile_payload(
            product_key=product_profile_row.product_key,
            institution_type=product_profile_row.institution_type,
            custom_institution_type_name=product_profile_row.custom_institution_type_name,
            enabled_edu_modules=list(product_profile_row.enabled_education_modules or []),
            user_role=role,
            effective_runtime_modules=set(allowed),
        )
        product_profile_payload = {
            **nav_payload,
            "custom_institution_type_name": product_profile_row.custom_institution_type_name,
            "legal_name": product_profile_row.legal_name,
            "display_name": product_profile_row.display_name,
            "registration_number": product_profile_row.registration_number,
            "county_region": product_profile_row.county_region,
            "contact_email": product_profile_row.contact_email,
            "contact_phone": product_profile_row.contact_phone,
            "website_url": product_profile_row.website_url,
            "logo_url": product_profile_row.logo_url,
            "primary_color": product_profile_row.primary_color,
            "secondary_color": product_profile_row.secondary_color,
            "default_language": product_profile_row.default_language,
            "academic_year_label": product_profile_row.academic_year_label,
            "grading_system": product_profile_row.grading_system,
            "academic_structure_config": product_profile_row.academic_structure_config or {},
            "package_code": product_profile_row.package_code,
            "package_limits": product_profile_row.package_limits or {},
            "status": product_profile_row.status,
            "provisioned_at": product_profile_row.provisioned_at.isoformat() if product_profile_row.provisioned_at else None,
        }

    return {
        "organization_id": membership.organization_id,
        "membership_id": membership.id,
        "role": role,
        "platform_role": user.platform_role,
        "subscription": {
            "status": subscription.status if subscription else "no_active_subscription",
            "plan_code": plan.code if plan else None,
            "ends_at": subscription.ends_at.isoformat() if subscription and subscription.ends_at else None,
        },
        "modules": allowed,
        "module_count": len(allowed),
        "branch_scope": "*" if branch_ids is None and role != "school_student" else (branch_ids or []),
        "branches": [{"id": item.id, "code": item.code, "name": item.name} for item in branches],
        "actions": sorted(ROLE_PERMISSIONS.get(role, set())),
        "workflow_actions": sorted(action for action in ("read", "create", "update", "manage") if "workflows" in allowed and has_effective_permission(db, membership, "workflows", action)),
        "product_profile": product_profile_payload,
        "policy": "subscription_entitlements_intersected_with_org_module_activation_role_and_member_permissions",
    }
