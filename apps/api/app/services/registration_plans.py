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
