"""Merge SACCO, workforce, tax, identity/payroll and healthcare migration heads.

Revision ID: 0158_merge_sacco_workforce_healthcare_heads
Revises: 0152_sacco_mpesa_savings, 0154_kra_etims_tax_management, 0156_payroll_statutory_bank_evidence, 0157_healthcare_appointment_encounter
"""
revision = "0158_merge_sacco_workforce_healthcare_heads"
down_revision = (
    "0152_sacco_mpesa_savings",
    "0154_kra_etims_tax_management",
    "0156_payroll_statutory_bank_evidence",
    "0157_healthcare_appointment_encounter",
)
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
