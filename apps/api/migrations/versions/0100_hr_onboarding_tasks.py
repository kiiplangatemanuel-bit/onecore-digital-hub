"""Create structured onboarding task gates.

Revision ID: 0100_hr_onboarding_tasks
Revises: 0099_hr_interviews
"""
from alembic import op
import sqlalchemy as sa

revision = "0100_hr_onboarding_tasks"
down_revision = "0099_hr_interviews"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "hr_onboarding_tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("hr_employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_code", sa.String(64), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("assigned_to_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("completed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completion_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("evidence_reference", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "employee_id", "task_code", name="uq_hr_onboarding_task_employee_code"),
    )
    op.create_index("ix_hr_onboarding_tasks_organization_id","hr_onboarding_tasks",["organization_id"])
    op.create_index("ix_hr_onboarding_tasks_branch_id","hr_onboarding_tasks",["branch_id"])
    op.create_index("ix_hr_onboarding_tasks_employee_id","hr_onboarding_tasks",["employee_id"])
    op.create_index("ix_hr_onboarding_tasks_status","hr_onboarding_tasks",["status"])
    op.create_index("ix_hr_onboarding_task_org_employee_status","hr_onboarding_tasks",["organization_id","employee_id","status"])
    bind=op.get_bind()
    if bind.dialect.name=="postgresql":
        roles=bind.execute(sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('onecore_api','onecore_ci_runtime')")).scalars().all()
        if "onecore_api" not in roles:
            raise RuntimeError("onecore_api role must exist before onboarding migration")
        policy_roles=", ".join('"'+role.replace('"','""')+'"' for role in roles)
        op.execute("ALTER TABLE public.hr_onboarding_tasks ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.hr_onboarding_tasks FORCE ROW LEVEL SECURITY")
        op.execute(f"""
          CREATE POLICY onecore_tenant_scope ON public.hr_onboarding_tasks
          FOR ALL TO {policy_roles}
          USING (organization_id=NULLIF(current_setting('app.organization_id',true),'')::bigint)
          WITH CHECK (organization_id=NULLIF(current_setting('app.organization_id',true),'')::bigint)
        """)
        op.execute(f"""
          CREATE POLICY onecore_branch_scope_restrictive ON public.hr_onboarding_tasks
          AS RESTRICTIVE FOR ALL TO {policy_roles}
          USING (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope',true),'')='*'
             OR (NULLIF(current_setting('app.branch_scope',true),'') IS NOT NULL
             AND branch_id::text=ANY(string_to_array(current_setting('app.branch_scope',true),','))))
          WITH CHECK (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope',true),'')='*'
             OR (NULLIF(current_setting('app.branch_scope',true),'') IS NOT NULL
             AND branch_id::text=ANY(string_to_array(current_setting('app.branch_scope',true),','))))
        """)
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.hr_onboarding_tasks TO {policy_roles}")
        sequence=bind.execute(sa.text("SELECT pg_get_serial_sequence('public.hr_onboarding_tasks','id')")).scalar_one_or_none()
        if sequence:
            op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO {policy_roles}")


def downgrade():
    bind=op.get_bind()
    if bind.dialect.name=="postgresql":
        op.execute("DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.hr_onboarding_tasks")
        op.execute("DROP POLICY IF EXISTS onecore_tenant_scope ON public.hr_onboarding_tasks")
    op.drop_table("hr_onboarding_tasks")
