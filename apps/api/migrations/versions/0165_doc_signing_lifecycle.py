"""Add immutable corporate document branding, maker/checker and Ed25519 signatures."""
from alembic import op
import sqlalchemy as sa

revision = "0165_doc_signing_lifecycle"
down_revision = "0163_client_project_portal"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("corporate_contracts", sa.Column("branding_snapshot", sa.JSON(), nullable=True))
    op.add_column("corporate_contracts", sa.Column("customer_snapshot", sa.JSON(), nullable=True))
    op.add_column("corporate_contracts", sa.Column("approved_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("corporate_contracts", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("corporate_documents", sa.Column("content_sha256", sa.String(64), nullable=True))
    op.add_column("corporate_documents", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("corporate_documents", sa.Column("status", sa.String(20), nullable=False, server_default="draft"))
    op.add_column("corporate_documents", sa.Column("branding_snapshot", sa.JSON(), nullable=True))
    op.add_column("corporate_documents", sa.Column("approved_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("corporate_documents", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_corporate_documents_status", "corporate_documents", ["status"])
    op.create_check_constraint("ck_corporate_document_status", "corporate_documents", "status IN ('draft','approved','archived')")
    op.create_check_constraint("ck_corporate_document_sha256", "corporate_documents", "content_sha256 IS NULL OR length(content_sha256) = 64")

    op.create_table(
        "platform_document_signatures",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("document_type", sa.String(40), nullable=False),
        sa.Column("document_id", sa.String(100), nullable=False),
        sa.Column("document_version", sa.Integer(), nullable=False),
        sa.Column("document_sha256", sa.String(64), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=True),
        sa.Column("signature_b64", sa.Text(), nullable=False),
        sa.Column("public_key_b64", sa.Text(), nullable=False),
        sa.Column("key_id", sa.String(64), nullable=False),
        sa.Column("algorithm", sa.String(24), nullable=False, server_default="Ed25519"),
        sa.Column("signer_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("document_type", "document_id", "document_version", name="uq_platform_document_signature_version"),
        sa.CheckConstraint("document_version > 0", name="ck_platform_document_signature_version"),
        sa.CheckConstraint("length(document_sha256) = 64", name="ck_platform_document_signature_manifest_hash"),
        sa.CheckConstraint("file_sha256 IS NULL OR length(file_sha256) = 64", name="ck_platform_document_signature_file_hash"),
        sa.CheckConstraint("algorithm = 'Ed25519'", name="ck_platform_document_signature_algorithm"),
    )
    op.create_index("ix_platform_document_signature_hash", "platform_document_signatures", ["document_sha256"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("""
            CREATE FUNCTION onecore_reject_document_signature_mutation()
            RETURNS trigger AS $
            BEGIN
                RAISE EXCEPTION 'platform_document_signatures is append-only';
            END;
            $ LANGUAGE plpgsql;
        """)
        op.execute("""
            CREATE TRIGGER trg_platform_document_signatures_immutable
            BEFORE UPDATE OR DELETE ON platform_document_signatures
            FOR EACH ROW EXECUTE FUNCTION onecore_reject_document_signature_mutation();
        """)
    elif bind.dialect.name == "sqlite":
        op.execute("""
            CREATE TRIGGER trg_platform_document_signatures_no_update
            BEFORE UPDATE ON platform_document_signatures
            BEGIN SELECT RAISE(ABORT, 'platform_document_signatures is append-only'); END;
        """)
        op.execute("""
            CREATE TRIGGER trg_platform_document_signatures_no_delete
            BEFORE DELETE ON platform_document_signatures
            BEGIN SELECT RAISE(ABORT, 'platform_document_signatures is append-only'); END;
        """)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_platform_document_signatures_immutable ON platform_document_signatures")
        op.execute("DROP FUNCTION IF EXISTS onecore_reject_document_signature_mutation()")
    elif bind.dialect.name == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_platform_document_signatures_no_update")
        op.execute("DROP TRIGGER IF EXISTS trg_platform_document_signatures_no_delete")
    op.drop_index("ix_platform_document_signature_hash", table_name="platform_document_signatures")
    op.drop_table("platform_document_signatures")
    op.drop_constraint("ck_corporate_document_sha256", "corporate_documents", type_="check")
    op.drop_constraint("ck_corporate_document_status", "corporate_documents", type_="check")
    op.drop_index("ix_corporate_documents_status", table_name="corporate_documents")
    op.drop_column("corporate_documents", "approved_at")
    op.drop_column("corporate_documents", "approved_by_user_id")
    op.drop_column("corporate_documents", "branding_snapshot")
    op.drop_column("corporate_documents", "status")
    op.drop_column("corporate_documents", "version")
    op.drop_column("corporate_documents", "content_sha256")
    op.drop_column("corporate_contracts", "approved_at")
    op.drop_column("corporate_contracts", "approved_by_user_id")
    op.drop_column("corporate_contracts", "customer_snapshot")
    op.drop_column("corporate_contracts", "branding_snapshot")
