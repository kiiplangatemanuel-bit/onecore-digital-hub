"""Canonical OneCore tenant module catalogue.

This registry defines stable module keys and presentation/grouping metadata.
It does not grant entitlement or user permissions. Platform entitlements,
organization activation, and membership permissions remain independent gates.
"""

MODULE_GROUPS = (
    {"key": "business_core", "name": "Business Core", "description": "Shared business operations used across industries", "order": 10},
    {"key": "people", "name": "People & Administration", "description": "People, customer and organization operations", "order": 20},
    {"key": "operations", "name": "Operations & Supply Chain", "description": "Inventory, procurement and operational workflows", "order": 30},
    {"key": "industry", "name": "Industry Solutions", "description": "Specialist modules for specific industries", "order": 40},
    {"key": "shared_services", "name": "Shared Enterprise Services", "description": "Documents, reporting, integrations and automation", "order": 50},
)

MODULE_CATALOG = (
    # Business core
    {"key": "finance", "name": "Finance & Accounting", "group": "business_core", "description": "General ledger, journals, budgets, receivables, payables and reconciliation", "order": 10, "dependencies": []},
    {"key": "billing", "name": "Billing & Payments", "group": "business_core", "description": "Invoices, collections, payment processing and refunds", "order": 20, "dependencies": []},
    {"key": "crm", "name": "Customer Relationship Management", "group": "business_core", "description": "Customer records, leads, opportunities and customer engagement", "order": 30, "dependencies": []},
    {"key": "pos", "name": "Point of Sale", "group": "business_core", "description": "Checkout, receipts, returns, tills and sales reconciliation", "order": 40, "dependencies": ["billing", "inventory"]},
    # People and administration
    {"key": "hr", "name": "HR & Payroll", "group": "people", "description": "Employee lifecycle, attendance, leave, payroll and payslips", "order": 10, "dependencies": ["finance"]},
    {"key": "customer-admin", "name": "Organization Administration", "group": "people", "description": "Organization profile, branches, users, roles and module configuration", "order": 20, "dependencies": []},
    {"key": "developer", "name": "Developer Console", "group": "people", "description": "Developer access, API credentials, webhooks and integrations", "order": 30, "dependencies": []},
    # Operations
    {"key": "inventory", "name": "Inventory & Warehouse", "group": "operations", "description": "Stock, warehouses, transfers, reservations, stocktakes and valuation", "order": 10, "dependencies": []},
    {"key": "procurement", "name": "Procurement & Suppliers", "group": "operations", "description": "Requisitions, RFQs, purchase orders, receiving and supplier matching", "order": 20, "dependencies": ["inventory", "billing"]},
    {"key": "workflows", "name": "Workflow & Approvals", "group": "operations", "description": "Tasks, maker-checker approvals, escalations and workflow automation", "order": 30, "dependencies": []},
    # Industry solutions
    {"key": "school", "name": "Education Management", "group": "industry", "description": "School and higher education admissions, student information, academics, examinations, fees and student services", "order": 10, "dependencies": ["billing", "finance"]},
    {"key": "hospital", "name": "Hospital & Healthcare", "group": "industry", "description": "Patient administration, clinical operations, wards and hospital billing", "order": 20, "dependencies": ["billing", "inventory"]},
    {"key": "pharmacy", "name": "Pharmacy", "group": "industry", "description": "Medicine catalogue, dispensing, batches, expiry and pharmacy sales", "order": 30, "dependencies": ["inventory", "billing"]},
    {"key": "laboratory", "name": "Laboratory", "group": "industry", "description": "Test requests, samples, laboratory processing and results", "order": 40, "dependencies": ["hospital"]},
    {"key": "sacco", "name": "SACCO & Microfinance", "group": "industry", "description": "Members, savings, loans, repayments, guarantors and dividends", "order": 50, "dependencies": ["finance"]},
    {"key": "property", "name": "Property Management", "group": "industry", "description": "Properties, units, tenants, leases, rent and maintenance", "order": 60, "dependencies": ["billing", "finance"]},
    {"key": "hotel", "name": "Hotel Management", "group": "industry", "description": "Reservations, front desk, rooms, housekeeping and guest billing", "order": 70, "dependencies": ["billing", "inventory"]},
    {"key": "restaurant", "name": "Restaurant Management", "group": "industry", "description": "Menus, tables, kitchen orders, recipes and restaurant POS", "order": 80, "dependencies": ["pos", "inventory"]},
    {"key": "industry", "name": "Industry & Manufacturing", "group": "industry", "description": "Production, work orders, materials, quality and costing", "order": 90, "dependencies": ["inventory", "procurement"]},
    # Shared services
    {"key": "documents", "name": "Documents & Files", "group": "shared_services", "description": "Secure documents, file versions, sharing and records", "order": 10, "dependencies": []},
    {"key": "reports", "name": "Reports & Analytics", "group": "shared_services", "description": "Operational reports, dashboards and business intelligence", "order": 20, "dependencies": []},
    {"key": "website", "name": "Website & Digital Presence", "group": "shared_services", "description": "Organization website, domains and public digital presence", "order": 30, "dependencies": []},
)

TENANT_MODULE_KEYS = frozenset(item["key"] for item in MODULE_CATALOG)
MODULE_BY_KEY = {item["key"]: item for item in MODULE_CATALOG}
MODULE_GROUP_BY_KEY = {item["key"]: item for item in MODULE_GROUPS}


def grouped_module_catalog(entitled, enabled, readable, platform_status=None):
    """Build a presentation-safe catalogue without conflating access layers."""
    status_by_key = platform_status or {}
    groups = []
    for group in MODULE_GROUPS:
        modules = []
        for item in MODULE_CATALOG:
            if item["group"] != group["key"]:
                continue
            key = item["key"]
            modules.append({
                **item,
                "platform_status": status_by_key.get(key, "unlisted"),
                "entitled": key in entitled,
                "organization_enabled": key in enabled,
                "user_can_read": key in readable,
                "available": key in entitled and key in enabled and key in readable,
            })
        groups.append({**group, "modules": modules})
    return groups


def missing_module_dependencies(enabled_modules):
    """Return required shared modules omitted from a proposed activation set."""
    requested = set(enabled_modules)
    return sorted({
        dependency
        for module in requested
        if module in MODULE_BY_KEY
        for dependency in MODULE_BY_KEY[module]["dependencies"]
        if dependency not in requested
    })
