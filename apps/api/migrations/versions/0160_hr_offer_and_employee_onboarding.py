"""Versioned HR offer contracts and private employee onboarding evidence."""
from alembic import op
import sqlalchemy as sa

revision = "0160_hr_offer_and_employee_onboarding"
down_revision = "0159_bos_category_core_requirements"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("hr_job_offers", sa.Column("contract_file_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_hr_job_offers_contract_file", "hr_job_offers", "managed_files",
                          ["contract_file_id"], ["id"], ondelete="SET NULL")
    op.add_column("hr_job_offers", sa.Column("contract_sha256", sa.String(64), nullable=False, server_default=""))
    op.add_column("hr_job_offers", sa.Column("terms_version", sa.String(64), nullable=False, server_default=""))
    op.add_column("hr_job_offers", sa.Column("terms_text", sa.Text(), nullable=False, server_default=""))
    op.add_column("hr_job_offers", sa.Column("accepted_terms_version", sa.String(64), nullable=False, server_default=""))
    op.add_column("hr_job_offers", sa.Column("accepted_contract_sha256", sa.String(64), nullable=False, server_default=""))
    op.create_index("ix_hr_job_offers_contract_file_id", "hr_job_offers", ["contract_file_id"])

    op.create_table(
        "hr_employee_onboarding_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(100), sa.ForeignKey("branches.id", ondelete="SET NULL"), nullable=True),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("hr_employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_id", sa.Integer(), sa.ForeignKey("managed_files.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("document_type", sa.String(40), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending_review"),
        sa.Column("uploaded_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.String(1000), nullable=False, server_default=""),
        sa.Column("supersedes_id", sa.Integer(), sa.ForeignKey("hr_employee_onboarding_documents.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_hr_employee_onboarding_documents_organization_id", "hr_employee_onboarding_documents", ["organization_id"])
    op.create_index("ix_hr_employee_onboarding_documents_branch_id", "hr_employee_onboarding_documents", ["branch_id"])
    op.create_index("ix_hr_employee_onboarding_documents_employee_id", "hr_employee_onboarding_documents", ["employee_id"])
    op.create_index("ix_hr_employee_onboarding_documents_file_id", "hr_employee_onboarding_documents", ["file_id"])
    op.create_index("ix_hr_employee_onboarding_documents_status", "hr_employee_onboarding_documents", ["status"])
    op.create_index("ix_hr_onboarding_document_org_employee_type", "hr_employee_onboarding_documents", ["organization_id", "employee_id", "document_type"])
    op.create_index("ix_hr_onboarding_document_org_branch_status", "hr_employee_onboarding_documents", ["organization_id", "branch_id", "status"])


def downgrade():
    op.drop_index("ix_hr_onboarding_document_org_branch_status", table_name="hr_employee_onboarding_documents")
    op.drop_index("ix_hr_onboarding_document_org_employee_type", table_name="hr_employee_onboarding_documents")
    op.drop_index("ix_hr_employee_onboarding_documents_status", table_name="hr_employee_onboarding_documents")
    op.drop_index("ix_hr_employee_onboarding_documents_file_id", table_name="hr_employee_onboarding_documents")
    op.drop_index("ix_hr_employee_onboarding_documents_employee_id", table_name="hr_employee_onboarding_documents")
    op.drop_index("ix_hr_employee_onboarding_documents_branch_id", table_name="hr_employee_onboarding_documents")
    op.drop_index("ix_hr_employee_onboarding_documents_organization_id", table_name="hr_employee_onboarding_documents")
    op.drop_table("hr_employee_onboarding_documents")
    op.drop_index("ix_hr_job_offers_contract_file_id", table_name="hr_job_offers")
    op.drop_constraint("fk_hr_job_offers_contract_file", "hr_job_offers", type_="foreignkey")
    op.drop_column("hr_job_offers", "accepted_contract_sha256")
    op.drop_column("hr_job_offers", "accepted_terms_version")
    op.drop_column("hr_job_offers", "terms_text")
    op.drop_column("hr_job_offers", "terms_version")
    op.drop_column("hr_job_offers", "contract_sha256")
    op.drop_column("hr_job_offers", "contract_file_id")
