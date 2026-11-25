"""Add configurable leave policies and append-only entitlement ledger.

Revision ID: 0153_hr_leave_entitlement_ledger
Revises: 0151_school_fee_mpesa_intents
"""
from alembic import op
import sqlalchemy as sa

revision = "0153_hr_leave_entitlement_ledger"
down_revision = "0151_school_fee_mpesa_intents"
branch_labels = None
depends_on = None


def _tenant_branch_rls(table):
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
    roles = op.get_bind().execute(sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('onecore_api','onecore_ci_runtime')")).scalars().all()
    if "onecore_api" not in roles:
        raise RuntimeError("onecore_api role must exist before HR leave migration")
    policy_roles = ", ".join(chr(34) + role.replace(chr(34), chr(34) * 2) + chr(34) for role in roles)
    op.execute(f"""
      CREATE POLICY onecore_tenant_scope ON public.{table}
      FOR ALL TO {policy_roles}
      USING (organization_id = NULLIF(current_setting('app.organization_id',true),'')::bigint)
      WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id',true),'')::bigint)
    """)
    if table == "hr_leave_policies":
        branch_using = """branch_id IS NULL OR NULLIF(current_setting('app.branch_scope',true),'')='*'
          OR (NULLIF(current_setting('app.branch_scope',true),'') IS NOT NULL
          AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope',true),',')))"""
        branch_check = """NULLIF(current_setting('app.branch_scope',true),'')='*'
          OR (NULLIF(current_setting('app.branch_scope',true),'') IS NOT NULL
          AND branch_id IS NOT NULL
          AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope',true),',')))"""
    else:
        branch_using = """NULLIF(current_setting('app.branch_scope',true),'')='*'
          OR (NULLIF(current_setting('app.branch_scope',true),'') IS NOT NULL
          AND branch_id IS NOT NULL
          AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope',true),',')))"""
        branch_check = branch_using
    op.execute(f"""
      CREATE POLICY onecore_branch_scope_restrictive ON public.{table}
      AS RESTRICTIVE FOR ALL TO {policy_roles}
      USING ({branch_using})
      WITH CHECK ({branch_check})
    """)
    if table == "hr_leave_ledger_entries":
        op.execute(f"GRANT SELECT, INSERT ON public.{table} TO {policy_roles}")
        op.execute(f"REVOKE UPDATE, DELETE ON public.{table} FROM {policy_roles}")
    else:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.{table} TO {policy_roles}")
    op.execute(f"GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO {policy_roles}")


def upgrade():
    op.create_table(
        "hr_leave_policies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("leave_type", sa.String(32), nullable=False),
        sa.Column("annual_entitlement_days", sa.Numeric(8, 2), nullable=False),
        sa.Column("carry_forward_limit_days", sa.Numeric(8, 2), nullable=False, server_default="0"),
        sa.Column("maximum_balance_days", sa.Numeric(8, 2), nullable=True),
        sa.Column("allow_negative_balance", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("proration_basis", sa.String(24), nullable=False, server_default="calendar_days"),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("submitted_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("annual_entitlement_days > 0", name="ck_hr_leave_policy_entitlement_positive"),
        sa.CheckConstraint("carry_forward_limit_days >= 0", name="ck_hr_leave_policy_carry_nonnegative"),
        sa.CheckConstraint("maximum_balance_days IS NULL OR maximum_balance_days > 0", name="ck_hr_leave_policy_max_balance_positive"),
        sa.CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="ck_hr_leave_policy_dates"),
        sa.CheckConstraint("proration_basis IN ('calendar_days','full_months')", name="ck_hr_leave_policy_proration"),
        sa.CheckConstraint("status IN ('draft','submitted','approved','retired')", name="ck_hr_leave_policy_status"),
    )
    op.create_index("ix_hr_leave_policy_effective", "hr_leave_policies", ["organization_id", "leave_type", "effective_from"])
    op.create_index("ix_hr_leave_policies_organization_id", "hr_leave_policies", ["organization_id"])
    op.create_index("ix_hr_leave_policies_branch_id", "hr_leave_policies", ["branch_id"])
    op.create_table(
        "hr_leave_ledger_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("hr_employees.id"), nullable=False),
        sa.Column("policy_id", sa.Integer(), sa.ForeignKey("hr_leave_policies.id"), nullable=False),
        sa.Column("leave_type", sa.String(32), nullable=False),
        sa.Column("entry_type", sa.String(24), nullable=False),
        sa.Column("days_delta", sa.Numeric(9, 2), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("source_id", sa.String(100), nullable=False),
        sa.Column("idempotency_key", sa.String(160), nullable=False),
        sa.Column("reverses_entry_id", sa.Integer(), sa.ForeignKey("hr_leave_ledger_entries.id"), nullable=True),
        sa.Column("reason", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("entry_type IN ('accrual','leave_debit','adjustment','reversal','carry_forward')", name="ck_hr_leave_ledger_entry_type"),
        sa.CheckConstraint("days_delta <> 0", name="ck_hr_leave_ledger_nonzero"),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_hr_leave_ledger_idempotency"),
        sa.UniqueConstraint("organization_id", "source_type", "source_id", name="uq_hr_leave_ledger_source"),
    )
    op.create_index("ix_hr_leave_ledger_entries_organization_id", "hr_leave_ledger_entries", ["organization_id"])
    op.create_index("ix_hr_leave_ledger_entries_branch_id", "hr_leave_ledger_entries", ["branch_id"])
    op.create_index("ix_hr_leave_ledger_entries_employee_id", "hr_leave_ledger_entries", ["employee_id"])
    op.create_index("ix_hr_leave_ledger_employee_balance", "hr_leave_ledger_entries", ["organization_id", "employee_id", "leave_type", "effective_date"])
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        roles = bind.execute(sa.text("SELECT rolname FROM pg_roles WHERE rolname='onecore_api'")).scalars().all()
        if "onecore_api" not in roles:
            raise RuntimeError("onecore_api role must exist before HR leave ledger migration")
        _tenant_branch_rls("hr_leave_policies")
        _tenant_branch_rls("hr_leave_ledger_entries")
        op.execute("""
          CREATE OR REPLACE FUNCTION public.reject_hr_leave_ledger_mutation()
          RETURNS trigger LANGUAGE plpgsql AS $$
          BEGIN
            RAISE EXCEPTION 'HR leave ledger is append-only; post a compensating entry instead';
          END;
          $$
        """)
        op.execute("""
          CREATE TRIGGER trg_hr_leave_ledger_append_only
          BEFORE UPDATE OR DELETE ON public.hr_leave_ledger_entries
          FOR EACH ROW EXECUTE FUNCTION public.reject_hr_leave_ledger_mutation()
        """)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_hr_leave_ledger_append_only ON public.hr_leave_ledger_entries")
        op.execute("DROP FUNCTION IF EXISTS public.reject_hr_leave_ledger_mutation()")
        for table in ("hr_leave_ledger_entries", "hr_leave_policies"):
            op.execute(f"DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.{table}")
            op.execute(f"DROP POLICY IF EXISTS onecore_tenant_scope ON public.{table}")
    op.drop_table("hr_leave_ledger_entries")
    op.drop_table("hr_leave_policies")
