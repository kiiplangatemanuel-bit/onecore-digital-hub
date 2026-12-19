"""Canonical nine-category OneCore BOS catalogue.

The category is the customer-facing solution boundary. Legacy platform modules
remain internal capabilities and are exposed only as configured capabilities
inside their owning solution; they are not independent products here.
"""
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.platform_catalog_models import PlatformModule, PlatformProduct
from app.core.platform_solution_models import PlatformSolutionCategory, PlatformSolutionCategoryPrice

router = APIRouter(prefix="/api/v1/catalog", tags=["OneCore BOS solution catalogue"])

SOLUTION_CATEGORIES = (
    {
        "key": "finance-accounting",
        "name": "Finance & Accounting",
        "description": "Manage the organisation's complete financial position and accounting lifecycle.",
        "workflow": "Invoice → receivable → payment → accounting posting → bank reconciliation → financial reporting",
        "legacy_module_keys": ("finance", "billing"),
        "capability_module_keys": ("finance", "billing", "accounting", "invoice", "payment", "payments", "subscription", "subscriptions", "budget", "budgets", "journal", "journals", "reconciliation", "fixed-assets", "tax"),
        "shared_engines": ("organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "reporting", "integrations"),
    },
    {
        "key": "people-workforce",
        "name": "People & Workforce",
        "description": "Manage employee records, attendance, leave, payroll and the employee lifecycle.",
        "workflow": "Employee onboarding → attendance and leave → payroll → approval → payslip → payment batch → finance journal",
        "legacy_module_keys": ("hr",),
        "capability_module_keys": ("hr", "humanresource", "payroll", "attendance", "leave", "employees", "workforce"),
        "shared_engines": ("organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance"),
    },
    {
        "key": "inventory-supply-chain",
        "name": "Inventory & Supply Chain",
        "description": "Connect procurement, suppliers, receiving, warehouses, stock control and supplier liabilities.",
        "workflow": "Requisition → approval → purchase order → goods receipt → stock update → invoice matching → accounts payable",
        "legacy_module_keys": ("inventory", "procurement"),
        "capability_module_keys": ("inventory", "procurement", "supplier", "warehouse", "stock", "purchasing"),
        "shared_engines": ("organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance", "reporting"),
    },
    {
        "key": "sales-customer-operations",
        "name": "Sales & Customer Operations",
        "description": "Connect customer relationships, orders, point of sale, collections, returns and service delivery.",
        "workflow": "Customer order → stock and price validation → sale → provider-confirmed payment → inventory and finance updates",
        "legacy_module_keys": ("crm", "pos"),
        "capability_module_keys": ("crm", "pos", "customer", "customeradministration", "sales", "orders", "returns", "loyalty"),
        "shared_engines": ("organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance", "integrations"),
    },
    {
        "key": "education-management",
        "name": "Education Management",
        "description": "Connect admissions, student records, academic delivery, fees and school operations.",
        "workflow": "Application → admission → student and class records → academic activity → fee invoice → collection → reconciliation",
        "legacy_module_keys": ("school",),
        "capability_module_keys": ("school", "education", "student", "students", "academics"),
        "shared_engines": ("organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance", "reporting"),
    },
    {
        "key": "healthcare-management",
        "name": "Healthcare Management",
        "description": "Connect patient administration, clinical encounters, pharmacy, laboratory and healthcare billing.",
        "workflow": "Patient registration → clinical encounter → pharmacy or laboratory service → billing → payment or claim → reconciliation",
        "legacy_module_keys": ("hospital", "pharmacy", "laboratory"),
        "capability_module_keys": ("hospital", "healthcare", "pharmacy", "laboratory", "lab", "patient", "clinical"),
        "shared_engines": ("organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance", "reporting"),
    },
    {
        "key": "hospitality-property",
        "name": "Hospitality & Property",
        "description": "Connect hotel, restaurant, guest, tenancy, property, maintenance and settlement operations.",
        "workflow": "Booking or lease → allocation → services and charges → invoice → payment → finance and reconciliation",
        "legacy_module_keys": ("hotel", "restaurant", "property"),
        "capability_module_keys": ("hotel", "restaurant", "property", "hospitality", "booking", "tenancy"),
        "shared_engines": ("organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance", "integrations"),
    },
    {
        "key": "financial-institutions",
        "name": "Financial Institutions",
        "description": "Connect SACCO membership, savings, shares, credit, disbursement, repayments and accounting.",
        "workflow": "Member registration → savings and shares → credit assessment → loan approval → disbursement → repayment → ledger",
        "legacy_module_keys": ("sacco",),
        "capability_module_keys": ("sacco", "member", "membership", "savings", "loans", "shares"),
        "shared_engines": ("organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance", "reporting"),
    },
    {
        "key": "platform-intelligence",
        "name": "Platform & Intelligence",
        "description": "Provide governed platform intelligence, AI, developer services, automation and cross-solution reporting.",
        "workflow": "Authorised request → policy and entitlement checks → approval where required → API-mediated execution → audit and reporting",
        "legacy_module_keys": ("developer", "documents", "reports", "workflows"),
        "capability_module_keys": ("ai", "developer", "documents", "document", "reports", "workflows", "customer-admin", "integration", "integrations", "automation", "analytics"),
        "shared_engines": ("organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "reporting", "integrations"),
    },
)


def _module_pricing_ready(module: PlatformModule) -> bool:
    metadata = module.metadata_json if isinstance(module.metadata_json, dict) else {}
    pricing = metadata.get("registration_pricing") if isinstance(metadata.get("registration_pricing"), dict) else {}
    try:
        monthly = Decimal(str(pricing.get("monthly_amount", "")))
        annual = Decimal(str(pricing.get("annual_amount", "")))
        return bool(
            pricing.get("enabled") is True and str(pricing.get("currency", "KES")).upper() == "KES"
            and monthly.is_finite() and annual.is_finite() and monthly > 0 and annual > 0
            and monthly == monthly.quantize(Decimal("1")) and annual == annual.quantize(Decimal("1"))
        )
    except Exception:
        return False


def list_solution_categories(db: Session):
    """Return nine integrated categories with core-capability and pricing readiness."""
    now = datetime.now(timezone.utc)
    price_rows = db.query(PlatformSolutionCategory.category_key, PlatformSolutionCategoryPrice).join(
        PlatformSolutionCategoryPrice,
        PlatformSolutionCategoryPrice.category_id == PlatformSolutionCategory.id,
    ).filter(
        PlatformSolutionCategoryPrice.approval_status == "approved",
        PlatformSolutionCategoryPrice.effective_from <= now,
        or_(PlatformSolutionCategoryPrice.effective_to.is_(None), PlatformSolutionCategoryPrice.effective_to > now),
    ).all()
    category_prices = {}
    for category_key, price in price_rows:
        try:
            monthly = Decimal(str(price.monthly_amount))
            annual = Decimal(str(price.annual_amount))
            if (str(price.currency).upper() == "KES" and monthly.is_finite() and annual.is_finite()
                    and monthly > 0 and annual > 0
                    and monthly == monthly.quantize(Decimal("1"))
                    and annual == annual.quantize(Decimal("1"))):
                category_prices[category_key] = {
                    "monthly_amount": str(monthly), "annual_amount": str(annual), "currency": "KES",
                }
        except Exception:
            continue
    rows = (
        db.query(PlatformModule, PlatformProduct)
        .join(PlatformProduct, PlatformProduct.id == PlatformModule.product_id)
        .filter(PlatformModule.status == "active", PlatformProduct.status == "active")
        .order_by(PlatformModule.name)
        .all()
    )
    by_key = {}
    for module, product in rows:
        by_key.setdefault(module.module_key, []).append({
            "key": module.module_key,
            "name": module.name,
            "description": (module.description or "")[:500],
            "version": module.version,
            "catalogue_product": product.product_key,
            "pricing_ready": _module_pricing_ready(module),
        })

    result = []
    for category in SOLUTION_CATEGORIES:
        configured = []
        for key in category["capability_module_keys"]:
            configured.extend(by_key.get(key, []))
        required = set(category["legacy_module_keys"])
        configured_core = {item["key"] for item in configured} & required
        missing_required = sorted(required - configured_core)
        category_price = category_prices.get(category["key"])
        missing_pricing = [] if category_price else sorted(
            item["key"] for item in configured if not item["pricing_ready"]
        )
        result.append({
            "key": category["key"],
            "name": category["name"],
            "description": category["description"],
            "workflow": category["workflow"],
            "shared_engines": list(category["shared_engines"]),
            "configured_capabilities": configured,
            "availability": "configured" if configured else "not_configured",
            "publication_readiness": "ready" if not missing_required and not missing_pricing else "blocked",
            "missing_required_capabilities": missing_required,
            "pricing_readiness": "ready" if category_price or not missing_pricing else "blocked",
            "missing_pricing_capabilities": missing_pricing,
            "category_price": category_price,
        })
    custom_categories = db.query(PlatformSolutionCategory).filter(
        PlatformSolutionCategory.is_custom.is_(True),
        PlatformSolutionCategory.status != "deprecated",
    ).order_by(PlatformSolutionCategory.sort_order, PlatformSolutionCategory.name).all()
    for category in custom_categories:
        custom_modules = (
            db.query(PlatformModule, PlatformProduct)
            .join(PlatformProduct, PlatformProduct.id == PlatformModule.product_id)
            .filter(
                PlatformProduct.category == category.category_key,
                PlatformModule.status == "active",
                PlatformProduct.status == "active",
            ).order_by(PlatformModule.name).all()
        )
        capabilities = [{
            "key": module.module_key, "name": module.name,
            "description": (module.description or "")[:500],
            "version": module.version, "catalogue_product": product.product_key,
            "pricing_ready": _module_pricing_ready(module),
        } for module, product in custom_modules]
        result.append({
            "key": category.category_key, "name": category.name,
            "description": category.description or "", "workflow": category.workflow or "",
            "shared_engines": category.shared_engines or [],
            "configured_capabilities": capabilities,
            "availability": "configured" if capabilities else "not_configured",
            "publication_readiness": "ready" if category.status == "active" else "blocked",
            "missing_required_capabilities": [],
            "pricing_readiness": "blocked", "missing_pricing_capabilities": [],
            "category_price": None, "is_custom": True,
        })
    return result


@router.get("/solutions")
def get_solution_categories(db: Session = Depends(get_db)):
    """Public, non-sensitive BOS category catalogue; never returns tenant entitlements."""
    return list_solution_categories(db)
