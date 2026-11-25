"""Add tenant and branch RLS to private employee onboarding evidence."""

from alembic import op
import sqlalchemy as sa

revision = "0163_hr_onboarding_document_rls"
down_revision = (\n    "0160_hr_offer_and_employee_onboarding",\n    "0162_merge_provider_and_shared_integrations",\n)
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    roles = set(bind.execute(sa.text("""
        SELECT rolname FROM pg_roles
        WHERE rolname IN ('onecore_api', 'onecore_ci_runtime')
    """)).scalars().all())
    if "onecore_api" not in roles:
        raise RuntimeError("onecore_api role must exist before HR onboarding document RLS migration")
    policy_roles = ", ".join('"' + role.replace('"', '""') + '"' for role in sorted(roles))

    op.execute("ALTER TABLE public.hr_employee_onboarding_documents ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.hr_employee_onboarding_documents FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY onecore_tenant_scope ON public.hr_employee_onboarding_documents
        FOR ALL TO {policy_roles}
        USING (
            organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint
        )
    """)
    op.execute(f"""
        CREATE POLICY onecore_branch_scope_restrictive ON public.hr_employee_onboarding_documents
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
    op.execute(f"""
        GRANT SELECT, INSERT, UPDATE, DELETE
        ON public.hr_employee_onboarding_documents TO {policy_roles}
    """)
    sequence = bind.execute(sa.text(
        "SELECT pg_get_serial_sequence('public.hr_employee_onboarding_documents', 'id')"
    )).scalar_one_or_none()
    if sequence:
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO {policy_roles}")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.hr_employee_onboarding_documents")
    op.execute("DROP POLICY IF EXISTS onecore_tenant_scope ON public.hr_employee_onboarding_documents")
    op.execute("ALTER TABLE public.hr_employee_onboarding_documents NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.hr_employee_onboarding_documents DISABLE ROW LEVEL SECURITY")
