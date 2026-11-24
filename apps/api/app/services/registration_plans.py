"""Authoritative registration plan composition and bundle pricing."""
from decimal import Decimal, ROUND_HALF_UP

# Defaults are used only when a module has no explicit Superadmin registration price.
# Existing published module prices always take precedence.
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

STARTER_TERMS = ("dashboard", "report", "crm", "customer", "billing", "invoice")
BUSINESS_TERMS = ("subscription", "payment", "finance", "account", "hr", "human",
                  "payroll", "inventory", "procurement", "pos")
INDUSTRY_TERMS = ("school", "hospital", "pharmacy", "laboratory", "sacco",
                  "property", "hotel", "restaurant", "service")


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


def build_registration_plans(eligible):
    """Build plans only from active, priced modules and include required dependencies."""
    rows = list(eligible)
    while True:
        available_keys = {row[0].module_key for row in rows}
        valid_rows = [row for row in rows if set(row[4]).issubset(available_keys)]
        if len(valid_rows) == len(rows):
            break
        rows = valid_rows
    by_key = {row[0].module_key: row for row in rows}

    def close(keys):
        selected = set(keys)
        changed = True
        while changed:
            changed = False
            for key in tuple(selected):
                row = by_key.get(key)
                if not row:
                    continue
                for dep in row[0].dependencies or []:
                    if dep in by_key and dep not in selected:
                        selected.add(dep)
                        changed = True
        return [row for row in rows if row[0].module_key in selected]

    def matches(terms):
        return [row[0].module_key for row in rows
                if any(term in _text(row[0]) for term in terms)]

    starter_rows = close(matches(STARTER_TERMS))
    business_rows = close(matches((*STARTER_TERMS, *BUSINESS_TERMS)))
    enterprise_rows = close([row[0].module_key for row in rows])

    def pack(code, name, description, selected, discount):
        modules = []
        monthly = Decimal("0")
        annual = Decimal("0")
        for module, product, configured_monthly, configured_annual, _deps in selected:
            metadata = module.metadata_json if isinstance(module.metadata_json, dict) else {}
            pricing = metadata.get("registration_pricing") if isinstance(metadata.get("registration_pricing"), dict) else {}
            m = _price(module, pricing, "monthly")
            a = _price(module, pricing, "annual")
            if m is None or a is None or m <= 0 or a <= 0:
                continue
            monthly += m
            annual += a
            modules.append({"module_key": module.module_key, "name": module.name,
                "description": module.description or "", "product_key": product.product_key,
                "product_name": product.name, "monthly_amount": str(m),
                "annual_amount": str(a), "currency": "KES"})
        if not modules:
            return None
        factor = Decimal("1") - Decimal(str(discount))
        monthly = (monthly * factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        annual = (annual * factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        return {"code": code, "name": name, "description": description,
            "discount_percent": int(discount * 100), "modules": modules,
            "module_keys": [item["module_key"] for item in modules],
            "monthly_amount": str(monthly), "annual_amount": str(annual), "currency": "KES"}

    return [plan for plan in [
        pack("starter", "Starter", "Essential tools to get a small organisation running.", starter_rows, 0),
        pack("business", "Business", "Connected business operations, finance and team management.", business_rows, Decimal("0.10")),
        pack("enterprise", "Enterprise", "The complete OneCore suite, including industry solutions.", enterprise_rows, Decimal("0.15")),
    ] if plan]

# BOS category composition. This is deliberately separate from the legacy
# registration plan helper above so existing clients/tests using "business"
# remain backward compatible during the migration.
BOS_CATEGORIES = {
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
BOS_CATEGORY_NAMES = {
    "finance-accounting": "Finance & Accounting", "people-workforce": "People & Workforce",
    "inventory-supply-chain": "Inventory & Supply Chain", "sales-customer-operations": "Sales & Customer Operations",
    "education-management": "Education Management", "healthcare-management": "Healthcare Management",
    "hospitality-property": "Hospitality & Property", "financial-institutions": "Financial Institutions",
    "platform-intelligence": "Platform & Intelligence",
}
BOS_STARTER_CATEGORIES = ("finance-accounting", "sales-customer-operations")
BOS_REQUIRED_CAPABILITIES = {
    "finance-accounting": {"finance", "billing"},
    "people-workforce": {"hr"},
    "inventory-supply-chain": {"inventory", "procurement"},
    "sales-customer-operations": {"crm", "pos"},
    "education-management": {"school"},
    "healthcare-management": {"hospital", "pharmacy", "laboratory"},
    "hospitality-property": {"hotel", "restaurant", "property"},
    "financial-institutions": {"sacco"},
    "platform-intelligence": {"developer", "documents", "reports", "workflows"},
}


def _normalize_capability_key(value):
    return "".join(character for character in str(value).lower() if character.isalnum())


def bos_category_for_key(module_key, module_name=""):
    """Resolve a capability only by an explicit, exact catalogue key."""
    key = _normalize_capability_key(module_key)
    for category, terms in BOS_CATEGORIES.items():
        if key in {_normalize_capability_key(term) for term in terms}:
            return category
    return None


def _bos_category(module, category_capabilities=None):
    mapping = category_capabilities if isinstance(category_capabilities, dict) else BOS_CATEGORIES
    key = _normalize_capability_key(module.module_key)
    for category, terms in mapping.items():
        if key in {_normalize_capability_key(term) for term in terms}:
            return category
    return None


def _bos_explicit_price(pricing, interval):
    """Use only an explicit Superadmin price; never legacy heuristic defaults for BOS."""
    if not isinstance(pricing, dict) or pricing.get("enabled") is not True:
        return None
    if str(pricing.get("currency", "KES")).upper() != "KES":
        return None
    value = pricing.get("annual_amount" if interval == "annual" else "monthly_amount")
    if value in (None, ""):
        return None
    try:
        amount = Decimal(str(value))
        if (not amount.is_finite() or amount <= 0
                or amount != amount.quantize(Decimal("1"))):
            return None
        return amount
    except Exception:
        return None


def build_bos_packages(eligible, selected_categories=None, category_pricing=None, category_settings=None, category_capabilities=None, category_names=None, starter_categories=None, enterprise_categories=None, enterprise_discount_percent=10, category_required_capabilities=None):
    """Compose only complete, fully priced Starter, Custom and Enterprise packages."""
    rows = list(eligible)
    by_key = {row[0].module_key: row for row in rows}
    uses_default_capabilities = not isinstance(category_capabilities, dict)
    enterprise_discount = Decimal(str(enterprise_discount_percent))
    if not enterprise_discount.is_finite() or enterprise_discount < 0 or enterprise_discount >= 100:
        raise ValueError("Enterprise discount must be a finite percentage from 0 up to, but not including, 100")
    category_capabilities = category_capabilities if isinstance(category_capabilities, dict) else BOS_CATEGORIES
    required_capabilities = category_required_capabilities if isinstance(category_required_capabilities, dict) else (BOS_REQUIRED_CAPABILITIES if uses_default_capabilities else category_capabilities)
    category_names = category_names if isinstance(category_names, dict) else BOS_CATEGORY_NAMES
    starter_categories = tuple(starter_categories if starter_categories is not None else BOS_STARTER_CATEGORIES)
    enterprise_categories = tuple(enterprise_categories if enterprise_categories is not None else category_capabilities.keys())
    by_category = {key: [] for key in category_capabilities}
    def category_for(module):
        return _bos_category(module, category_capabilities)
    for row in rows:
        category = category_for(row[0])
        if category:
            by_category[category].append(row)

    def close(selected):
        chosen = {row[0].module_key: row for row in selected}
        pending = list(chosen)
        while pending:
            row = by_key.get(pending.pop())
            if not row:
                continue
            for dep in row[0].dependencies or []:
                if dep not in by_key:
                    raise ValueError(f"Missing required capability: {dep}")
                if dep not in chosen:
                    chosen[dep] = by_key[dep]
                    pending.append(dep)
        return list(chosen.values())

    category_pricing = category_pricing if isinstance(category_pricing, dict) else {}
    category_settings = category_settings if isinstance(category_settings, dict) else {}

    def setting(category):
        value = category_settings.get(category)
        return value if isinstance(value, dict) else {}

    enabled_categories = tuple(key for key in category_capabilities if setting(key).get("enabled", True) is not False)
    starter_category_keys = tuple(key for key in starter_categories
                                if key in enabled_categories and setting(key).get("starter_included", True) is not False)
    enterprise_category_keys = tuple(key for key in enterprise_categories if key in enabled_categories
                                   and setting(key).get("enterprise_included", True) is not False)

    def pack(code, name, description, category_keys, discount=Decimal("0")):
        # A package cannot silently omit the core capability that makes a
        # solution category a complete integrated business system.
        for category in category_keys:
            required = set(required_capabilities.get(category, ()))
            available = {row[0].module_key for row in by_category.get(category, [])}
            if required - available:
                return None
        selected = close([row for category in category_keys for row in by_category.get(category, [])])
        modules, monthly_total, annual_total = [], Decimal("0"), Decimal("0")
        overridden_categories = {category for category in category_keys if by_category.get(category) and isinstance(category_pricing.get(category), dict) and category_pricing[category].get("enabled") is True}
        for module, product, _m, _a, _deps in selected:
            metadata = module.metadata_json if isinstance(module.metadata_json, dict) else {}
            pricing = metadata.get("registration_pricing") if isinstance(metadata.get("registration_pricing"), dict) else {}
            monthly, annual = _bos_explicit_price(pricing, "monthly"), _bos_explicit_price(pricing, "annual")
            module_category = category_for(module)
            category_priced = module_category in overridden_categories
            if category_priced:
                # A category price covers every active capability in that integrated
                # solution. Do not silently drop unpriced capabilities from the package.
                module_monthly = module_annual = None
            else:
                if monthly is None or annual is None or monthly <= 0 or annual <= 0:
                    # Fail closed: an incomplete package must not be sold at an
                    # under-calculated price. Superadmin must finish its pricing.
                    return None
                monthly_total += monthly
                annual_total += annual
                module_monthly, module_annual = str(monthly), str(annual)
            modules.append({"module_key": module.module_key, "name": module.name,
                "description": module.description or "", "product_key": product.product_key,
                "product_name": product.name, "monthly_amount": module_monthly,
                "annual_amount": module_annual, "currency": "KES" if category_priced else str(pricing.get("currency") or "KES"),
                "pricing_source": "solution_category" if category_priced else "capability",
                "solution_category": module_category})
        if not modules:
            return None
        for category in overridden_categories:
            configured = category_pricing[category]
            try:
                category_monthly = Decimal(str(configured.get("monthly_amount")))
                category_annual = Decimal(str(configured.get("annual_amount")))
            except Exception as exc:
                raise ValueError("Invalid category pricing for " + category) from exc
            if (not category_monthly.is_finite() or not category_annual.is_finite()
                    or category_monthly <= 0 or category_annual <= 0
                    or category_monthly != category_monthly.quantize(Decimal("1"))
                    or category_annual != category_annual.quantize(Decimal("1"))
                    or str(configured.get("currency", "KES")).upper() != "KES"):
                raise ValueError("Category pricing for " + category + " must use positive whole KES amounts")
            monthly_total += category_monthly
            annual_total += category_annual
        factor = Decimal("1") - discount
        categories = [key for key in category_keys if by_category.get(key)]
        return {"code": code, "name": name, "description": description,
            "discount_percent": int(discount * 100), "modules": modules,
            "module_keys": [item["module_key"] for item in modules],
            "solution_categories": categories,
            "category_names": [category_names[key] for key in categories],
            "monthly_amount": str((monthly_total * factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
            "annual_amount": str((annual_total * factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
            "currency": "KES"}

    custom_categories = tuple(dict.fromkeys(selected_categories or ()))
    unknown = set(custom_categories) - set(category_capabilities)
    if unknown:
        raise ValueError("Unknown solution category: " + ", ".join(sorted(unknown)))
    disabled = set(custom_categories) - set(enabled_categories)
    if disabled:
        raise ValueError("These solution categories are not currently available: " + ", ".join(sorted(disabled)))
    return [item for item in (
        pack("starter", "Starter", "A fixed entry package with integrated finance and sales essentials.", starter_category_keys),
        pack("custom", "Custom", "Select the integrated solution categories your organisation needs.", custom_categories),
        pack("enterprise", "Enterprise", "The complete configured OneCore solution portfolio.", enterprise_category_keys, enterprise_discount / Decimal("100")),
    ) if item]
