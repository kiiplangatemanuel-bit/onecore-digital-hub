"""Add tenant-isolated SACCO repayment general-ledger account mapping."""
from alembic import op
import sqlalchemy as sa

revision = "0077_sacco_loan_accounting_mapping"
down_revision = "0076_branch_scope_rls"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "sacco_loan_accounting_mappings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("cash_clearing_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("loan_principal_receivable_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("loan_interest_income_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(currency) = 3", name="ck_sacco_loan_accounting_mapping_currency"),
        sa.UniqueConstraint("organization_id", name="uq_sacco_loan_accounting_mapping_organization"),
    )
    op.create_index(
        "ix_sacco_loan_accounting_mappings_organization_id",
        "sacco_loan_accounting_mappings", ["organization_id"],
    )
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        table = "sacco_loan_accounting_mappings"
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY onecore_tenant_scope ON public.{table}
            FOR ALL TO onecore_api
            USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)
            WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)
        """)
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{table} TO onecore_api")
        sequence = bind.execute(
            sa.text("SELECT pg_get_serial_sequence(:table_name, 'id')"),
            {"table_name": f"public.{table}"},
        ).scalar_one_or_none()
        if sequence:
            op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_api")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "DROP POLICY IF EXISTS onecore_tenant_scope "
            "ON public.sacco_loan_accounting_mappings"
        )
    op.drop_index(
        "ix_sacco_loan_accounting_mappings_organization_id",
        table_name="sacco_loan_accounting_mappings",
    )
    op.drop_table("sacco_loan_accounting_mappings")
