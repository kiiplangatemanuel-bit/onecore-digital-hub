"""Add M-Pesa clearing mappings and independently approved GL postings."""
from alembic import op
import sqlalchemy as sa

revision = "0080_mpesa_accounting_posting"
down_revision = "0079_healthcare_accounting_bridge"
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
    sequence = bind.execute(sa.text("SELECT pg_get_serial_sequence(:table_name, 'id')"),
                             {"table_name": f"public.{table}"}).scalar_one_or_none()
    if sequence:
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_api")


def upgrade():
    op.create_table(
        "mpesa_accounting_mappings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("collection_clearing_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("collection_counter_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payout_clearing_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payout_counter_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("refund_clearing_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("refund_debit_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", name="uq_mpesa_accounting_mapping_org"),
    )
    op.create_table(
        "mpesa_accounting_postings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("mpesa_settlement_batches.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("journal_id", sa.Integer(), sa.ForeignKey("accounting_journals.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("reversal_journal_id", sa.Integer(), sa.ForeignKey("accounting_journals.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("submitted_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reversed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reversal_reason", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "batch_id", name="uq_mpesa_accounting_posting_batch"),
    )
    op.create_index("ix_mpesa_accounting_postings_organization_id", "mpesa_accounting_postings", ["organization_id"])
    op.create_index("uq_mpesa_accounting_posting_journal", "mpesa_accounting_postings", ["journal_id"], unique=True)
    op.create_index("uq_mpesa_accounting_reversal_journal", "mpesa_accounting_postings", ["reversal_journal_id"], unique=True)
    _tenant_table("mpesa_accounting_mappings", "SELECT, INSERT, UPDATE, DELETE")
    _tenant_table("mpesa_accounting_postings", "SELECT, INSERT")
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("GRANT UPDATE (journal_id, reversal_journal_id, status, approved_by, approved_at, reversed_by, reversal_reason, reversed_at) ON TABLE public.mpesa_accounting_postings TO onecore_api")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS onecore_tenant_scope ON public.mpesa_accounting_postings")
        op.execute("DROP POLICY IF EXISTS onecore_tenant_scope ON public.mpesa_accounting_mappings")
        op.execute("REVOKE UPDATE (journal_id, reversal_journal_id, status, approved_by, approved_at, reversed_by, reversal_reason, reversed_at) ON TABLE public.mpesa_accounting_postings FROM onecore_api")
    op.drop_index("uq_mpesa_accounting_reversal_journal", table_name="mpesa_accounting_postings")
    op.drop_index("uq_mpesa_accounting_posting_journal", table_name="mpesa_accounting_postings")
    op.drop_index("ix_mpesa_accounting_postings_organization_id", table_name="mpesa_accounting_postings")
    op.drop_table("mpesa_accounting_postings")
    op.drop_table("mpesa_accounting_mappings")
