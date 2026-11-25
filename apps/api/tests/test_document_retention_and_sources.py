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
