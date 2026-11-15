"""Link SACCO repayment evidence to its shared general-ledger journal."""
from alembic import op
import sqlalchemy as sa

revision = "0078_sacco_repayment_general_ledger_link"
down_revision = "0077_sacco_loan_accounting_mapping"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "sacco_loan_repayments",
        sa.Column(
            "general_ledger_journal_id",
            sa.Integer(),
            sa.ForeignKey("accounting_journals.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    op.create_unique_constraint(
        "uq_sacco_loan_repayment_general_ledger_journal",
        "sacco_loan_repayments",
        ["general_ledger_journal_id"],
    )
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "GRANT UPDATE (general_ledger_journal_id) "
            "ON TABLE public.sacco_loan_repayments TO onecore_api"
        )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "REVOKE UPDATE (general_ledger_journal_id) "
            "ON TABLE public.sacco_loan_repayments FROM onecore_api"
        )
    op.drop_constraint(
        "uq_sacco_loan_repayment_general_ledger_journal",
        "sacco_loan_repayments",
        type_="unique",
    )
    op.drop_column("sacco_loan_repayments", "general_ledger_journal_id")
