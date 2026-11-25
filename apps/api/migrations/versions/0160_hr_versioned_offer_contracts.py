"""Persist versioned employment contract snapshots and employee acceptance evidence."""
from alembic import op
import sqlalchemy as sa

revision = "0160_hr_versioned_offer_contracts"
down_revision = "0159_bos_category_core_requirements"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("hr_job_offers", sa.Column(
        "contract_file_id", sa.Integer(),
        sa.ForeignKey("managed_files.id", ondelete="SET NULL"), nullable=True,
    ))
    op.add_column("hr_job_offers", sa.Column(
        "contract_sha256", sa.String(length=64), nullable=False, server_default="",
    ))
    op.add_column("hr_job_offers", sa.Column(
        "terms_version", sa.String(length=64), nullable=False, server_default="",
    ))
    op.add_column("hr_job_offers", sa.Column(
        "terms_text", sa.Text(), nullable=False, server_default="",
    ))
    op.add_column("hr_job_offers", sa.Column(
        "accepted_terms_version", sa.String(length=64), nullable=False, server_default="",
    ))
    op.add_column("hr_job_offers", sa.Column(
        "accepted_contract_sha256", sa.String(length=64), nullable=False, server_default="",
    ))
    op.create_index("ix_hr_job_offers_contract_file_id", "hr_job_offers", ["contract_file_id"])


def downgrade():
    op.drop_index("ix_hr_job_offers_contract_file_id", table_name="hr_job_offers")
    op.drop_column("hr_job_offers", "accepted_contract_sha256")
    op.drop_column("hr_job_offers", "accepted_terms_version")
    op.drop_column("hr_job_offers", "terms_text")
    op.drop_column("hr_job_offers", "terms_version")
    op.drop_column("hr_job_offers", "contract_sha256")
    op.drop_column("hr_job_offers", "contract_file_id")
