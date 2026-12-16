"""University academic years, curriculum, delivery, attendance and progression.

Revision ID: 0167_education_academic_management
Revises: 0166_education_applicant_documents
"""
from alembic import op
import sqlalchemy as sa

revision = "0167_education_academic_management"
down_revision = "0166_education_applicant_documents"
branch_labels = None
depends_on = None

TABLES = [
    "education_progression_records", "education_attendance_records",
    "education_attendance_sessions", "education_course_registrations",
    "education_lecturer_assignments", "education_unit_prerequisites",
    "education_curriculum_units", "education_curricula", "education_units",
    "education_semesters", "education_academic_years",
]
INDEX_COLUMNS = {
    "education_semesters": ["academic_year_id"],
    "education_units": ["department_id"],
    "education_curricula": ["programme_id"],
    "education_curriculum_units": ["curriculum_id", "unit_id"],
    "education_unit_prerequisites": ["unit_id", "prerequisite_unit_id"],
    "education_lecturer_assignments": ["semester_id", "unit_id", "lecturer_user_id"],
    "education_course_registrations": ["student_id", "semester_id", "unit_id"],
    "education_attendance_sessions": ["semester_id", "unit_id"],
    "education_attendance_records": ["session_id", "student_id"],
    "education_progression_records": ["student_id"],
}

def _tenant_columns():
    return [
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
    ]

def _branch_columns():
    return [sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True)]

def upgrade():
    op.create_table("education_academic_years", *_tenant_columns(), *_branch_columns(),
        sa.Column("code",sa.String(32),nullable=False), sa.Column("name",sa.String(120),nullable=False),
        sa.Column("start_date",sa.Date(),nullable=False), sa.Column("end_date",sa.Date(),nullable=False),
        sa.Column("status",sa.String(16),server_default="planned",nullable=False),
        sa.Column("created_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("organization_id","code",name="uq_education_academic_year_org_code"),
        sa.CheckConstraint("end_date > start_date",name="ck_education_academic_year_dates"),
        sa.CheckConstraint("status IN ('planned','active','closed')",name="ck_education_academic_year_status"))
    op.create_table("education_semesters", *_tenant_columns(), *_branch_columns(),
        sa.Column("academic_year_id",sa.Integer(),sa.ForeignKey("education_academic_years.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("code",sa.String(32),nullable=False),sa.Column("name",sa.String(120),nullable=False),
        sa.Column("start_date",sa.Date(),nullable=False),sa.Column("end_date",sa.Date(),nullable=False),
        sa.Column("status",sa.String(16),server_default="planned",nullable=False),
        sa.Column("created_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("organization_id","academic_year_id","code",name="uq_education_semester_year_code"),
        sa.CheckConstraint("end_date > start_date",name="ck_education_semester_dates"),
        sa.CheckConstraint("status IN ('planned','open','closed')",name="ck_education_semester_status"))
    op.create_table("education_units", *_tenant_columns(), *_branch_columns(),
        sa.Column("department_id",sa.Integer(),sa.ForeignKey("education_departments.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("code",sa.String(40),nullable=False),sa.Column("name",sa.String(220),nullable=False),
        sa.Column("description",sa.Text(),server_default="",nullable=False),sa.Column("credit_value",sa.Integer(),nullable=False),
        sa.Column("is_active",sa.Boolean(),server_default=sa.true(),nullable=False),
        sa.Column("created_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("organization_id","code",name="uq_education_unit_org_code"),
        sa.CheckConstraint("credit_value > 0",name="ck_education_unit_credit_positive"))
    op.create_table("education_curricula", *_tenant_columns(), *_branch_columns(),
        sa.Column("programme_id",sa.Integer(),sa.ForeignKey("education_programmes.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("code",sa.String(40),nullable=False),sa.Column("name",sa.String(180),nullable=False),
        sa.Column("level",sa.Integer(),nullable=False),sa.Column("is_active",sa.Boolean(),server_default=sa.true(),nullable=False),
        sa.Column("created_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("organization_id","code",name="uq_education_curriculum_org_code"),
        sa.CheckConstraint("level >= 1",name="ck_education_curriculum_level"))
    op.create_table("education_curriculum_units", *_tenant_columns(), *_branch_columns(),
        sa.Column("curriculum_id",sa.Integer(),sa.ForeignKey("education_curricula.id",ondelete="CASCADE"),nullable=False),
        sa.Column("unit_id",sa.Integer(),sa.ForeignKey("education_units.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("semester_number",sa.Integer(),nullable=False),sa.Column("is_compulsory",sa.Boolean(),server_default=sa.true(),nullable=False),
        sa.UniqueConstraint("organization_id","curriculum_id","unit_id",name="uq_education_curriculum_unit"),
        sa.CheckConstraint("semester_number >= 1",name="ck_education_curriculum_semester_number"))
    op.create_table("education_unit_prerequisites", *_tenant_columns(),
        sa.Column("unit_id",sa.Integer(),sa.ForeignKey("education_units.id",ondelete="CASCADE"),nullable=False),
        sa.Column("prerequisite_unit_id",sa.Integer(),sa.ForeignKey("education_units.id",ondelete="RESTRICT"),nullable=False),
        sa.UniqueConstraint("organization_id","unit_id","prerequisite_unit_id",name="uq_education_unit_prerequisite"),
        sa.CheckConstraint("unit_id <> prerequisite_unit_id",name="ck_education_unit_not_own_prerequisite"))
    op.create_table("education_lecturer_assignments", *_tenant_columns(), *_branch_columns(),
        sa.Column("semester_id",sa.Integer(),sa.ForeignKey("education_semesters.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("unit_id",sa.Integer(),sa.ForeignKey("education_units.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("lecturer_user_id",sa.Integer(),sa.ForeignKey("users.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("assigned_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("organization_id","semester_id","unit_id","lecturer_user_id",name="uq_education_lecturer_unit_assignment"))
    op.create_table("education_course_registrations", *_tenant_columns(), *_branch_columns(),
        sa.Column("student_id",sa.Integer(),sa.ForeignKey("education_students.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("semester_id",sa.Integer(),sa.ForeignKey("education_semesters.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("unit_id",sa.Integer(),sa.ForeignKey("education_units.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("status",sa.String(16),server_default="registered",nullable=False),
        sa.Column("registered_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("organization_id","student_id","semester_id","unit_id",name="uq_education_course_registration"),
        sa.CheckConstraint("status IN ('registered','dropped','completed','failed')",name="ck_education_course_registration_status"))
    op.create_table("education_attendance_sessions", *_tenant_columns(), *_branch_columns(),
        sa.Column("semester_id",sa.Integer(),sa.ForeignKey("education_semesters.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("unit_id",sa.Integer(),sa.ForeignKey("education_units.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("session_date",sa.Date(),nullable=False),sa.Column("session_code",sa.String(32),nullable=False),
        sa.Column("topic",sa.String(240),server_default="",nullable=False),
        sa.Column("created_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("organization_id","semester_id","unit_id","session_date","session_code",name="uq_education_attendance_session"))
    op.create_table("education_attendance_records", *_tenant_columns(), *_branch_columns(),
        sa.Column("session_id",sa.Integer(),sa.ForeignKey("education_attendance_sessions.id",ondelete="CASCADE"),nullable=False),
        sa.Column("student_id",sa.Integer(),sa.ForeignKey("education_students.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("status",sa.String(16),nullable=False),sa.Column("marked_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("marked_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("organization_id","session_id","student_id",name="uq_education_attendance_student_session"),
        sa.CheckConstraint("status IN ('present','absent','late','excused')",name="ck_education_attendance_status"))
    op.create_table("education_progression_records", *_tenant_columns(), *_branch_columns(),
        sa.Column("student_id",sa.Integer(),sa.ForeignKey("education_students.id",ondelete="RESTRICT"),nullable=False),
        sa.Column("from_level",sa.Integer(),nullable=False),sa.Column("to_level",sa.Integer(),nullable=False),
        sa.Column("status",sa.String(16),server_default="proposed",nullable=False),
        sa.Column("reason",sa.String(1200),nullable=False),
        sa.Column("proposed_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("decided_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=True),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.CheckConstraint("to_level > from_level",name="ck_education_progression_level"),
        sa.CheckConstraint("status IN ('proposed','approved','rejected')",name="ck_education_progression_status"))

    for table in TABLES:
        op.create_index(f"ix_{table}_organization_id",table,["organization_id"])
        if table != "education_unit_prerequisites":
            op.create_index(f"ix_{table}_branch_id",table,["branch_id"])
        for column in INDEX_COLUMNS.get(table, []):
            op.create_index(f"ix_{table}_{column}",table,[column])
        bind=op.get_bind()
        if bind.dialect.name=="postgresql":
            roles=[r[0] for r in bind.execute(sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('onecore_api','onecore_ci_runtime')")).all()]
            op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
            if roles:
                role_sql=", ".join('"'+r.replace('"','""')+'"' for r in roles)
                op.execute(f"CREATE POLICY onecore_tenant_scope ON public.{table} FOR ALL TO {role_sql} USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint) WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)")
                if table != "education_unit_prerequisites":
                    op.execute(f"CREATE POLICY onecore_branch_scope_restrictive ON public.{table} AS RESTRICTIVE FOR ALL TO {role_sql} USING (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope', true), '') = '*' OR (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ',')))) WITH CHECK (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope', true), '') = '*' OR (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ','))))")
                op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.{table} TO {role_sql}")
                op.execute(f"GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO {role_sql}")

def downgrade():
    bind=op.get_bind()
    if bind.dialect.name=="postgresql":
        for table in TABLES:
            op.execute(f"DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.{table}")
            op.execute(f"DROP POLICY IF EXISTS onecore_tenant_scope ON public.{table}")
    for table in TABLES:
        op.drop_index(f"ix_{table}_branch_id",table_name=table) if table != "education_unit_prerequisites" else None
        for column in INDEX_COLUMNS.get(table, []):
            op.drop_index(f"ix_{table}_{column}",table_name=table)
        op.drop_index(f"ix_{table}_organization_id",table_name=table)
    for table in TABLES:
        op.drop_table(table)
