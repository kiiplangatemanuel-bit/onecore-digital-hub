"""Canonical nine-category OneCore BOS catalogue.

The category is the customer-facing solution boundary. Legacy platform modules
remain internal capabilities and are exposed only as configured capabilities
inside their owning solution; they are not independent products here.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.platform_catalog_models import PlatformModule, PlatformProduct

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


def list_solution_categories(db: Session):
    """Return all nine stable categories and their currently configured capabilities."""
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
        })

    result = []
    for category in SOLUTION_CATEGORIES:
        configured = []
        for key in category["capability_module_keys"]:
            configured.extend(by_key.get(key, []))
        required = set(category["legacy_module_keys"])
        configured_core = {item["key"] for item in configured} & required
        missing_required = sorted(required - configured_core)
        result.append({
            "key": category["key"],
            "name": category["name"],
            "description": category["description"],
            "workflow": category["workflow"],
            "shared_engines": list(category["shared_engines"]),
            "configured_capabilities": configured,
            "availability": "configured" if configured else "not_configured",
            "publication_readiness": "ready" if not missing_required else "blocked",
            "missing_required_capabilities": missing_required,
        })
    return result


@router.get("/solutions")
def get_solution_categories(db: Session = Depends(get_db)):
    """Public, non-sensitive BOS category catalogue; never returns tenant entitlements."""
    return list_solution_categories(db)
