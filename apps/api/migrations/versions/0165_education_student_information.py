"""Add tenant-scoped higher-education departments, programmes, applicants and students.

Revision ID: 0165_education_student_information
Revises: 0164_document_lifecycle_email_purpose
"""
from alembic import op
import sqlalchemy as sa


revision = "0165_education_student_information"
down_revision = "0164_document_lifecycle_email_purpose"
branch_labels = None
depends_on = None


def _runtime_policy_roles(bind):
    roles = set(bind.execute(sa.text("""
        SELECT rolname FROM pg_roles
        WHERE rolname IN ('onecore_api', 'onecore_ci_runtime')
    """)).scalars().all())
    if "onecore_api" not in roles:
        raise RuntimeError("onecore_api role must exist before Education Management RLS migration")
    return ", ".join('"' + role.replace('"', '""') + '"' for role in sorted(roles))


def _apply_tenant_and_branch_rls(bind, table_name, policy_roles):
    quoted = '"' + table_name.replace('"', '""') + '"'
    op.execute(f"ALTER TABLE public.{quoted} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{quoted} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY onecore_tenant_scope ON public.{quoted}
        FOR ALL TO {policy_roles}
        USING (
            organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint
        )
    """)
    op.execute(f"""
        CREATE POLICY onecore_branch_scope_restrictive ON public.{quoted}
        AS RESTRICTIVE FOR ALL TO {policy_roles}
        USING (
            branch_id IS NULL
            OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
            OR (
                NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ','))
            )
        )
        WITH CHECK (
            branch_id IS NULL
            OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
            OR (
                NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ','))
            )
        )
    """)


def upgrade():
    op.create_table(
        "education_departments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(length=36), sa.ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("parent_department_id", sa.Integer(), sa.ForeignKey("education_departments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "code", name="uq_education_department_org_code"),
    )
    op.create_index("ix_education_departments_organization_id", "education_departments", ["organization_id"])
    op.create_index("ix_education_departments_branch_id", "education_departments", ["branch_id"])
    op.create_index("ix_education_departments_parent_department_id", "education_departments", ["parent_department_id"])
    op.create_index("ix_education_department_org_active", "education_departments", ["organization_id", "is_active"])

    op.create_table(
        "education_programmes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(length=36), sa.ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("department_id", sa.Integer(), sa.ForeignKey("education_departments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("award_type", sa.String(length=32), nullable=False),
        sa.Column("study_mode", sa.String(length=24), nullable=False, server_default="full_time"),
        sa.Column("duration_value", sa.Integer(), nullable=False, server_default="4"),
        sa.Column("duration_unit", sa.String(length=16), nullable=False, server_default="years"),
        sa.Column("total_credits", sa.Numeric(9, 2), nullable=True),
        sa.Column("admission_requirements", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "code", name="uq_education_programme_org_code"),
        sa.CheckConstraint("award_type IN ('certificate','diploma','bachelor','postgraduate_diploma','masters','doctorate','other')", name="ck_education_programme_award_type"),
        sa.CheckConstraint("study_mode IN ('full_time','part_time','distance','online','blended')", name="ck_education_programme_study_mode"),
        sa.CheckConstraint("duration_value > 0", name="ck_education_programme_duration_positive"),
        sa.CheckConstraint("duration_unit IN ('years','semesters','terms')", name="ck_education_programme_duration_unit"),
    )
    op.create_index("ix_education_programmes_organization_id", "education_programmes", ["organization_id"])
    op.create_index("ix_education_programmes_branch_id", "education_programmes", ["branch_id"])
    op.create_index("ix_education_programmes_department_id", "education_programmes", ["department_id"])
    op.create_index("ix_education_programme_org_department", "education_programmes", ["organization_id", "department_id"])

    op.create_table(
        "education_applicants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(length=36), sa.ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("programme_id", sa.Integer(), sa.ForeignKey("education_programmes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("application_number", sa.String(length=48), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("middle_name", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("nationality", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("intake_code", sa.String(length=40), nullable=False),
        sa.Column("academic_year", sa.Integer(), nullable=False),
        sa.Column("study_mode", sa.String(length=24), nullable=False, server_default="full_time"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("application_data", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("decision_reason", sa.String(length=1200), nullable=False, server_default=""),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "application_number", name="uq_education_applicant_org_number"),
        sa.CheckConstraint("status IN ('draft','submitted','under_review','information_requested','approved','rejected','waitlisted','withdrawn','enrolled')", name="ck_education_applicant_status"),
    )
    op.create_index("ix_education_applicants_organization_id", "education_applicants", ["organization_id"])
    op.create_index("ix_education_applicants_branch_id", "education_applicants", ["branch_id"])
    op.create_index("ix_education_applicants_programme_id", "education_applicants", ["programme_id"])
    op.create_index("ix_education_applicant_org_programme_status", "education_applicants", ["organization_id", "programme_id", "status"])
    op.create_index("ix_education_applicant_org_email", "education_applicants", ["organization_id", "email"])

    op.create_table(
        "education_students",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(length=36), sa.ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("programme_id", sa.Integer(), sa.ForeignKey("education_programmes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("department_id", sa.Integer(), sa.ForeignKey("education_departments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("applicant_id", sa.Integer(), sa.ForeignKey("education_applicants.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("student_number", sa.String(length=48), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("middle_name", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("intake_code", sa.String(length=40), nullable=False),
        sa.Column("admission_year", sa.Integer(), nullable=False),
        sa.Column("current_level", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="active"),
        sa.Column("profile_data", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "student_number", name="uq_education_student_org_number"),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_education_student_org_user"),
        sa.UniqueConstraint("organization_id", "applicant_id", name="uq_education_student_org_applicant"),
        sa.CheckConstraint("status IN ('active','deferred','suspended','withdrawn','completed','graduated')", name="ck_education_student_status"),
        sa.CheckConstraint("current_level >= 1", name="ck_education_student_level_positive"),
    )
    op.create_index("ix_education_students_organization_id", "education_students", ["organization_id"])
    op.create_index("ix_education_students_branch_id", "education_students", ["branch_id"])
    op.create_index("ix_education_students_programme_id", "education_students", ["programme_id"])
    op.create_index("ix_education_students_department_id", "education_students", ["department_id"])
    op.create_index("ix_education_students_user_id", "education_students", ["user_id"])
    op.create_index("ix_education_student_org_programme_status", "education_students", ["organization_id", "programme_id", "status"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        policy_roles = _runtime_policy_roles(bind)
        for table in ("education_departments", "education_programmes", "education_applicants", "education_students"):
            _apply_tenant_and_branch_rls(bind, table, policy_roles)
            op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{table} TO {policy_roles}")
            op.execute(f"GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO {policy_roles}")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in ("education_students", "education_applicants", "education_programmes", "education_departments"):
            op.execute(f"DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.{table}")
            op.execute(f"DROP POLICY IF EXISTS onecore_tenant_scope ON public.{table}")
    op.drop_index("ix_education_student_org_programme_status", table_name="education_students")
    op.drop_index("ix_education_students_user_id", table_name="education_students")
    op.drop_index("ix_education_students_department_id", table_name="education_students")
    op.drop_index("ix_education_students_programme_id", table_name="education_students")
    op.drop_index("ix_education_students_branch_id", table_name="education_students")
    op.drop_index("ix_education_students_organization_id", table_name="education_students")
    op.drop_table("education_students")
    op.drop_index("ix_education_applicant_org_email", table_name="education_applicants")
    op.drop_index("ix_education_applicant_org_programme_status", table_name="education_applicants")
    op.drop_index("ix_education_applicants_programme_id", table_name="education_applicants")
    op.drop_index("ix_education_applicants_branch_id", table_name="education_applicants")
    op.drop_index("ix_education_applicants_organization_id", table_name="education_applicants")
    op.drop_table("education_applicants")
    op.drop_index("ix_education_programme_org_department", table_name="education_programmes")
    op.drop_index("ix_education_programmes_department_id", table_name="education_programmes")
    op.drop_index("ix_education_programmes_branch_id", table_name="education_programmes")
    op.drop_index("ix_education_programmes_organization_id", table_name="education_programmes")
    op.drop_table("education_programmes")
    op.drop_index("ix_education_department_org_active", table_name="education_departments")
    op.drop_index("ix_education_departments_parent_department_id", table_name="education_departments")
    op.drop_index("ix_education_departments_branch_id", table_name="education_departments")
    op.drop_index("ix_education_departments_organization_id", table_name="education_departments")
    op.drop_table("education_departments")
