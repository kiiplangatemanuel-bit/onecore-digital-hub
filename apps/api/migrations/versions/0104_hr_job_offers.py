"""Create typed applicant employment offers.

Revision ID: 0104_hr_job_offers
Revises: 0103_hr_interview_conflicts
"""
from alembic import op
import sqlalchemy as sa

revision = "0104_hr_job_offers"
down_revision = "0103_hr_interview_conflicts"
branch_labels = None
depends_on = None


def _enable_tenant_rls(table):
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    roles = bind.execute(sa.text(
        "SELECT rolname FROM pg_roles WHERE rolname IN ('onecore_api','onecore_ci_runtime')"
    )).scalars().all()
    if "onecore_api" not in roles:
        raise RuntimeError("onecore_api role must exist before HR offer migration")
    policy_roles = ", ".join('"' + role.replace('"', '""') + '"' for role in roles)
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
      CREATE POLICY onecore_tenant_scope ON public.{table}
      FOR ALL TO {policy_roles}
      USING (organization_id = NULLIF(current_setting('app.organization_id',true),'')::bigint)
      WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id',true),'')::bigint)
    """)
    op.execute(f"""
      CREATE POLICY onecore_branch_scope_restrictive ON public.{table}
      AS RESTRICTIVE FOR ALL TO {policy_roles}
      USING (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope',true),'')='*'
         OR (NULLIF(current_setting('app.branch_scope',true),'') IS NOT NULL
         AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope',true),','))))
      WITH CHECK (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope',true),'')='*'
         OR (NULLIF(current_setting('app.branch_scope',true),'') IS NOT NULL
         AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope',true),','))))
    """)


def upgrade():
    op.create_table(
        "hr_job_offers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("candidate_record_id", sa.Integer(), sa.ForeignKey("hr_workforce_records.id"), nullable=False),
        sa.Column("position", sa.String(180), nullable=False),
        sa.Column("department", sa.String(120), nullable=False),
        sa.Column("salary", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("employment_type", sa.String(24), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=False),
        sa.Column("benefits", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("reporting_manager_employee_id", sa.Integer(), sa.ForeignKey("hr_employees.id"), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending_acceptance"),
        sa.Column("issued_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("accepted_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acceptance_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("acceptance_reference", sa.String(240), nullable=False, server_default=""),
        sa.Column("decision_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("salary > 0", name="ck_hr_job_offer_salary_positive"),
        sa.CheckConstraint("employment_type IN ('permanent','fixed_term','probationary','temporary','casual')",
                           name="ck_hr_job_offer_employment_type"),
        sa.CheckConstraint("status IN ('pending_acceptance','accepted','expired','rejected','withdrawn')",
                           name="ck_hr_job_offer_status"),
    )
    op.create_index("ix_hr_job_offers_organization_id", "hr_job_offers", ["organization_id"])
    op.create_index("ix_hr_job_offers_branch_id", "hr_job_offers", ["branch_id"])
    op.create_index("ix_hr_job_offers_candidate_record_id", "hr_job_offers", ["candidate_record_id"])
    op.create_index("ix_hr_job_offers_status", "hr_job_offers", ["status"])
    op.create_index("ix_hr_job_offer_org_candidate_status", "hr_job_offers",
                    ["organization_id", "candidate_record_id", "status"])
    op.create_index("ix_hr_job_offer_org_branch_status", "hr_job_offers",
                    ["organization_id", "branch_id", "status"])
    _enable_tenant_rls("hr_job_offers")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.hr_job_offers")
        op.execute("DROP POLICY IF EXISTS onecore_tenant_scope ON public.hr_job_offers")
    op.drop_table("hr_job_offers")
