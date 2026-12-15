"""Add platform-admin-only OneCore corporate management records."""
from alembic import op
import sqlalchemy as sa

revision = "0071_corporate_management_suite"
down_revision = ("0151_versioned_price_approval", "0164_document_lifecycle_email_purpose")
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("corporate_staff",
        sa.Column("id",sa.Integer(),primary_key=True),
        sa.Column("user_id",sa.Integer(),sa.ForeignKey("users.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("team",sa.String(32),nullable=False,server_default="sales"),
        sa.Column("job_title",sa.String(120),nullable=False,server_default=""),
        sa.Column("is_active",sa.Boolean(),nullable=False,server_default=sa.true()),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.UniqueConstraint("user_id",name="uq_corporate_staff_user_id"))
    op.create_table("corporate_leads",
        sa.Column("id",sa.Integer(),primary_key=True),sa.Column("company_name",sa.String(200),nullable=False),
        sa.Column("contact_name",sa.String(180),nullable=False),sa.Column("email",sa.String(320),nullable=False),
        sa.Column("phone",sa.String(40),nullable=False,server_default=""),sa.Column("service_interest",sa.String(160),nullable=False,server_default=""),
        sa.Column("source",sa.String(40),nullable=False,server_default="website"),sa.Column("stage",sa.String(24),nullable=False,server_default="new"),
        sa.Column("estimated_value",sa.Numeric(18,2),nullable=False,server_default="0"),sa.Column("currency",sa.String(3),nullable=False,server_default="KES"),
        sa.Column("assigned_to",sa.Integer(),sa.ForeignKey("users.id"),nullable=True),sa.Column("next_follow_up_at",sa.DateTime(timezone=True),nullable=True),
        sa.Column("notes",sa.Text(),nullable=False,server_default=""),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.CheckConstraint("stage IN ('new','qualified','proposal','negotiation','won','lost')",name="ck_corporate_lead_stage"),
        sa.CheckConstraint("estimated_value >= 0",name="ck_corporate_lead_value"))
    op.create_table("corporate_customers",
        sa.Column("id",sa.Integer(),primary_key=True),sa.Column("lead_id",sa.Integer(),sa.ForeignKey("corporate_leads.id"),nullable=True,unique=True),
        sa.Column("legal_name",sa.String(200),nullable=False),sa.Column("contact_name",sa.String(180),nullable=False,server_default=""),
        sa.Column("email",sa.String(320),nullable=False,server_default=""),sa.Column("phone",sa.String(40),nullable=False,server_default=""),
        sa.Column("country",sa.String(2),nullable=False,server_default="KE"),sa.Column("status",sa.String(24),nullable=False,server_default="prospect"),
        sa.Column("account_owner_id",sa.Integer(),sa.ForeignKey("users.id"),nullable=True),sa.Column("notes",sa.Text(),nullable=False,server_default=""),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
    op.create_table("corporate_contracts",
        sa.Column("id",sa.Integer(),primary_key=True),sa.Column("customer_id",sa.Integer(),sa.ForeignKey("corporate_customers.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("contract_number",sa.String(60),nullable=False,unique=True),sa.Column("title",sa.String(180),nullable=False),
        sa.Column("status",sa.String(24),nullable=False,server_default="draft"),sa.Column("value",sa.Numeric(18,2),nullable=False,server_default="0"),
        sa.Column("currency",sa.String(3),nullable=False,server_default="KES"),sa.Column("start_date",sa.DateTime(timezone=True),nullable=True),
        sa.Column("end_date",sa.DateTime(timezone=True),nullable=True),sa.Column("renewal_date",sa.DateTime(timezone=True),nullable=True),
        sa.Column("document_key",sa.String(500),nullable=False,server_default=""),sa.Column("terms_summary",sa.Text(),nullable=False,server_default=""),
        sa.Column("created_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.CheckConstraint("value >= 0",name="ck_corporate_contract_value"))
    op.create_table("corporate_projects",
        sa.Column("id",sa.Integer(),primary_key=True),sa.Column("customer_id",sa.Integer(),sa.ForeignKey("corporate_customers.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("contract_id",sa.Integer(),sa.ForeignKey("corporate_contracts.id"),nullable=True),sa.Column("name",sa.String(180),nullable=False),
        sa.Column("description",sa.Text(),nullable=False,server_default=""),sa.Column("status",sa.String(24),nullable=False,server_default="planned"),
        sa.Column("project_manager_id",sa.Integer(),sa.ForeignKey("users.id"),nullable=True),sa.Column("start_date",sa.DateTime(timezone=True),nullable=True),
        sa.Column("due_date",sa.DateTime(timezone=True),nullable=True),sa.Column("budget",sa.Numeric(18,2),nullable=False,server_default="0"),
        sa.Column("currency",sa.String(3),nullable=False,server_default="KES"),sa.Column("created_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('planned','active','on_hold','completed','cancelled')",name="ck_corporate_project_status"),
        sa.CheckConstraint("budget >= 0",name="ck_corporate_project_budget"))
    op.create_table("corporate_project_assignments",
        sa.Column("id",sa.Integer(),primary_key=True),sa.Column("project_id",sa.Integer(),sa.ForeignKey("corporate_projects.id",ondelete="CASCADE"),nullable=False),
        sa.Column("staff_user_id",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),sa.Column("responsibility",sa.String(120),nullable=False,server_default=""),
        sa.Column("status",sa.String(20),nullable=False,server_default="active"),sa.Column("assigned_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("assigned_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.UniqueConstraint("project_id","staff_user_id",name="uq_corporate_project_staff"))
    op.create_table("corporate_followups",
        sa.Column("id",sa.Integer(),primary_key=True),sa.Column("lead_id",sa.Integer(),sa.ForeignKey("corporate_leads.id",ondelete="CASCADE"),nullable=False),
        sa.Column("assigned_to",sa.Integer(),sa.ForeignKey("users.id"),nullable=True),sa.Column("due_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("channel",sa.String(24),nullable=False,server_default="call"),sa.Column("subject",sa.String(180),nullable=False,server_default="Lead follow-up"),
        sa.Column("status",sa.String(20),nullable=False,server_default="pending"),sa.Column("completed_at",sa.DateTime(timezone=True),nullable=True),
        sa.Column("notes",sa.Text(),nullable=False,server_default=""),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('pending','completed','cancelled')",name="ck_corporate_followup_status"))
    op.create_table("corporate_documents",
        sa.Column("id",sa.Integer(),primary_key=True),sa.Column("customer_id",sa.Integer(),sa.ForeignKey("corporate_customers.id",ondelete="CASCADE"),nullable=True),
        sa.Column("project_id",sa.Integer(),sa.ForeignKey("corporate_projects.id",ondelete="CASCADE"),nullable=True),
        sa.Column("contract_id",sa.Integer(),sa.ForeignKey("corporate_contracts.id",ondelete="CASCADE"),nullable=True),
        sa.Column("name",sa.String(180),nullable=False),sa.Column("category",sa.String(40),nullable=False,server_default="general"),
        sa.Column("private_storage_key",sa.String(500),nullable=False),sa.Column("content_type",sa.String(120),nullable=False,server_default="application/octet-stream"),
        sa.Column("uploaded_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
    for table, cols in {
        "corporate_staff":[],"corporate_leads":["email","stage","assigned_to","next_follow_up_at","created_at"],
        "corporate_customers":["email"],"corporate_contracts":["customer_id","status"],
        "corporate_projects":["customer_id","contract_id","status"],"corporate_project_assignments":["project_id","staff_user_id"],
        "corporate_followups":["lead_id","assigned_to","due_at","status"],"corporate_documents":["customer_id","project_id","contract_id"]
    }.items():
        for col in cols:
            op.create_index(f"ix_{table}_{col}",table,[col])
    op.create_index("ix_corporate_leads_stage_created","corporate_leads",["stage","created_at"])
    bind=op.get_bind()
    if bind.dialect.name=="postgresql":
        for table in ("corporate_staff","corporate_leads","corporate_customers","corporate_contracts","corporate_projects","corporate_project_assignments","corporate_followups","corporate_documents"):
            op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
            op.execute(f"""CREATE POLICY {table}_platform_admin_only ON public.{table}
                FOR ALL TO onecore_api
                USING (EXISTS (SELECT 1 FROM public.users u WHERE u.id = NULLIF(current_setting('app.user_id', true),'')::integer
                    AND u.platform_role IN ('root_superadmin','platform_admin')))
                WITH CHECK (EXISTS (SELECT 1 FROM public.users u WHERE u.id = NULLIF(current_setting('app.user_id', true),'')::integer
                    AND u.platform_role IN ('root_superadmin','platform_admin')))""")
            op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.{table} TO onecore_api")
            op.execute(f"GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO onecore_api")

def downgrade():
    bind=op.get_bind()
    if bind.dialect.name=="postgresql":
        for table in ("corporate_documents","corporate_followups","corporate_project_assignments","corporate_projects","corporate_contracts","corporate_customers","corporate_leads","corporate_staff"):
            op.execute(f"DROP POLICY IF EXISTS {table}_platform_admin_only ON public.{table}")
            op.execute(f"ALTER TABLE public.{table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_corporate_leads_stage_created",table_name="corporate_leads",if_exists=True)
    for table, cols in [
        ("corporate_documents",["customer_id","project_id","contract_id"]),
        ("corporate_followups",["lead_id","assigned_to","due_at","status"]),
        ("corporate_project_assignments",["project_id","staff_user_id"]),
        ("corporate_projects",["customer_id","contract_id","status"]),
        ("corporate_contracts",["customer_id","status"]),
        ("corporate_customers",["email"]),
        ("corporate_leads",["email","stage","assigned_to","next_follow_up_at","created_at"]),
        ("corporate_staff",["user_id"])]:
        for col in cols: op.drop_index(f"ix_{table}_{col}",table_name=table,if_exists=True)
        op.drop_table(table)
