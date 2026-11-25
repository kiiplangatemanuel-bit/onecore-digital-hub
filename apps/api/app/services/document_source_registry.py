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
        "types": {"enrolment", "report_card", "assessment", "exam", "transcript", "attendance",
                  "admissions_application", "fees_payment"},
        "prefixes": ("school.", "admissions.", "fees.", "report_card.", "assessment.", "exam."),
    },
    "healthcare_management": {
        "label": "Healthcare Management",
        "modules": {"healthcare", "healthcare_hospital", "pharmacy", "laboratory"},
        "types": {"patient", "admission", "care_plan", "clinical_note", "clinical_encounter", "lab_result",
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


TEMPLATE_CATEGORY_SOLUTION = {
    "invoice": "finance_accounting", "receipt": "finance_accounting",
    "service_agreement": "sales_customer_operations", "partnership_agreement": "platform_intelligence",
    "credit_note": "finance_accounting", "payment_voucher": "finance_accounting",
    "purchase_order": "inventory_supply_chain", "supplier_agreement": "inventory_supply_chain",
    "employment_contract": "people_workforce", "offer_letter": "people_workforce",
    "appointment_letter": "people_workforce", "nda": "people_workforce",
    "leave_approval": "people_workforce", "warning_letter": "people_workforce",
    "termination_letter": "people_workforce", "clearance_form": "people_workforce",
    "payroll_payslip": "people_workforce", "attendance_report": "people_workforce",
    "goods_receipt": "inventory_supply_chain", "stocktake_report": "inventory_supply_chain",
    "stock_movement": "inventory_supply_chain",
    "sales_order": "sales_customer_operations", "sales_receipt": "sales_customer_operations",
    "quotation": "sales_customer_operations", "customer_agreement": "sales_customer_operations",
    "customer_statement": "sales_customer_operations",
    "student_report_card": "education_management", "student_transcript": "education_management",
    "fee_statement": "education_management", "admissions_letter": "education_management",
    "patient_discharge_summary": "healthcare_management", "clinical_note": "healthcare_management",
    "lab_report": "healthcare_management", "prescription": "healthcare_management",
    "insurance_claim": "healthcare_management",
    "hotel_booking_confirmation": "hospitality_property", "guest_invoice": "hospitality_property",
    "lease_agreement": "hospitality_property", "maintenance_work_order": "hospitality_property",
    "sacco_member_statement": "financial_institutions", "loan_agreement": "financial_institutions",
    "loan_statement": "financial_institutions",
    "platform_audit_report": "platform_intelligence", "integration_report": "platform_intelligence",
    "privacy_notice": "platform_intelligence", "terms_and_conditions": "platform_intelligence",
    "data_processing_agreement": "platform_intelligence",
    "official_letter": "platform_intelligence", "meeting_minutes": "platform_intelligence",
    "policy": "platform_intelligence", "procedure": "platform_intelligence", "other": "platform_intelligence",
}


def solution_category_for_template(category: str):
    return TEMPLATE_CATEGORY_SOLUTION.get(category)
