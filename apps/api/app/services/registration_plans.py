"""Authoritative package composition and pricing for the nine integrated BOS solutions."""
from decimal import Decimal, ROUND_HALF_UP

DEFAULT_MODULE_PRICES = {
    "dashboard": 500, "reports": 500, "crm": 800, "customeradministration": 500, "customer": 800,
    "billing": 800, "subscription": 700, "invoice": 600, "payment": 1000,
    "finance": 1500, "accounting": 1500, "hr": 1000, "humanresource": 1000,
    "payroll": 1500, "inventory": 1000, "procurement": 1000, "pos": 1000,
    "school": 1500, "hospital": 2500, "pharmacy": 1500, "laboratory": 1500,
    "sacco": 2000, "property": 1200, "hotel": 1500, "restaurant": 1000,
    "service": 800, "document": 500, "file": 500, "developer": 1500,
    "integration": 1500,
}

# Internal legacy module keys are grouped under customer-facing solution categories.
CATEGORY_MODULES = {
    "finance-accounting": {"finance", "billing", "accounting", "invoice", "payment", "payments", "subscription", "subscriptions", "budget", "budgets", "journal", "journals", "reconciliation", "fixed-assets", "tax"},
    "people-workforce": {"hr", "humanresource", "payroll", "attendance", "leave", "employees", "workforce"},
    "inventory-supply-chain": {"inventory", "procurement", "supplier", "warehouse", "stock", "purchasing"},
    "sales-customer-operations": {"crm", "pos", "customer", "customeradministration", "sales", "orders", "returns", "loyalty"},
    "education-management": {"school", "education", "student", "students", "academics"},
    "healthcare-management": {"hospital", "healthcare", "pharmacy", "laboratory", "lab", "patient", "clinical"},
    "hospitality-property": {"property", "hotel", "restaurant", "hospitality", "booking", "tenancy"},
    "financial-institutions": {"sacco", "member", "membership", "savings", "loans", "shares"},
    "platform-intelligence": {"ai", "developer", "documents", "document", "reports", "workflows", "integration", "integrations", "automation", "analytics"},
}
CATEGORY_NAMES = {
    "finance-accounting": "Finance & Accounting",
    "people-workforce": "People & Workforce",
    "inventory-supply-chain": "Inventory & Supply Chain",
    "sales-customer-operations": "Sales & Customer Operations",
    "education-management": "Education Management",
    "healthcare-management": "Healthcare Management",
    "hospitality-property": "Hospitality & Property",
    "financial-institutions": "Financial Institutions",
    "platform-intelligence": "Platform & Intelligence",
}
# Starter is a fixed read-only package, not an arbitrary subset of capabilities.
STARTER_CATEGORIES = ("finance-accounting", "sales-customer-operations")


def _text(module):
    return (str(module.module_key) + " " + str(module.name)).lower().replace("-", "").replace("_", "").replace(" ", "")


def _price(module, pricing, interval):
    key = _text(module)
    amount = pricing.get("annual_amount" if interval == "annual" else "monthly_amount")
    if amount not in (None, ""):
        return Decimal(str(amount))
    for term, value in DEFAULT_MODULE_PRICES.items():
        if term in key:
            monthly = Decimal(value)
            return monthly * (10 if interval == "annual" else 1)
    return None


def _category_for(module):
    key = str(module.module_key).lower().replace("_", "-")
    name = str(module.name).lower().replace("_", "-")
    for category, terms in CATEGORY_MODULES.items():
        if key in terms or any(term in key or term in name for term in terms):
            return category
    return None


def build_registration_plans(eligible, selected_categories=None):
    """Build Starter, Custom and Enterprise packages from active priced capabilities.

    Starter has a fixed category set. Custom includes only explicitly selected
    integrated categories. Enterprise composes all configured categories.
    Module dependencies are closed transitively and validated before pricing.
    """
    rows = list(eligible)
    while True:
        available = {row[0].module_key for row in rows}
        valid = [row for row in rows if set(row[0].dependencies or []).issubset(available)]
        if len(valid) == len(rows):
            break
        rows = valid

    by_key = {row[0].module_key: row for row in rows}
    by_category = {key: [] for key in CATEGORY_NAMES}
    for row in rows:
        category = _category_for(row[0])
        if category:
            by_category[category].append(row)

    def close(selected):
        chosen = {row[0].module_key: row for row in selected}
        pending = list(chosen)
        while pending:
            key = pending.pop()
            row = by_key.get(key)
            if not row:
                continue
            for dependency in row[0].dependencies or []:
                if dependency not in by_key:
                    raise ValueError(f"Missing required capability: {dependency}")
                if dependency not in chosen:
                    chosen[dependency] = by_key[dependency]
                    pending.append(dependency)
        return list(chosen.values())

    def pack(code, name, description, category_keys, discount=Decimal("0")):
        selected = close([row for category in category_keys for row in by_category.get(category, [])])
        modules, total_monthly, total_annual = [], Decimal("0"), Decimal("0")
        for module, product, _monthly, _annual, _deps in selected:
            metadata = module.metadata_json if isinstance(module.metadata_json, dict) else {}
            pricing = metadata.get("registration_pricing") if isinstance(metadata.get("registration_pricing"), dict) else {}
            monthly, annual = _price(module, pricing, "monthly"), _price(module, pricing, "annual")
            if monthly is None or annual is None or monthly <= 0 or annual <= 0:
                continue
            total_monthly += monthly
            total_annual += annual
            modules.append({
                "module_key": module.module_key, "name": module.name,
                "description": module.description or "", "product_key": product.product_key,
                "product_name": product.name, "monthly_amount": str(monthly),
                "annual_amount": str(annual), "currency": str(pricing.get("currency") or "KES").upper(),
                "solution_category": _category_for(module),
            })
        if not modules:
            return None
        factor = Decimal("1") - discount
        monthly = (total_monthly * factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        annual = (total_annual * factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        configured_categories = [key for key in category_keys if by_category.get(key)]
        return {
            "code": code, "name": name, "description": description,
            "discount_percent": int(discount * 100), "modules": modules,
            "module_keys": [item["module_key"] for item in modules],
            "solution_categories": configured_categories,
            "category_names": [CATEGORY_NAMES[key] for key in configured_categories],
            "monthly_amount": str(monthly), "annual_amount": str(annual), "currency": "KES",
        }

    all_categories = tuple(CATEGORY_NAMES)
    custom_keys = tuple(dict.fromkeys(selected_categories or ()))
    plans = [
        pack("starter", "Starter", "A fixed entry package with integrated finance and sales essentials.", STARTER_CATEGORIES),
        pack("custom", "Custom", "Select the integrated solution categories your organisation needs.", custom_keys),
        pack("enterprise", "Enterprise", "The complete configured OneCore solution portfolio.", all_categories, Decimal("0.10")),
    ]
    return [plan for plan in plans if plan]
