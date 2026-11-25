from app.services.document_retention import referenced_file_ids, record_places_hold
from app.services.document_source_registry import (
    CATEGORY_SOURCES,
    nested_value,
    solution_category_for_template,
    source_is_allowed,
)
from app.workers.document_source_generation import _render_title, _source_hash


def test_nested_file_references_are_collected_without_treating_unrelated_ids_as_files():
    data = {
        "signed_file_id": 12,
        "attachments": [{"managed_file_id": "14"}, {"linked_file_ids": [16, "18"]}],
        "customer_id": 900,
    }
    assert referenced_file_ids(data) == {12, 14, 16, 18}


def test_legal_hold_flags_are_explicit_and_not_truthy_strings():
    assert record_places_hold({"retention_hold": True})
    assert record_places_hold({"legal_hold": {"active": True}})
    assert not record_places_hold({"retention_hold": "true"})
    assert not record_places_hold({"legal_hold": {"active": False}})


def test_nine_bos_solution_categories_have_source_adapters():
    assert len(CATEGORY_SOURCES) == 9
    assert {item["label"] for item in CATEGORY_SOURCES.values()} == {
        "Finance & Accounting", "People & Workforce", "Inventory & Supply Chain",
        "Sales & Customer Operations", "Education Management", "Healthcare Management",
        "Hospitality & Property", "Financial Institutions", "Platform & Intelligence",
    }


def test_source_adapter_requires_matching_module_and_record_type():
    assert source_is_allowed("education_management", "school_advanced", "enrolment")
    assert source_is_allowed("hospitality_property", "industry_operations", "hotel.bookings")
    assert not source_is_allowed("healthcare_management", "school_advanced", "enrolment")
    assert not source_is_allowed("finance_accounting", "finance", "arbitrary_secret_record")


def test_template_categories_resolve_to_solution_category():
    assert solution_category_for_template("payroll_payslip") == "people_workforce"
    assert solution_category_for_template("patient_discharge_summary") == "healthcare_management"
    assert solution_category_for_template("loan_agreement") == "financial_institutions"


def test_nested_value_and_generated_title_are_safe_scalars():
    data = {"invoice": {"number": "INV-100"}, "total": 1250}
    assert nested_value(data, "invoice.number") == "INV-100"
    assert nested_value(data, "missing.value") is None
    assert nested_value({"nested": {"secret": "x"}}, "nested") is None
    assert _render_title("Invoice {{number}}", {"number": "INV-100"}) == "Invoice INV-100"


def test_source_hash_is_stable_for_equivalent_json_objects():
    assert _source_hash({"b": 2, "a": 1}) == _source_hash({"a": 1, "b": 2})


def test_sql_workflow_source_adapter_emits_only_posted_invoice_projection():
    from app.core.models import AccountingInvoice
    from app.services.document_source_events import _adapter, _snapshot

    draft = AccountingInvoice(status="draft", created_by=7, branch_id="b-1")
    posted = AccountingInvoice(status="posted", created_by=7, branch_id="b-1",
                               invoice_number="INV-001", total=1250)
    assert _adapter(draft, None) is None
    adapter = _adapter(posted, None)
    assert adapter[0:2] == ("finance", "invoice")
    values = _snapshot(posted, adapter[2])
    assert values["invoice_number"] == "INV-001"
    assert values["total"] in (1250, "1250")


def test_healthcare_source_adapter_never_copies_encrypted_clinical_note():
    from app.core.models import HealthcareEncounter
    from app.services.document_source_events import _adapter, _snapshot

    encounter = HealthcareEncounter(
        status="closed", patient_id=22, clinician_user_id=9,
        encounter_type="outpatient", encrypted_clinical_note="ciphertext-must-not-copy",
        branch_id="clinic-1",
    )
    adapter = _adapter(encounter, None)
    assert adapter[0:2] == ("healthcare_hospital", "clinical_encounter")
    values = _snapshot(encounter, adapter[2])
    assert values["patient_id"] == 22
    assert "encrypted_clinical_note" not in values


def test_document_source_adapter_categories_match_all_nine_workflows():
    assert source_is_allowed("finance_accounting", "finance", "invoice")
    assert source_is_allowed("people_workforce", "hr", "payslip")
    assert source_is_allowed("inventory_supply_chain", "inventory", "transfer")
    assert source_is_allowed("sales_customer_operations", "pos", "sale")
    assert source_is_allowed("education_management", "school_advanced", "attendance")
    assert source_is_allowed("healthcare_management", "healthcare_hospital", "clinical_encounter")
    assert source_is_allowed("hospitality_property", "industry_operations", "hotel.bookings")
    assert source_is_allowed("financial_institutions", "sacco_loans", "loan_application")
    assert source_is_allowed("platform_intelligence", "customer-admin", "company_verification")


def test_healthcare_retention_policy_fails_closed_when_not_configured():
    from app.services.document_retention import healthcare_branch_retention_policy

    class Query:
        def filter_by(self, **kwargs):
            return self

        def first(self):
            return None

    class FakeDB:
        def query(self, model):
            return Query()

    policy = healthcare_branch_retention_policy(FakeDB(), 77, "branch-1")
    assert policy["legal_hold"] is True
    assert policy["clinical_record_years"] == 100
