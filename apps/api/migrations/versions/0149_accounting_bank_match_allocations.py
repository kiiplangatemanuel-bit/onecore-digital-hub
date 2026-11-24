"""Add split bank-statement matching allocations.

Revision ID: 0149_accounting_bank_match_allocations
Revises: 0148_accounting_journal_idempotency
"""
from alembic import op
import sqlalchemy as sa

revision = "0149_accounting_bank_match_allocations"
down_revision = "0148_accounting_journal_idempotency"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "accounting_bank_match_allocations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("statement_id", sa.Integer(), sa.ForeignKey("accounting_bank_statements.id"), nullable=False),
        sa.Column("statement_line_id", sa.Integer(), sa.ForeignKey("accounting_bank_statement_lines.id"), nullable=False),
        sa.Column("journal_line_id", sa.Integer(), sa.ForeignKey("accounting_journal_lines.id"), nullable=False),
        sa.Column("branch_id", sa.String(), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("allocated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("allocated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("amount <> 0", name="ck_accounting_bank_allocation_nonzero"),
        sa.UniqueConstraint("organization_id", "idempotency_key",
                            name="uq_accounting_bank_allocation_idempotency"),
    )
    op.create_index("ix_accounting_bank_match_allocations_organization_id",
                    "accounting_bank_match_allocations", ["organization_id"])
    op.create_index("ix_accounting_bank_match_allocations_statement_id",
                    "accounting_bank_match_allocations", ["statement_id"])
    op.create_index("ix_accounting_bank_match_allocations_branch_id",
                    "accounting_bank_match_allocations", ["branch_id"])
    op.create_index("ix_accounting_bank_match_allocations_statement",
                    "accounting_bank_match_allocations",
                    ["organization_id", "statement_id", "statement_line_id"])
    op.create_index("ix_accounting_bank_match_allocations_journal",
                    "accounting_bank_match_allocations",
                    ["organization_id", "journal_line_id"])

    # Preserve all historic exact matches as full allocations before switching
    # the application to the allocation ledger.
    op.execute("""
        INSERT INTO accounting_bank_match_allocations
            (organization_id, statement_id, statement_line_id, journal_line_id, branch_id,
             amount, idempotency_key, allocated_by, allocated_at)
        SELECT l.organization_id, l.statement_id, l.id, l.matched_journal_line_id, COALESCE(jl.branch_id, j.branch_id),
               l.amount, 'legacy-bank-match-' || CAST(l.id AS TEXT) || '-' || CAST(l.matched_journal_line_id AS TEXT),
               COALESCE(l.matched_by, s.created_by), COALESCE(l.matched_at, l.created_at)
        FROM accounting_bank_statement_lines l
        JOIN accounting_bank_statements s ON s.id = l.statement_id
        JOIN accounting_journal_lines jl ON jl.id = l.matched_journal_line_id
        JOIN accounting_journals j ON j.id = jl.journal_id
        WHERE l.matched_journal_line_id IS NOT NULL
        ON CONFLICT (organization_id, idempotency_key) DO NOTHING
    """)

    # A journal line may now be split across statement lines; uniqueness moves
    # from the legacy pointer to the allocation aggregate enforced by row locks.
    op.drop_index("ix_accounting_bank_match_org_journal",
                  table_name="accounting_bank_statement_lines")
    op.create_index("ix_accounting_bank_match_org_journal",
                    "accounting_bank_statement_lines",
                    ["organization_id", "matched_journal_line_id"], unique=False)

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        roles = bind.execute(sa.text(
            "SELECT rolname FROM pg_roles WHERE rolname IN ('onecore_api','onecore_ci_runtime')"
        )).scalars().all()
        if "onecore_api" not in roles:
            raise RuntimeError("onecore_api role must exist before bank allocation migration")
        policy_roles = ", ".join('"' + role.replace('"', '""') + '"' for role in roles)
        op.execute("ALTER TABLE public.accounting_bank_match_allocations ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.accounting_bank_match_allocations FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY onecore_bank_allocation_tenant_scope
            ON public.accounting_bank_match_allocations
            FOR ALL TO {policy_roles}
            USING (
                organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint
                AND (
                    (branch_id IS NULL AND NULLIF(current_setting('app.branch_scope', true), '') = '*')
                    OR (branch_id IS NOT NULL AND (
                        NULLIF(current_setting('app.branch_scope', true), '') = '*'
                        OR branch_id::text = ANY(string_to_array(
                            NULLIF(current_setting('app.branch_scope', true), ''), ','
                        ))
                    ))
                )
            )
            WITH CHECK (
                organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint
                AND (
                    (branch_id IS NULL AND NULLIF(current_setting('app.branch_scope', true), '') = '*')
                    OR (branch_id IS NOT NULL AND (
                        NULLIF(current_setting('app.branch_scope', true), '') = '*'
                        OR branch_id::text = ANY(string_to_array(
                            NULLIF(current_setting('app.branch_scope', true), ''), ','
                        ))
                    ))
                )
            )
        """)
        op.execute(f"""
            CREATE POLICY onecore_branch_scope_restrictive
            ON public.accounting_bank_match_allocations
            AS RESTRICTIVE
            FOR ALL TO {policy_roles}
            USING (
                (branch_id IS NULL AND NULLIF(current_setting('app.branch_scope', true), '') = '*')
                OR (branch_id IS NOT NULL AND (
                    NULLIF(current_setting('app.branch_scope', true), '') = '*'
                    OR branch_id::text = ANY(string_to_array(
                        NULLIF(current_setting('app.branch_scope', true), ''), ','
                    ))
                ))
            )
            WITH CHECK (
                (branch_id IS NULL AND NULLIF(current_setting('app.branch_scope', true), '') = '*')
                OR (branch_id IS NOT NULL AND (
                    NULLIF(current_setting('app.branch_scope', true), '') = '*'
                    OR branch_id::text = ANY(string_to_array(
                        NULLIF(current_setting('app.branch_scope', true), ''), ','
                    ))
                ))
            )
        """)
        op.execute("REVOKE UPDATE, DELETE ON public.accounting_bank_match_allocations FROM onecore_api")
        op.execute("GRANT SELECT, INSERT ON public.accounting_bank_match_allocations TO onecore_api")
        if "onecore_ci_runtime" in roles:
            op.execute("REVOKE UPDATE, DELETE ON public.accounting_bank_match_allocations FROM onecore_ci_runtime")
            op.execute("GRANT SELECT, INSERT ON public.accounting_bank_match_allocations TO onecore_ci_runtime")
        sequence = bind.execute(sa.text(
            "SELECT pg_get_serial_sequence('public.accounting_bank_match_allocations','id')"
        )).scalar_one_or_none()
        if sequence:
            op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_api")
            if "onecore_ci_runtime" in roles:
                op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_ci_runtime")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.accounting_bank_match_allocations")
        op.execute("DROP POLICY IF EXISTS onecore_bank_allocation_tenant_scope ON public.accounting_bank_match_allocations")
    op.drop_index("ix_accounting_bank_match_org_journal",
                  table_name="accounting_bank_statement_lines")
    op.create_index("ix_accounting_bank_match_org_journal",
                    "accounting_bank_statement_lines",
                    ["organization_id", "matched_journal_line_id"], unique=True)
    op.drop_index("ix_accounting_bank_match_allocations_journal",
                  table_name="accounting_bank_match_allocations")
    op.drop_index("ix_accounting_bank_match_allocations_statement",
                  table_name="accounting_bank_match_allocations")
    op.drop_index("ix_accounting_bank_match_allocations_branch_id",
                  table_name="accounting_bank_match_allocations")
    op.drop_index("ix_accounting_bank_match_allocations_statement_id",
                  table_name="accounting_bank_match_allocations")
    op.drop_index("ix_accounting_bank_match_allocations_organization_id",
                  table_name="accounting_bank_match_allocations")
    op.drop_table("accounting_bank_match_allocations")
