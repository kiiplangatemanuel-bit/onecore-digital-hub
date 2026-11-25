from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_alembic_migrations_have_one_merged_head():
    api_root = Path(__file__).resolve().parents[1]
    config = Config(str(api_root / "alembic.ini"))
    config.set_main_option("script_location", str(api_root / "migrations"))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0162_merge_provider_and_shared_integrations"]

    hr_onboarding = script.get_revision("0160_hr_offer_and_employee_onboarding")
    assert hr_onboarding.down_revision == "0159_bos_category_core_requirements"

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
