"""Link university admission evidence to the shared OneCore document store.

Revision ID: 0166_education_applicant_documents
Revises: 0165_education_student_information
"""
from alembic import op
import sqlalchemy as sa

revision = "0166_education_applicant_documents"
down_revision = "0165_education_student_information"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "education_applicant_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.String(length=36), nullable=True),
        sa.Column("applicant_id", sa.Integer(), nullable=False),
        sa.Column("managed_file_id", sa.Integer(), nullable=False),
        sa.Column("document_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("uploaded_by", sa.Integer(), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), nullable=True),
        sa.Column("review_reason", sa.String(length=1200), server_default="", nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["applicant_id"], ["education_applicants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["managed_file_id"], ["managed_files.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"]),
        sa.UniqueConstraint("organization_id", "managed_file_id", name="uq_education_applicant_document_file"),
        sa.CheckConstraint(
            "document_type IN ('national_id','passport','academic_certificate','transcript','birth_certificate','passport_photo','other')",
            name="ck_education_applicant_document_type",
        ),
        sa.CheckConstraint("status IN ('pending','verified','rejected')", name="ck_education_applicant_document_status"),
    )
    op.create_index("ix_education_applicant_documents_organization_id", "education_applicant_documents", ["organization_id"])
    op.create_index("ix_education_applicant_documents_branch_id", "education_applicant_documents", ["branch_id"])
    op.create_index("ix_education_applicant_documents_applicant_id", "education_applicant_documents", ["applicant_id"])
    op.create_index("ix_education_applicant_documents_managed_file_id", "education_applicant_documents", ["managed_file_id"])
    op.create_index(
        "ix_education_applicant_document_org_applicant_status",
        "education_applicant_documents",
        ["organization_id", "applicant_id", "status"],
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.education_applicant_documents ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.education_applicant_documents FORCE ROW LEVEL SECURITY")
        roles = [
            row[0] for row in bind.execute(sa.text(
                "SELECT rolname FROM pg_roles WHERE rolname IN ('onecore_api', 'onecore_ci_runtime')"
            )).all()
        ]
        if roles:
            policy_roles = ", ".join('"' + role.replace('"', '""') + '"' for role in roles)
            op.execute(f"""
                CREATE POLICY onecore_tenant_scope ON public.education_applicant_documents
                FOR ALL TO {policy_roles}
                USING (
                    organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint
                )
                WITH CHECK (
                    organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint
                )
            """)
            op.execute(f"""
                CREATE POLICY onecore_branch_scope_restrictive ON public.education_applicant_documents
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
            op.execute(
                f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.education_applicant_documents TO {policy_roles}"
            )
            op.execute(
                f"GRANT USAGE, SELECT ON SEQUENCE public.education_applicant_documents_id_seq TO {policy_roles}"
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS education_applicant_documents_branch_scope ON public.education_applicant_documents")
        op.execute("DROP POLICY IF EXISTS education_applicant_documents_tenant_scope ON public.education_applicant_documents")
    op.drop_index("ix_education_applicant_document_org_applicant_status", table_name="education_applicant_documents")
    op.drop_index("ix_education_applicant_documents_managed_file_id", table_name="education_applicant_documents")
    op.drop_index("ix_education_applicant_documents_applicant_id", table_name="education_applicant_documents")
    op.drop_index("ix_education_applicant_documents_branch_id", table_name="education_applicant_documents")
    op.drop_index("ix_education_applicant_documents_organization_id", table_name="education_applicant_documents")
    op.drop_table("education_applicant_documents")
