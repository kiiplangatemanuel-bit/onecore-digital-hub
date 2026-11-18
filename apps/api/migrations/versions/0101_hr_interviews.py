"""Create structured interview scheduling and independent evaluation records.

Revision ID: 0101_hr_interviews
Revises: 0100_restrict_audit_definer_execution
"""
from alembic import op
import sqlalchemy as sa

revision = "0101_hr_interviews"
down_revision = "0100_restrict_audit_definer_execution"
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
        raise RuntimeError("onecore_api role must exist before HR interview migration")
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
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.{table} TO {policy_roles}")
    sequence = bind.execute(sa.text(
        f"SELECT pg_get_serial_sequence('public.{table}','id')"
    )).scalar_one_or_none()
    if sequence:
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO {policy_roles}")


def upgrade():
    op.create_table(
        "hr_interviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("candidate_record_id", sa.Integer(), sa.ForeignKey("hr_workforce_records.id"), nullable=False),
        sa.Column("stage", sa.String(32), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone_name", sa.String(80), nullable=False),
        sa.Column("location", sa.String(240), nullable=False, server_default=""),
        sa.Column("meeting_url", sa.String(1000), nullable=False, server_default=""),
        sa.Column("status", sa.String(24), nullable=False, server_default="scheduled"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("ends_at > starts_at", name="ck_hr_interview_positive_duration"),
    )
    op.create_index("ix_hr_interviews_organization_id", "hr_interviews", ["organization_id"])
    op.create_index("ix_hr_interviews_branch_id", "hr_interviews", ["branch_id"])
    op.create_index("ix_hr_interviews_candidate_record_id", "hr_interviews", ["candidate_record_id"])
    op.create_index("ix_hr_interviews_status", "hr_interviews", ["status"])
    op.create_index("ix_hr_interview_candidate_time", "hr_interviews", ["organization_id", "candidate_record_id", "starts_at", "ends_at"])
    op.create_index("ix_hr_interview_branch_time", "hr_interviews", ["organization_id", "branch_id", "starts_at", "ends_at"])

    op.create_table(
        "hr_interview_panelists",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("interview_id", sa.Integer(), sa.ForeignKey("hr_interviews.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("invitation_status", sa.String(24), nullable=False, server_default="invited"),
        sa.Column("attendance_status", sa.String(24), nullable=False, server_default="unknown"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("interview_id", "user_id", name="uq_hr_interview_panelist"),
    )
    op.create_index("ix_hr_interview_panelists_organization_id", "hr_interview_panelists", ["organization_id"])
    op.create_index("ix_hr_interview_panelists_branch_id", "hr_interview_panelists", ["branch_id"])
    op.create_index("ix_hr_interview_panelists_interview_id", "hr_interview_panelists", ["interview_id"])
    op.create_index("ix_hr_interview_panelists_user_id", "hr_interview_panelists", ["user_id"])

    op.create_table(
        "hr_interview_evaluations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("interview_id", sa.Integer(), sa.ForeignKey("hr_interviews.id", ondelete="CASCADE"), nullable=False),
        sa.Column("evaluator_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("overall_score", sa.Numeric(7, 3), nullable=False),
        sa.Column("recommendation", sa.String(24), nullable=False),
        sa.Column("feedback", sa.Text(), nullable=False, server_default=""),
        sa.Column("strengths", sa.Text(), nullable=False, server_default=""),
        sa.Column("weaknesses", sa.Text(), nullable=False, server_default=""),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("interview_id", "evaluator_user_id", name="uq_hr_interview_evaluator"),
    )
    op.create_index("ix_hr_interview_evaluations_organization_id", "hr_interview_evaluations", ["organization_id"])
    op.create_index("ix_hr_interview_evaluations_branch_id", "hr_interview_evaluations", ["branch_id"])
    op.create_index("ix_hr_interview_evaluations_interview_id", "hr_interview_evaluations", ["interview_id"])
    op.create_index("ix_hr_interview_evaluations_evaluator_user_id", "hr_interview_evaluations", ["evaluator_user_id"])

    op.create_table(
        "hr_interview_evaluation_scores",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("evaluation_id", sa.Integer(), sa.ForeignKey("hr_interview_evaluations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("criterion_code", sa.String(64), nullable=False),
        sa.Column("criterion_label", sa.String(120), nullable=False),
        sa.Column("weight", sa.Numeric(7, 3), nullable=False),
        sa.Column("score", sa.Numeric(4, 2), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False, server_default=""),
        sa.UniqueConstraint("evaluation_id", "criterion_code", name="uq_hr_eval_criterion"),
        sa.CheckConstraint("weight > 0", name="ck_hr_eval_weight_positive"),
        sa.CheckConstraint("score >= 0 AND score <= 5", name="ck_hr_eval_score_range"),
    )
    op.create_index("ix_hr_interview_evaluation_scores_organization_id", "hr_interview_evaluation_scores", ["organization_id"])
    op.create_index("ix_hr_interview_evaluation_scores_branch_id", "hr_interview_evaluation_scores", ["branch_id"])
    op.create_index("ix_hr_interview_evaluation_scores_evaluation_id", "hr_interview_evaluation_scores", ["evaluation_id"])

    for table in ("hr_interviews", "hr_interview_panelists", "hr_interview_evaluations", "hr_interview_evaluation_scores"):
        _enable_tenant_rls(table)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in ("hr_interview_evaluation_scores", "hr_interview_evaluations", "hr_interview_panelists", "hr_interviews"):
            op.execute(f"DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.{table}")
            op.execute(f"DROP POLICY IF EXISTS onecore_tenant_scope ON public.{table}")
    op.drop_table("hr_interview_evaluation_scores")
    op.drop_table("hr_interview_evaluations")
    op.drop_table("hr_interview_panelists")
    op.drop_table("hr_interviews")
