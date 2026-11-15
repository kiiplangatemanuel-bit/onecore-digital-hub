"""Link verified SACCO loan disbursements to the shared general ledger."""
from alembic import op
import sqlalchemy as sa

revision = "0080_sacco_disbursement_general_ledger_link"
down_revision = "0079_healthcare_accounting_bridge"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "sacco_loan_disbursements",
        sa.Column(
            "general_ledger_journal_id",
            sa.Integer(),
            sa.ForeignKey("accounting_journals.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    op.create_unique_constraint(
        "uq_sacco_loan_disbursement_general_ledger_journal",
        "sacco_loan_disbursements",
        ["general_ledger_journal_id"],
    )
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "GRANT UPDATE (general_ledger_journal_id) "
            "ON TABLE public.sacco_loan_disbursements TO onecore_api"
        )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "REVOKE UPDATE (general_ledger_journal_id) "
            "ON TABLE public.sacco_loan_disbursements FROM onecore_api"
        )
    op.drop_constraint(
        "uq_sacco_loan_disbursement_general_ledger_journal",
        "sacco_loan_disbursements",
        type_="unique",
    )
    op.drop_column("sacco_loan_disbursements", "general_ledger_journal_id")
