"""Explicit registry and finance graduation gates and transcript integrity digest.

Revision ID: 0172_education_graduation_acceptance_gates
Revises: 0171_education_student_lifecycle
"""
from alembic import op
import sqlalchemy as sa

revision = "0172_education_graduation_acceptance_gates"
down_revision = "0171_education_student_lifecycle"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("education_departmental_clearances", sa.Column("registry_completed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("education_departmental_clearances", sa.Column("registry_completed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("education_transcripts", sa.Column("snapshot_sha256", sa.String(64), nullable=False, server_default=""))
    op.create_table(
        "education_finance_clearances",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id", ondelete="RESTRICT")),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("balance_snapshot", sa.Numeric(14,2), nullable=False, server_default="0.00"),
        sa.Column("verified_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("reason", sa.String(1200), nullable=False, server_default=""),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("organization_id","student_id",name="uq_education_finance_clearance_student"),
        sa.CheckConstraint("status IN ('pending','cleared','rejected')",name="ck_education_finance_clearance_status"),
    )
    op.create_index("ix_education_finance_clearances_organization_id","education_finance_clearances",["organization_id"])
    op.create_index("ix_education_finance_clearances_branch_id","education_finance_clearances",["branch_id"])
    op.create_index("ix_education_finance_clearance_org_status","education_finance_clearances",["organization_id","status"])
    op.create_index("ix_education_finance_clearances_student_id","education_finance_clearances",["student_id"])
    bind=op.get_bind()
    if bind.dialect.name=="postgresql":
        roles=[r[0] for r in bind.execute(sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('onecore_api','onecore_ci_runtime')")).all()]
        op.execute("ALTER TABLE public.education_finance_clearances ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.education_finance_clearances FORCE ROW LEVEL SECURITY")
        if roles:
            role_sql=", ".join('"'+r.replace('"','""')+'"' for r in roles)
            op.execute(f"CREATE POLICY onecore_tenant_scope ON public.education_finance_clearances FOR ALL TO {role_sql} USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint) WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)")
            op.execute(f"""CREATE POLICY onecore_branch_scope_restrictive ON public.education_finance_clearances AS RESTRICTIVE FOR ALL TO {role_sql}
                USING (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope', true), '') = '*' OR
                       (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ','))))
                WITH CHECK (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope', true), '') = '*' OR
                            (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ','))))""")
            op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.education_finance_clearances TO {role_sql}")
            op.execute(f"GRANT USAGE, SELECT ON SEQUENCE public.education_finance_clearances_id_seq TO {role_sql}")

def downgrade():
    bind=op.get_bind()
    if bind.dialect.name=="postgresql":
        op.execute("DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.education_finance_clearances")
        op.execute("DROP POLICY IF EXISTS onecore_tenant_scope ON public.education_finance_clearances")
    op.drop_index("ix_education_finance_clearances_student_id", table_name="education_finance_clearances")
    op.drop_table("education_finance_clearances")
    op.drop_column("education_transcripts","snapshot_sha256")
    op.drop_column("education_departmental_clearances","registry_completed_at")
    op.drop_column("education_departmental_clearances","registry_completed_by")
