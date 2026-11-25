"""Explicit source-record adapters for automatic Document Centre generation.

Adapters accept only existing tenant Record events from known OneCore domains.
Direct SQLAlchemy aggregate adapters are registered separately when their source
models expose a safe, permission-aware document projection.
"""
from __future__ import annotations

CATEGORY_SOURCES = {
    "finance_accounting": {
        "label": "Finance & Accounting",
        "modules": {"finance", "accounting", "billing", "payments", "procurement", "accounting_completion"},
        "types": {"invoice", "receipt", "credit_note", "payment_voucher", "purchase_order",
                  "supplier_invoice", "journal", "payment", "refund", "bank_statement"},
        "prefixes": ("invoice.", "receipt.", "payment.", "journal.", "procurement.", "billing."),
    },
    "people_workforce": {
        "label": "People & Workforce",
        "modules": {"hr", "hr_payroll", "workforce"},
        "types": {"employee", "employee_profile", "onboarding", "attendance", "leave",
                  "payslip", "payroll_run", "employment_contract", "disciplinary_case"},
        "prefixes": ("employee.", "onboarding.", "attendance.", "leave.", "payroll.", "payslip."),
    },
    "inventory_supply_chain": {
        "label": "Inventory & Supply Chain",
        "modules": {"inventory", "inventory_operations", "procurement"},
        "types": {"stocktake", "transfer", "reservation", "batch", "goods_receipt",
                  "replenishment", "purchase_order", "supplier"},
        "prefixes": ("inventory.", "stock.", "transfer.", "reservation.", "procurement.", "goods_receipt."),
    },
    "sales_customer_operations": {
        "label": "Sales & Customer Operations",
        "modules": {"sales", "pos", "industry_operations"},
        "types": {"sale", "pos_sale", "customer_order", "quotation", "sales_order"},
        "prefixes": ("sales.", "pos.", "customer.", "restaurant.orders", "restaurant.kitchen_tickets"),
    },
    "education_management": {
        "label": "Education Management",
        "modules": {"school", "school_advanced", "education"},
        "types": {"enrolment", "report_card", "assessment", "exam", "transcript",
                  "admissions_application", "fees_payment"},
        "prefixes": ("school.", "admissions.", "fees.", "report_card.", "assessment.", "exam."),
    },
    "healthcare_management": {
        "label": "Healthcare Management",
        "modules": {"healthcare", "healthcare_hospital", "pharmacy", "laboratory"},
        "types": {"patient", "admission", "care_plan", "clinical_note", "lab_result",
                  "prescription", "dispense", "insurance_claim", "clinical_document"},
        "prefixes": ("patient.", "admission.", "clinical.", "laboratory.", "pharmacy.", "insurance."),
        "restricted": True,
    },
    "hospitality_property": {
        "label": "Hospitality & Property",
        "modules": {"industry_operations", "property_management", "hotel", "hospitality"},
        "types": {"property", "lease", "tenant", "booking", "reservation", "guest",
                  "maintenance_order", "room"},
        "prefixes": ("hotel.", "property.", "hospitality.", "restaurant.booking",
                     "restaurant.reservations", "services."),
    },
    "financial_institutions": {
        "label": "Financial Institutions",
        "modules": {"sacco", "sacco_loans", "finance_sacco", "microfinance"},
        "types": {"member", "loan", "loan_application", "savings", "dividend",
                  "member_transaction", "guarantor"},
        "prefixes": ("sacco.", "loan.", "member.", "savings.", "dividend.", "guarantor."),
    },
    "platform_intelligence": {
        "label": "Platform & Intelligence",
        "modules": {"customer-admin", "onecore_ai", "workflow_engine", "platform"},
        "types": {"company_verification", "organization_setup", "ai_usage", "workflow.instance",
                  "api_credential", "integration", "incident", "platform_report"},
        "prefixes": ("platform.", "ai.", "workflow.", "integration.", "security.", "incident."),
    },
}

HEALTHCARE_DOCUMENT_ROLES = {
    "org_admin", "healthcare_admin", "hospital_admin", "medical_records_officer",
    "doctor", "nurse", "pharmacist", "lab_technician", "clinical_officer",
}


def source_is_allowed(category: str, module_key: str, record_type: str) -> bool:
    config = CATEGORY_SOURCES.get(category)
    if not config or module_key not in config["modules"]:
        return False
    return record_type in config["types"] or any(
        record_type.startswith(prefix) for prefix in config["prefixes"]
    )


def nested_value(data: dict, path: str):
    value = data
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    if isinstance(value, (dict, list, tuple, set)):
        return None
    return value
