"""Student service, departmental clearance, graduation and transcript lifecycle.

Revision ID: 0171_education_student_lifecycle
Revises: 0170_education_examinations
"""
from alembic import op
import sqlalchemy as sa

revision = "0171_education_student_lifecycle"
down_revision = "0170_education_examinations"
branch_labels = None
depends_on = None

TABLES = [
    "education_transcripts",
    "education_graduation_applications",
    "education_departmental_clearances",
    "education_student_service_requests",
]

def _secure(table):
    op.create_index(f"ix_{table}_organization_id", table, ["organization_id"])
    op.create_index(f"ix_{table}_branch_id", table, ["branch_id"])
    indexed_columns = {
        "education_student_service_requests": ("student_id", "department_id"),
        "education_departmental_clearances": ("student_id", "department_id"),
        "education_graduation_applications": ("student_id",),
        "education_transcripts": ("student_id",),
    }
    for column in indexed_columns[table]:
        op.create_index(f"ix_{table}_{column}", table, [column])
    if table == "education_transcripts":
        op.create_index(
            "ix_education_transcript_org_student",
            table,
            ["organization_id", "student_id"],
        )
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    roles = [r[0] for r in bind.execute(sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('onecore_api','onecore_ci_runtime')")).all()]
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
    if roles:
        role_sql = ", ".join('"' + r.replace('"', '""') + '"' for r in roles)
        op.execute(f"CREATE POLICY onecore_tenant_scope ON public.{table} FOR ALL TO {role_sql} USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint) WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)")
        op.execute(f"""CREATE POLICY onecore_branch_scope_restrictive ON public.{table} AS RESTRICTIVE FOR ALL TO {role_sql}
            USING (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope', true), '') = '*' OR
                   (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL AND
                    branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ','))))
            WITH CHECK (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope', true), '') = '*' OR
                        (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL AND
                         branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ','))))""")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.{table} TO {role_sql}")
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO {role_sql}")

def upgrade():
    op.add_column("education_departments", sa.Column("head_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.create_index("ix_education_departments_head_user_id", "education_departments", ["head_user_id"])
    op.create_table(
        "education_student_service_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id", ondelete="RESTRICT")),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("department_id", sa.Integer(), sa.ForeignKey("education_departments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("subject", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="submitted"),
        sa.Column("assigned_to", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("resolution", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("resolved_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('submitted','assigned','in_review','awaiting_student','approved','rejected','resolved','withdrawn')", name="ck_education_service_request_status"),
    )
    op.create_index("ix_education_service_request_org_student", "education_student_service_requests", ["organization_id","student_id","created_at"])
    op.create_index("ix_education_service_request_org_department", "education_student_service_requests", ["organization_id","department_id","status"])
    op.create_table(
        "education_departmental_clearances",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id", ondelete="RESTRICT")),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("department_id", sa.Integer(), sa.ForeignKey("education_departments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("clearance_type", sa.String(16), nullable=False, server_default="departmental"),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("requested_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("reason", sa.String(1200), nullable=False, server_default=""),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id","student_id","department_id","clearance_type",name="uq_education_student_department_clearance"),
        sa.CheckConstraint("status IN ('pending','approved','rejected','waived')", name="ck_education_clearance_status"),
        sa.CheckConstraint("clearance_type IN ('departmental','graduation')", name="ck_education_clearance_type"),
    )
    op.create_index("ix_education_clearance_org_status", "education_departmental_clearances", ["organization_id","status","clearance_type"])
    op.create_table(
        "education_graduation_applications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id", ondelete="RESTRICT")),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("academic_year_id", sa.Integer(), sa.ForeignKey("education_academic_years.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="submitted"),
        sa.Column("eligibility_snapshot", sa.JSON(), nullable=False),
        sa.Column("decision_reason", sa.String(1200), nullable=False, server_default=""),
        sa.Column("requested_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("award_approved_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("organization_id","student_id","academic_year_id",name="uq_education_graduation_student_year"),
        sa.CheckConstraint("status IN ('submitted','eligibility_review','awaiting_clearance','approved','rejected','awarded')", name="ck_education_graduation_status"),
    )
    op.create_index("ix_education_graduation_org_status", "education_graduation_applications", ["organization_id","status"])
    op.create_table(
        "education_transcripts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id", ondelete="RESTRICT")),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("graduation_application_id", sa.Integer(), sa.ForeignKey("education_graduation_applications.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("serial_number", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="issued"),
        sa.Column("academic_snapshot", sa.JSON(), nullable=False),
        sa.Column("issued_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("revoked_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("revoked_reason", sa.String(1200), nullable=False, server_default=""),
        sa.UniqueConstraint("organization_id","serial_number",name="uq_education_transcript_org_serial"),
        sa.UniqueConstraint("organization_id","student_id","graduation_application_id",name="uq_education_transcript_student_award"),
        sa.CheckConstraint("status IN ('issued','revoked')", name="ck_education_transcript_status"),
    )
    for table in TABLES:
        _secure(table)

def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in TABLES:
            op.execute(f"DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.{table}")
            op.execute(f"DROP POLICY IF EXISTS onecore_tenant_scope ON public.{table}")
    for table in TABLES:
        op.drop_table(table)
    op.drop_index("ix_education_departments_head_user_id", table_name="education_departments")
    op.drop_column("education_departments", "head_user_id")
