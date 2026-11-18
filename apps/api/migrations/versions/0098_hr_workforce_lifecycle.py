"""Create tenant-scoped HR lifecycle and compliance workflow records.

Revision ID: 0098_hr_workforce_lifecycle
Revises: 0097_immutable_audit_events
"""
from alembic import op
import sqlalchemy as sa

revision = "0098_hr_workforce_lifecycle"
down_revision = "0097_immutable_audit_events"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "hr_workforce_records",
        sa.Column("id",sa.Integer(),primary_key=True),
        sa.Column("organization_id",sa.Integer(),sa.ForeignKey("organizations.id"),nullable=False),
        sa.Column("branch_id",sa.String(),sa.ForeignKey("branches.id"),nullable=True),
        sa.Column("employee_id",sa.Integer(),sa.ForeignKey("hr_employees.id"),nullable=True),
        sa.Column("record_type",sa.String(40),nullable=False),
        sa.Column("title",sa.String(180),nullable=False),
        sa.Column("status",sa.String(32),nullable=False,server_default="draft"),
        sa.Column("payload",sa.JSON(),nullable=False,server_default=sa.text("'{}'")),
        sa.Column("employee_visible",sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.Column("created_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("updated_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
    )
    op.create_index("ix_hr_workforce_records_organization_id","hr_workforce_records",["organization_id"])
    op.create_index("ix_hr_workforce_records_branch_id","hr_workforce_records",["branch_id"])
    op.create_index("ix_hr_workforce_records_employee_id","hr_workforce_records",["employee_id"])
    op.create_index("ix_hr_workforce_records_record_type","hr_workforce_records",["record_type"])
    op.create_index("ix_hr_workforce_records_status","hr_workforce_records",["status"])
    op.create_index("ix_hr_workforce_org_type_status","hr_workforce_records",["organization_id","record_type","status"])
    op.create_index("ix_hr_workforce_employee_type","hr_workforce_records",["employee_id","record_type"])
    bind=op.get_bind()
    if bind.dialect.name=="postgresql":
        roles=bind.execute(sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('onecore_api','onecore_ci_runtime')")).scalars().all()
        if "onecore_api" not in roles: raise RuntimeError("onecore_api role must exist before HR workforce migration")
        policy_roles=", ".join('"'+r.replace('"','""')+'"' for r in roles)
        op.execute("ALTER TABLE public.hr_workforce_records ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.hr_workforce_records FORCE ROW LEVEL SECURITY")
        op.execute(f"""
          CREATE POLICY onecore_tenant_scope ON public.hr_workforce_records
          FOR ALL TO {policy_roles}
          USING (organization_id = NULLIF(current_setting('app.organization_id',true),'')::bigint)
          WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id',true),'')::bigint)
        """)
        op.execute(f"""
          CREATE POLICY onecore_branch_scope_restrictive ON public.hr_workforce_records
          AS RESTRICTIVE FOR ALL TO {policy_roles}
          USING (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope',true),'')='*'
             OR (NULLIF(current_setting('app.branch_scope',true),'') IS NOT NULL
             AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope',true),','))))
          WITH CHECK (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope',true),'')='*'
             OR (NULLIF(current_setting('app.branch_scope',true),'') IS NOT NULL
             AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope',true),','))))
        """)
        op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON public.hr_workforce_records TO onecore_api")
        seq=bind.execute(sa.text("SELECT pg_get_serial_sequence('public.hr_workforce_records','id')")).scalar_one_or_none()
        if seq: op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {seq} TO onecore_api")

def downgrade():
    bind=op.get_bind()
    if bind.dialect.name=="postgresql":
        op.execute("DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.hr_workforce_records")
        op.execute("DROP POLICY IF EXISTS onecore_tenant_scope ON public.hr_workforce_records")
    op.drop_table("hr_workforce_records")
