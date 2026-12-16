"""Tenant- and branch-isolated university examination lifecycle.

Revision ID: 0170_education_examinations
Revises: 0167_education_academic_management
"""
from alembic import op
import sqlalchemy as sa

revision = "0170_education_examinations"
down_revision = "0169_education_curriculum_unit_author"
branch_labels = None
depends_on = None

TABLES = [
    "education_published_results", "education_assessment_marks",
    "education_assessments", "education_exam_registrations", "education_exams",
]

def _tenant():
    return [
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True),
    ]

def _secure(table):
    op.create_index(f"ix_{table}_organization_id", table, ["organization_id"])
    op.create_index(f"ix_{table}_branch_id", table, ["branch_id"])
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    roles = [r[0] for r in bind.execute(sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('onecore_api','onecore_ci_runtime')")).all()]
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
    if roles:
        role_sql = ", ".join('"' + r.replace('"', '""') + '"' for r in roles)
        op.execute(f"CREATE POLICY onecore_tenant_scope ON public.{table} FOR ALL TO {role_sql} USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint) WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)")
        op.execute(f"CREATE POLICY onecore_branch_scope_restrictive ON public.{table} AS RESTRICTIVE FOR ALL TO {role_sql} USING (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope', true), '') = '*' OR (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ',')))) WITH CHECK (branch_id IS NULL OR NULLIF(current_setting('app.branch_scope', true), '') = '*' OR (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ','))))")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.{table} TO {role_sql}")
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO {role_sql}")

def upgrade():
    op.create_table("education_exams", *_tenant(),
        sa.Column("semester_id", sa.Integer(), sa.ForeignKey("education_semesters.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("unit_id", sa.Integer(), sa.ForeignKey("education_units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(48), nullable=False), sa.Column("name", sa.String(180), nullable=False),
        sa.Column("exam_date", sa.DateTime(timezone=True)), sa.Column("registration_opens_at", sa.DateTime(timezone=True)),
        sa.Column("registration_closes_at", sa.DateTime(timezone=True)),
        sa.Column("minimum_attendance_percent", sa.Integer(), server_default="75", nullable=False),
        sa.Column("status", sa.String(24), server_default="draft", nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("published_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "code", name="uq_education_exam_org_code"),
        sa.CheckConstraint("status IN ('draft','registration_open','registration_closed','in_progress','marking','moderation','published','cancelled')", name="ck_education_exam_status"),
        sa.CheckConstraint("minimum_attendance_percent >= 0 AND minimum_attendance_percent <= 100", name="ck_education_exam_attendance"))
    op.create_index("ix_education_exam_org_semester_unit", "education_exams", ["organization_id", "semester_id", "unit_id"])

    op.create_table("education_exam_registrations", *_tenant(),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("education_exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False), sa.Column("eligibility_reason", sa.String(1200), server_default="", nullable=False),
        sa.Column("attendance_percent", sa.Integer(), server_default="0", nullable=False),
        sa.Column("override_reason", sa.String(1200), server_default="", nullable=False),
        sa.Column("registered_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "exam_id", "student_id", name="uq_education_exam_candidate"),
        sa.CheckConstraint("status IN ('eligible','ineligible','approved_override','withdrawn')", name="ck_education_exam_registration_status"),
        sa.CheckConstraint("attendance_percent >= 0 AND attendance_percent <= 100", name="ck_education_exam_registration_attendance"))
    op.create_index("ix_education_exam_registration_org_exam_status", "education_exam_registrations", ["organization_id", "exam_id", "status"])

    op.create_table("education_assessments", *_tenant(),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("education_exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(32), nullable=False), sa.Column("name", sa.String(160), nullable=False),
        sa.Column("maximum_score", sa.Numeric(8, 2), nullable=False), sa.Column("weight_percent", sa.Numeric(6, 2), nullable=False),
        sa.Column("status", sa.String(24), server_default="draft", nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "exam_id", "code", name="uq_education_assessment_code"),
        sa.CheckConstraint("maximum_score > 0", name="ck_education_assessment_max_score"),
        sa.CheckConstraint("weight_percent > 0 AND weight_percent <= 100", name="ck_education_assessment_weight"),
        sa.CheckConstraint("status IN ('draft','open','marking_closed','moderation','approved')", name="ck_education_assessment_status"))

    op.create_table("education_assessment_marks", *_tenant(),
        sa.Column("assessment_id", sa.Integer(), sa.ForeignKey("education_assessments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("score", sa.Numeric(8, 2), nullable=False), sa.Column("feedback", sa.String(1200), server_default="", nullable=False),
        sa.Column("moderation_status", sa.String(16), server_default="pending", nullable=False),
        sa.Column("moderation_reason", sa.String(1200), server_default="", nullable=False),
        sa.Column("marked_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("moderated_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("marked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("moderated_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("organization_id", "assessment_id", "student_id", name="uq_education_assessment_student_mark"),
        sa.CheckConstraint("score >= 0", name="ck_education_assessment_mark_nonnegative"),
        sa.CheckConstraint("moderation_status IN ('pending','approved','rejected')", name="ck_education_assessment_moderation"))
    op.create_index("ix_education_assessment_mark_org_status", "education_assessment_marks", ["organization_id", "moderation_status"])

    op.create_table("education_published_results", *_tenant(),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("education_exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("education_students.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("total_score", sa.Numeric(6, 2), nullable=False), sa.Column("grade", sa.String(8), nullable=False),
        sa.Column("remarks", sa.String(32), nullable=False), sa.Column("status", sa.String(16), server_default="published", nullable=False),
        sa.Column("published_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "exam_id", "student_id", name="uq_education_published_exam_result"),
        sa.CheckConstraint("total_score >= 0 AND total_score <= 100", name="ck_education_published_result_score"),
        sa.CheckConstraint("status IN ('published','withheld','superseded')", name="ck_education_published_result_status"))

    for table in TABLES:
        _secure(table)

def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in TABLES:
            op.execute(f"DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.{table}")
            op.execute(f"DROP POLICY IF EXISTS onecore_tenant_scope ON public.{table}")
    for table in TABLES:
        op.drop_index(f"ix_{table}_organization_id", table_name=table)
        op.drop_index(f"ix_{table}_branch_id", table_name=table)
    op.drop_index("ix_education_exam_org_semester_unit", table_name="education_exams")
    op.drop_index("ix_education_exam_registration_org_exam_status", table_name="education_exam_registrations")
    op.drop_index("ix_education_assessment_mark_org_status", table_name="education_assessment_marks")
    for table in TABLES:
        op.drop_table(table)
