"""Education fee structures and student billing linked to shared accounting."""
from alembic import op
import sqlalchemy as sa

revision = "0168_education_finance_management"
down_revision = "0167_education_academic_management"
branch_labels = None
depends_on = None

TABLES = (
    "education_fee_payments",
    "education_fee_structure_lines",
    "education_fee_structures",
)


def _tenant_columns():
    return [
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
    ]


def _branch_columns():
    return [sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True)]


def _enable_tenant_rls(table):
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    roles = [r[0] for r in bind.execute(sa.text(
        "SELECT rolname FROM pg_roles WHERE rolname IN ('onecore_api','onecore_ci_runtime')"
    )).all()]
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
    if roles:
        role_sql = ", ".join('"' + role.replace('"', '""') + '"' for role in roles)
        op.execute(
            f"CREATE POLICY onecore_tenant_scope ON public.{table} FOR ALL TO {role_sql} "
            "USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint) "
            "WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)"
        )
        op.execute(
            f"CREATE POLICY onecore_branch_scope_restrictive ON public.{table} AS RESTRICTIVE FOR ALL TO {role_sql} "
            "USING (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope', true), '') = '*' OR "
            "(NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL AND "
            "branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ',')))) "
            "WITH CHECK (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope', true), '') = '*' OR "
            "(NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL AND "
            "branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ','))))"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.{table} TO {role_sql}")
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO {role_sql}")


def upgrade():
    op.create_table(
        "education_fee_structures", *_tenant_columns(), *_branch_columns(),
        sa.Column("programme_id", sa.Integer(), sa.ForeignKey("education_programmes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("academic_year_id", sa.Integer(), sa.ForeignKey("education_academic_years.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("semester_id", sa.Integer(), sa.ForeignKey("education_semesters.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("currency", sa.String(3), server_default="KES", nullable=False),
        sa.Column("status", sa.String(24), server_default="draft", nullable=False),
        sa.Column("submitted_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), server_default="", nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "code", name="uq_education_fee_structure_org_code"),
        sa.CheckConstraint("status IN ('draft','pending_approval','active','rejected','archived')", name="ck_education_fee_structure_status"),
    )
    op.create_table(
        "education_fee_structure_lines", *_tenant_columns(), *_branch_columns(),
        sa.Column("fee_structure_id", sa.Integer(), sa.ForeignKey("education_fee_structures.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("description", sa.String(180), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("revenue_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="100", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "fee_structure_id", "code", name="uq_education_fee_structure_line_code"),
        sa.CheckConstraint("amount > 0", name="ck_education_fee_structure_line_amount"),
    )
    op.create_table(
        "education_fee_payments", *_tenant_columns(), *_branch_columns(),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("accounting_invoices.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("payment_date", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("method", sa.String(16), nullable=False),
        sa.Column("reference", sa.String(120), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("status", sa.String(24), server_default="pending_verification", nullable=False),
        sa.Column("payment_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("bank_statement_line_id", sa.Integer(), sa.ForeignKey("accounting_bank_statement_lines.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("mpesa_intent_id", sa.Integer(), sa.ForeignKey("mpesa_payment_intents.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("mpesa_settlement_line_id", sa.Integer(), sa.ForeignKey("mpesa_settlement_lines.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("provider_receipt", sa.String(40), server_default="", nullable=False),
        sa.Column("verification_reference", sa.String(180), server_default="", nullable=False),
        sa.Column("verification_note", sa.Text(), server_default="", nullable=False),
        sa.Column("verified_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accounting_invoice_payment_id", sa.Integer(), sa.ForeignKey("accounting_invoice_payments.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("journal_id", sa.Integer(), sa.ForeignKey("accounting_journals.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_education_fee_payment_org_idempotency"),
        sa.UniqueConstraint("organization_id", "reference", name="uq_education_fee_payment_org_reference"),
        sa.UniqueConstraint("organization_id", "bank_statement_line_id", name="uq_education_fee_payment_bank_line"),
        sa.UniqueConstraint("accounting_invoice_payment_id", name="uq_education_fee_payment_accounting_payment"),
        sa.UniqueConstraint("organization_id", "mpesa_intent_id", name="uq_education_fee_payment_mpesa_intent"),
        sa.UniqueConstraint("organization_id", "mpesa_settlement_line_id", name="uq_education_fee_payment_mpesa_settlement_line"),
        sa.CheckConstraint("amount > 0", name="ck_education_fee_payment_amount"),
        sa.CheckConstraint("method IN ('mpesa','bank','cash','card','other')", name="ck_education_fee_payment_method"),
        sa.CheckConstraint("status IN ('pending_provider','pending_verification','verified','posted','failed','reversed')", name="ck_education_fee_payment_status"),
    )

    with op.batch_alter_table("accounting_invoices") as batch:
        batch.add_column(sa.Column("education_student_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("education_fee_structure_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_accounting_invoice_education_student", "education_students", ["education_student_id"], ["id"], ondelete="RESTRICT")
        batch.create_foreign_key("fk_accounting_invoice_education_fee_structure", "education_fee_structures", ["education_fee_structure_id"], ["id"], ondelete="RESTRICT")
        batch.create_unique_constraint("uq_accounting_invoice_education_student_structure", ["organization_id", "education_student_id", "education_fee_structure_id"])
        batch.create_check_constraint("ck_accounting_invoice_education_source", "(education_student_id IS NULL AND education_fee_structure_id IS NULL) OR (education_student_id IS NOT NULL AND education_fee_structure_id IS NOT NULL)")
    op.create_index("ix_accounting_invoices_education_student_id", "accounting_invoices", ["education_student_id"])
    op.create_index("ix_accounting_invoices_education_fee_structure_id", "accounting_invoices", ["education_fee_structure_id"])

    with op.batch_alter_table("mpesa_payment_intents") as batch:
        batch.drop_constraint("ck_mpesa_payment_intent_one_source", type_="check")
        batch.add_column(sa.Column("education_fee_payment_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_mpesa_payment_intent_education_fee_payment", "education_fee_payments", ["education_fee_payment_id"], ["id"], ondelete="RESTRICT")
        batch.create_check_constraint(
            "ck_mpesa_payment_intent_one_source",
            "((CASE WHEN payment_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN healthcare_invoice_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN sacco_loan_application_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN sacco_financial_transaction_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN school_fee_payment_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN education_fee_payment_id IS NOT NULL THEN 1 ELSE 0 END)) = 1",
        )
    op.create_index("ix_mpesa_payment_intents_education_fee_payment_id", "mpesa_payment_intents", ["education_fee_payment_id"])
    op.create_index(
        "uq_mpesa_education_fee_active_intent", "mpesa_payment_intents",
        ["organization_id", "education_fee_payment_id"], unique=True,
        sqlite_where=sa.text("education_fee_payment_id IS NOT NULL AND status IN ('initiating','pending','unknown')"),
        postgresql_where=sa.text("education_fee_payment_id IS NOT NULL AND status IN ('initiating','pending','unknown')"),
    )

    for table in TABLES:
        op.create_index(f"ix_{table}_organization_id", table, ["organization_id"])
        op.create_index(f"ix_{table}_branch_id", table, ["branch_id"])
        _enable_tenant_rls(table)
    op.create_index("ix_education_fee_structures_programme_id", "education_fee_structures", ["programme_id"])
    op.create_index("ix_education_fee_structures_academic_year_id", "education_fee_structures", ["academic_year_id"])
    op.create_index("ix_education_fee_structures_semester_id", "education_fee_structures", ["semester_id"])
    op.create_index("ix_education_fee_structure_lines_fee_structure_id", "education_fee_structure_lines", ["fee_structure_id"])
    op.create_index("ix_education_fee_structure_line_order", "education_fee_structure_lines", ["organization_id", "fee_structure_id", "sort_order"])
    op.create_index("ix_education_fee_payments_student_id", "education_fee_payments", ["student_id"])
    op.create_index("ix_education_fee_payments_invoice_id", "education_fee_payments", ["invoice_id"])
    op.create_index("ix_education_fee_payment_org_status", "education_fee_payments", ["organization_id", "status"])
    op.create_index("ix_education_fee_payments_mpesa_settlement_line_id", "education_fee_payments", ["mpesa_settlement_line_id"])


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in TABLES:
            op.execute(f"DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.{table}")
            op.execute(f"DROP POLICY IF EXISTS onecore_tenant_scope ON public.{table}")

    op.drop_index("uq_mpesa_education_fee_active_intent", table_name="mpesa_payment_intents")
    op.drop_index("ix_mpesa_payment_intents_education_fee_payment_id", table_name="mpesa_payment_intents")
    with op.batch_alter_table("mpesa_payment_intents") as batch:
        batch.drop_constraint("ck_mpesa_payment_intent_one_source", type_="check")
        batch.drop_constraint("fk_mpesa_payment_intent_education_fee_payment", type_="foreignkey")
        batch.drop_column("education_fee_payment_id")
        batch.create_check_constraint(
            "ck_mpesa_payment_intent_one_source",
            "((CASE WHEN payment_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN healthcare_invoice_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN sacco_loan_application_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN sacco_financial_transaction_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN school_fee_payment_id IS NOT NULL THEN 1 ELSE 0 END)) = 1",
        )

    op.drop_index("ix_accounting_invoices_education_fee_structure_id", table_name="accounting_invoices")
    op.drop_index("ix_accounting_invoices_education_student_id", table_name="accounting_invoices")
    with op.batch_alter_table("accounting_invoices") as batch:
        batch.drop_constraint("ck_accounting_invoice_education_source", type_="check")
        batch.drop_constraint("uq_accounting_invoice_education_student_structure", type_="unique")
        batch.drop_constraint("fk_accounting_invoice_education_fee_structure", type_="foreignkey")
        batch.drop_constraint("fk_accounting_invoice_education_student", type_="foreignkey")
        batch.drop_column("education_fee_structure_id")
        batch.drop_column("education_student_id")

    for table in TABLES:
        op.drop_index(f"ix_{table}_branch_id", table_name=table)
        op.drop_index(f"ix_{table}_organization_id", table_name=table)
    op.drop_index("ix_education_fee_payments_mpesa_settlement_line_id", table_name="education_fee_payments")
    op.drop_index("ix_education_fee_payment_org_status", table_name="education_fee_payments")
    op.drop_index("ix_education_fee_payments_invoice_id", table_name="education_fee_payments")
    op.drop_index("ix_education_fee_payments_student_id", table_name="education_fee_payments")
    op.drop_index("ix_education_fee_structure_line_order", table_name="education_fee_structure_lines")
    op.drop_index("ix_education_fee_structure_lines_fee_structure_id", table_name="education_fee_structure_lines")
    op.drop_index("ix_education_fee_structures_semester_id", table_name="education_fee_structures")
    op.drop_index("ix_education_fee_structures_academic_year_id", table_name="education_fee_structures")
    op.drop_index("ix_education_fee_structures_programme_id", table_name="education_fee_structures")
    for table in TABLES:
        op.drop_table(table)
