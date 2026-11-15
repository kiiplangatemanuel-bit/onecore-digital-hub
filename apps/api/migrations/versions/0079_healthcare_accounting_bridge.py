"""Add tenant-scoped healthcare GL mappings and immutable posting links."""
from alembic import op
import sqlalchemy as sa

revision = "0079_healthcare_accounting_bridge"
down_revision = "0078_sacco_repayment_general_ledger_link"
branch_labels = None
depends_on = None


def _tenant_table(table, grants):
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY onecore_tenant_scope ON public.{table}
        FOR ALL TO onecore_api
        USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)
        WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)
    """)
    op.execute(f"GRANT {grants} ON TABLE public.{table} TO onecore_api")
    sequence = bind.execute(
        sa.text("SELECT pg_get_serial_sequence(:table_name, 'id')"),
        {"table_name": f"public.{table}"},
    ).scalar_one_or_none()
    if sequence:
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_api")


def upgrade():
    op.create_table(
        "healthcare_accounting_mappings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("receivables_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("cash_clearing_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("clinical_revenue_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("pharmacy_revenue_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("laboratory_revenue_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("pharmacy_inventory_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("pharmacy_cogs_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", name="uq_healthcare_accounting_mapping_organization"),
        sa.CheckConstraint("length(currency) = 3", name="ck_healthcare_accounting_mapping_currency"),
    )
    op.create_index("ix_healthcare_accounting_mappings_organization_id",
                    "healthcare_accounting_mappings", ["organization_id"])
    op.create_table(
        "healthcare_accounting_postings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_resource_id", sa.Integer(), sa.ForeignKey("healthcare_resources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("journal_id", sa.Integer(), sa.ForeignKey("accounting_journals.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("posting_type", sa.String(32), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("source_resource_id", name="uq_healthcare_accounting_posting_source"),
        sa.UniqueConstraint("journal_id", name="uq_healthcare_accounting_posting_journal"),
    )
    op.create_index("ix_healthcare_accounting_postings_organization_id",
                    "healthcare_accounting_postings", ["organization_id"])
    _tenant_table("healthcare_accounting_mappings", "SELECT, INSERT, UPDATE, DELETE")
    _tenant_table("healthcare_accounting_postings", "SELECT, INSERT")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS onecore_tenant_scope ON public.healthcare_accounting_postings")
        op.execute("DROP POLICY IF EXISTS onecore_tenant_scope ON public.healthcare_accounting_mappings")
    op.drop_index("ix_healthcare_accounting_postings_organization_id", table_name="healthcare_accounting_postings")
    op.drop_table("healthcare_accounting_postings")
    op.drop_index("ix_healthcare_accounting_mappings_organization_id", table_name="healthcare_accounting_mappings")
    op.drop_table("healthcare_accounting_mappings")
