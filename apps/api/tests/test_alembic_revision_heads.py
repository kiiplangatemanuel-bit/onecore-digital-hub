from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_alembic_migrations_have_one_merged_head():
    api_root = Path(__file__).resolve().parents[1]
    config = Config(str(api_root / "alembic.ini"))
    config.set_main_option("script_location", str(api_root / "migrations"))
    script = ScriptDirectory.from_config(config)

    # Validate a single connected migration graph with one intended head and no
    # duplicate or disconnected heads.
    bases = script.get_bases()
    assert len(bases) == 1
    heads = script.get_heads()
    assert len(heads) == 1
    assert heads == ["0192_client_invitation_delivery_tracking"]

    invitation_delivery = script.get_revision("0192_client_invitation_delivery_tracking")
    assert invitation_delivery.down_revision == "0191_merge_onecore_security_and_corporate_heads"

    release_merge = script.get_revision("0191_merge_onecore_security_and_corporate_heads")
    assert set(release_merge.down_revision) == {
        "0165_doc_signing_lifecycle",
        "0185_onecore_internal_workflow_rls",
    }

    corporate = script.get_revision("0071_corporate_management_suite")
    assert set(corporate.down_revision) == {
        "0151_versioned_price_approval",
        "0164_document_lifecycle_email_purpose",
    }

    education = script.get_revision("0165_education_student_information")
    assert education.down_revision == "0071_corporate_management_suite"
    evidence = script.get_revision("0166_education_applicant_documents")
    assert evidence.down_revision == "0165_education_student_information"
    academic = script.get_revision("0167_education_academic_management")
    assert academic.down_revision == "0166_education_applicant_documents"
    finance = script.get_revision("0168_education_finance_management")
    assert finance.down_revision == "0167_education_academic_management"
    curriculum_author = script.get_revision("0169_education_curriculum_unit_author")
    assert curriculum_author.down_revision == "0168_education_finance_management"
    examinations = script.get_revision("0170_education_examinations")
    assert examinations.down_revision == "0169_education_curriculum_unit_author"
    student_lifecycle = script.get_revision("0171_education_student_lifecycle")
    assert student_lifecycle.down_revision == "0170_education_examinations"

    graduation_gates = script.get_revision("0172_education_graduation_acceptance_gates")
    assert graduation_gates.down_revision == "0171_education_student_lifecycle"
    transcript_integrity = script.get_revision("0172_transcript_integrity")
    assert transcript_integrity.down_revision == "0171_education_student_lifecycle"
    merge_0172 = script.get_revision("0172_merge_graduation_transcript_integrity")
    assert set(merge_0172.down_revision) == {
        "0172_education_graduation_acceptance_gates",
        "0172_transcript_integrity",
    }

    student_curriculum = script.get_revision("0173_student_curriculum")
    assert student_curriculum.down_revision == "0172_merge_graduation_transcript_integrity"
    finance_clearance = script.get_revision("0174_education_finance_clearance")
    assert finance_clearance.down_revision == "0173_student_curriculum"
    downgrade_guard = script.get_revision("0175_finance_clearance_downgrade_guard")
    assert downgrade_guard.down_revision == "0174_education_finance_clearance"
    session_refresh = script.get_revision("0176_session_refresh_rotation")
    assert session_refresh.down_revision == "0175_finance_clearance_downgrade_guard"
    session_grants = script.get_revision("0177_onecore_api_core_session_grants")
    assert session_grants.down_revision == "0176_session_refresh_rotation"
    website_reviews = script.get_revision("0178_website_reviews")
    assert website_reviews.down_revision == "0177_onecore_api_core_session_grants"
    product_centre = script.get_revision("0179_product_client_provisioning")
    assert product_centre.down_revision == "0178_website_reviews"
    transcript_index = script.get_revision("0180_transcript_composite_index")
    assert transcript_index.down_revision == "0179_product_client_provisioning"

    client_portal = script.get_revision("0163_client_project_portal")
    assert client_portal.down_revision == "0162_staff_solution_groups"
    document_signing = script.get_revision("0165_doc_signing_lifecycle")
    assert document_signing.down_revision == "0163_client_project_portal"


    hr_onboarding = script.get_revision("0160_hr_offer_and_employee_onboarding")
    assert hr_onboarding.down_revision == "0159_bos_category_core_requirements"

    integration_merge = script.get_revision("0162_merge_provider_and_shared_integrations")
    assert set(integration_merge.down_revision) == {
        "0160_integration_awaiting_configuration",
        "0161_shared_integrations_branding",
    }

    onboarding_merge = script.get_revision("0163_hr_onboarding_document_rls")
    assert set(onboarding_merge.down_revision) == {
        "0160_hr_offer_and_employee_onboarding",
        "0162_merge_provider_and_shared_integrations",
    }

    lifecycle = script.get_revision("0164_document_lifecycle_email_purpose")
    assert lifecycle.down_revision == "0163_hr_onboarding_document_rls"

    current = script.get_revision("0159_bos_category_core_requirements")
    assert current.down_revision == "0158_merge_sacco_workforce_healthcare_heads"

    merge = script.get_revision(current.down_revision)
    assert set(merge.down_revision) == {
        "0152_sacco_mpesa_savings",
        "0154_kra_etims_tax_management",
        "0156_payroll_statutory_bank_evidence",
        "0157_healthcare_appointment_encounter",
    }

    leave = script.get_revision("0153_hr_leave_entitlement_ledger")
    assert leave.down_revision == "0151_school_fee_mpesa_intents"

    tax = script.get_revision("0154_kra_etims_tax_management")
    assert tax.down_revision == "0153_hr_leave_entitlement_ledger"

    email_receipts = script.get_revision("0155_identity_email_provider_receipts")
    assert email_receipts.down_revision == "0153_hr_leave_entitlement_ledger"

    payroll_evidence = script.get_revision("0156_payroll_statutory_bank_evidence")
    assert payroll_evidence.down_revision == "0155_identity_email_provider_receipts"

    sacco = script.get_revision("0152_sacco_mpesa_savings")
    healthcare = script.get_revision("0157_healthcare_appointment_encounter")
    assert sacco.down_revision == "0151_school_fee_mpesa_intents"
    assert healthcare.down_revision == "0151_school_fee_mpesa_intents"

    leave_migration = (
        api_root / "migrations" / "versions" / "0153_hr_leave_entitlement_ledger.py"
    ).read_text(encoding="utf-8")
    assert "RETURNS trigger LANGUAGE plpgsql AS $$" in leave_migration
    assert "          $$" in leave_migration


def test_employee_onboarding_document_table_has_forced_tenant_and_branch_rls():
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "versions"
        / "0163_hr_onboarding_document_rls.py"
    ).read_text(encoding="utf-8")
    assert 'revision = "0163_hr_onboarding_document_rls"' in migration
    assert 'down_revision = (' in migration
    assert '"0160_hr_offer_and_employee_onboarding"' in migration
    assert '"0162_merge_provider_and_shared_integrations"' in migration
    assert "ALTER TABLE public.hr_employee_onboarding_documents ENABLE ROW LEVEL SECURITY" in migration
    assert "ALTER TABLE public.hr_employee_onboarding_documents FORCE ROW LEVEL SECURITY" in migration
    assert "onecore_tenant_scope" in migration
    assert "onecore_branch_scope_restrictive" in migration
    assert "app.organization_id" in migration
    assert "app.branch_scope" in migration
    assert "GRANT SELECT, INSERT, UPDATE, DELETE" in migration
