"""Add tenant-scoped tax configuration, immutable invoice snapshots and eTIMS outbox.

Revision ID: 0154_kra_etims_tax_management
Revises: 0153_hr_leave_entitlement_ledger
"""
from alembic import op
import sqlalchemy as sa

revision = "0154_kra_etims_tax_management"
down_revision = "0153_hr_leave_entitlement_ledger"
branch_labels = None
depends_on = None

TABLES = (
    "tax_registrations", "tax_branch_registrations", "tax_codes",
    "tax_invoice_snapshots", "tax_transmissions", "tax_transmission_attempts",
    "tax_credit_debit_notes", "tax_periods", "tax_item_mappings",
)


def _apply_tenant_rls(table, branch=False):
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY onecore_tenant_scope ON public.{table}
        FOR ALL TO onecore_api, onecore_ci_runtime
        USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)
        WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)
    """)
    if branch:
        op.execute(f"""
            CREATE POLICY onecore_branch_scope_restrictive ON public.{table}
            AS RESTRICTIVE FOR ALL TO onecore_api, onecore_ci_runtime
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
        DO $tax_grants$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='onecore_api') THEN
            EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{table} TO onecore_api';
            EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO onecore_api';
          END IF;
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='onecore_ci_runtime') THEN
            EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{table} TO onecore_ci_runtime';
            EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO onecore_ci_runtime';
          END IF;
        END
        $tax_grants$
    """)


def upgrade():
    op.create_table(
        "tax_registrations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("kra_pin", sa.String(16), nullable=False),
        sa.Column("legal_name", sa.String(200), nullable=False),
        sa.Column("trade_name", sa.String(20), nullable=False),
        sa.Column("vat_registered", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("integration_mode", sa.String(8), nullable=False, server_default="oscu"),
        sa.Column("vat_registration_number", sa.String(40), nullable=False, server_default=""),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", name="uq_tax_registration_organization"),
        sa.CheckConstraint("status IN ('draft','pending_review','approved_internal','suspended')", name="ck_tax_registration_status"),
        sa.CheckConstraint("integration_mode IN ('oscu','vscu')", name="ck_tax_registration_integration_mode"),
    )
    op.create_index("ix_tax_registrations_organization_id", "tax_registrations", ["organization_id"])

    op.create_table(
        "tax_branch_registrations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
        sa.Column("kra_branch_code", sa.String(40), nullable=False),
        sa.Column("device_serial", sa.String(100), nullable=False, server_default=""),
        sa.Column("kra_device_id", sa.String(20), nullable=False, server_default=""),
        sa.Column("kra_scu_id", sa.String(18), nullable=False, server_default=""),
        sa.Column("kra_mrc_number", sa.String(11), nullable=False, server_default=""),
        sa.Column("cmc_key_ciphertext", sa.Text(), nullable=False, server_default=""),
        sa.Column("device_initialized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "branch_id", name="uq_tax_branch_registration"),
        sa.CheckConstraint("status IN ('draft','pending_review','approved_internal','suspended')", name="ck_tax_branch_registration_status"),
    )
    op.create_index("ix_tax_branch_registrations_organization_id", "tax_branch_registrations", ["organization_id"])
    op.create_index("ix_tax_branch_registrations_branch_id", "tax_branch_registrations", ["branch_id"])

    op.create_table(
        "tax_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("kra_tax_category", sa.String(80), nullable=False),
        sa.Column("kra_tax_type", sa.String(1), nullable=False),
        sa.Column("treatment", sa.String(24), nullable=False),
        sa.Column("rate", sa.Numeric(7, 4), nullable=False),
        sa.Column("calculation_mode", sa.String(16), nullable=False, server_default="exclusive"),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("exemption_reason", sa.String(500), nullable=False, server_default=""),
        sa.Column("output_tax_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id"), nullable=True),
        sa.Column("input_tax_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id"), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "code", "effective_from", name="uq_tax_code_effective_version"),
        sa.CheckConstraint("treatment IN ('standard_rated','zero_rated','exempt','out_of_scope')", name="ck_tax_code_treatment"),
        sa.CheckConstraint("kra_tax_type IN ('A','B','C','D','E')", name="ck_tax_code_kra_tax_type"),
        sa.CheckConstraint("calculation_mode IN ('exclusive','inclusive')", name="ck_tax_code_calculation_mode"),
        sa.CheckConstraint("rate >= 0 AND rate <= 100", name="ck_tax_code_rate_range"),
        sa.CheckConstraint("effective_to IS NULL OR effective_to > effective_from", name="ck_tax_code_effective_window"),
        sa.CheckConstraint("(treatment='standard_rated' AND rate > 0) OR (treatment<>'standard_rated' AND rate=0)", name="ck_tax_code_treatment_rate"),
    )
    op.create_index("ix_tax_codes_organization_id", "tax_codes", ["organization_id"])

    op.create_table(
        "tax_invoice_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("source_type", sa.String(24), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("source_revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("tax_direction", sa.String(8), nullable=False, server_default="output"),
        sa.Column("invoice_reference", sa.String(80), nullable=False),
        sa.Column("issue_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
        sa.Column("customer_pin", sa.String(16), nullable=False, server_default=""),
        sa.Column("customer_name", sa.String(60), nullable=False, server_default=""),
        sa.Column("payment_type_code", sa.String(5), nullable=False, server_default=""),
        sa.Column("lines", sa.JSON(), nullable=False),
        sa.Column("subtotal", sa.Numeric(18, 2), nullable=False),
        sa.Column("tax_total", sa.Numeric(18, 2), nullable=False),
        sa.Column("total", sa.Numeric(18, 2), nullable=False),
        sa.Column("snapshot_hash", sa.String(64), nullable=False),
        sa.Column("etims_status", sa.String(24), nullable=False, server_default="not_submitted"),
        sa.Column("kra_invoice_number", sa.String(120), nullable=False, server_default=""),
        sa.Column("kra_receipt_number", sa.String(120), nullable=False, server_default=""),
        sa.Column("kra_qr_payload", sa.Text(), nullable=False, server_default=""),
        sa.Column("kra_current_receipt_number", sa.String(20), nullable=False, server_default=""),
        sa.Column("kra_total_receipt_number", sa.String(20), nullable=False, server_default=""),
        sa.Column("kra_internal_data", sa.String(26), nullable=False, server_default=""),
        sa.Column("kra_receipt_signature", sa.String(16), nullable=False, server_default=""),
        sa.Column("kra_sdc_datetime", sa.String(14), nullable=False, server_default=""),
        sa.Column("kra_scu_id", sa.String(18), nullable=False, server_default=""),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "source_type", "source_id", "source_revision", name="uq_tax_invoice_source_revision"),
        sa.CheckConstraint("source_type IN ('accounting_invoice','pos_sale')", name="ck_tax_invoice_source_type"),
        sa.CheckConstraint("etims_status IN ('not_submitted','pending_purchase_confirmation','purchase_confirmed','queued','unknown','accepted','rejected')", name="ck_tax_invoice_etims_status"),
        sa.CheckConstraint("subtotal >= 0 AND tax_total >= 0 AND total >= 0 AND total = subtotal + tax_total", name="ck_tax_invoice_totals"),
    )
    op.create_index("ix_tax_invoice_snapshots_organization_id", "tax_invoice_snapshots", ["organization_id"])
    op.create_index("ix_tax_invoice_snapshots_branch_id", "tax_invoice_snapshots", ["branch_id"])

    op.create_table(
        "tax_transmissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("invoice_snapshot_id", sa.Integer(), sa.ForeignKey("tax_invoice_snapshots.id"), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("provider_correlation_id", sa.String(120), nullable=False, server_default=""),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_error", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_tax_transmission_idempotency"),
        sa.UniqueConstraint("organization_id", "invoice_snapshot_id", name="uq_tax_transmission_invoice"),
        sa.CheckConstraint("status IN ('queued','dispatching','unknown','accepted','rejected','blocked')", name="ck_tax_transmission_status"),
    )
    op.create_index("ix_tax_transmissions_organization_id", "tax_transmissions", ["organization_id"])
    op.create_index("ix_tax_transmissions_invoice_snapshot_id", "tax_transmissions", ["invoice_snapshot_id"])
    op.create_index("ix_tax_transmissions_status", "tax_transmissions", ["status"])

    op.create_table(
        "tax_transmission_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("transmission_id", sa.Integer(), sa.ForeignKey("tax_transmissions.id"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("outcome", sa.String(24), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("response_digest", sa.String(64), nullable=False, server_default=""),
        sa.Column("provider_reference", sa.String(120), nullable=False, server_default=""),
        sa.Column("detail", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("transmission_id", "attempt_number", name="uq_tax_transmission_attempt_number"),
        sa.CheckConstraint("outcome IN ('prepared','accepted','rejected','unknown','blocked')", name="ck_tax_transmission_attempt_outcome"),
    )
    op.create_index("ix_tax_transmission_attempts_organization_id", "tax_transmission_attempts", ["organization_id"])
    op.create_index("ix_tax_transmission_attempts_transmission_id", "tax_transmission_attempts", ["transmission_id"])

    op.create_table(
        "tax_credit_debit_notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("invoice_snapshot_id", sa.Integer(), sa.ForeignKey("tax_invoice_snapshots.id"), nullable=False),
        sa.Column("note_type", sa.String(12), nullable=False),
        sa.Column("note_number", sa.String(80), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("lines", sa.JSON(), nullable=False),
        sa.Column("subtotal", sa.Numeric(18, 2), nullable=False),
        sa.Column("tax_total", sa.Numeric(18, 2), nullable=False),
        sa.Column("total", sa.Numeric(18, 2), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "note_number", name="uq_tax_note_number"),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_tax_note_idempotency"),
        sa.CheckConstraint("note_type IN ('credit','debit')", name="ck_tax_note_type"),
        sa.CheckConstraint("status IN ('draft','pending_review','approved','queued','unknown','accepted','rejected')", name="ck_tax_note_status"),
        sa.CheckConstraint("subtotal >= 0 AND tax_total >= 0 AND total = subtotal + tax_total", name="ck_tax_note_totals"),
    )
    op.create_index("ix_tax_credit_debit_notes_organization_id", "tax_credit_debit_notes", ["organization_id"])
    op.create_index("ix_tax_credit_debit_notes_invoice_snapshot_id", "tax_credit_debit_notes", ["invoice_snapshot_id"])
    op.create_index("ix_tax_credit_debit_notes_branch_id", "tax_credit_debit_notes", ["branch_id"])

    op.create_table(
        "tax_periods",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("period_code", sa.String(20), nullable=False),
        sa.Column("start_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("output_tax", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("input_tax", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("net_tax", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("locked_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "period_code", name="uq_tax_period_code"),
        sa.CheckConstraint("end_date >= start_date", name="ck_tax_period_dates"),
        sa.CheckConstraint("status IN ('open','reviewed','locked')", name="ck_tax_period_status"),
    )
    op.create_index("ix_tax_periods_organization_id", "tax_periods", ["organization_id"])


    op.create_table(
        "tax_item_mappings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("source_type", sa.String(24), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("tax_code_id", sa.Integer(), sa.ForeignKey("tax_codes.id"), nullable=False),
        sa.Column("kra_item_code", sa.String(20), nullable=False),
        sa.Column("item_classification_code", sa.String(10), nullable=False, server_default=""),
        sa.Column("item_name", sa.String(200), nullable=False),
        sa.Column("product_type", sa.String(12), nullable=False),
        sa.Column("packaging_unit_code", sa.String(5), nullable=False),
        sa.Column("package_quantity", sa.Numeric(13, 2), nullable=False, server_default="1"),
        sa.Column("quantity_unit_code", sa.String(5), nullable=False),
        sa.Column("country_code", sa.String(5), nullable=False, server_default="KE"),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "source_type", "source_id", "effective_from", name="uq_tax_item_mapping_version"),
        sa.CheckConstraint("source_type IN ('pos_product','accounting_account')", name="ck_tax_item_mapping_source_type"),
        sa.CheckConstraint("product_type IN ('goods','service')", name="ck_tax_item_mapping_product_type"),
        sa.CheckConstraint("package_quantity > 0", name="ck_tax_item_mapping_package_quantity"),
        sa.CheckConstraint("effective_to IS NULL OR effective_to > effective_from", name="ck_tax_item_mapping_effective_window"),
    )
    op.create_index("ix_tax_item_mappings_organization_id", "tax_item_mappings", ["organization_id"])

    if op.get_bind().dialect.name == "postgresql":
        runtime_roles = set(op.get_bind().execute(sa.text(
            "SELECT rolname FROM pg_roles WHERE rolname IN ('onecore_api','onecore_ci_runtime')"
        )).scalars().all())
        if "onecore_api" not in runtime_roles:
            raise RuntimeError("onecore_api role must exist before Stage 19 tenant RLS migration")
        roles = ", ".join('"' + role.replace('"', '""') + '"' for role in sorted(runtime_roles))
        # Policies are role-scoped, so use a safe, validated allowlist of role names.
        for table in TABLES:
            op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
            op.execute(f"""
                CREATE POLICY onecore_tenant_scope ON public.{table}
                FOR ALL TO {roles}
                USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)
                WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint)
            """)
            if table in {"tax_branch_registrations", "tax_invoice_snapshots", "tax_credit_debit_notes"}:
                op.execute(f"""
                    CREATE POLICY onecore_branch_scope_restrictive ON public.{table}
                    AS RESTRICTIVE FOR ALL TO {roles}
                    USING (
                        branch_id IS NULL
                        OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
                        OR (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                            AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ',')))
                    )
                    WITH CHECK (
                        branch_id IS NULL
                        OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
                        OR (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                            AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ',')))
                    )
                """)
            op.execute(f"""
                GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{table} TO {roles}
            """)
            op.execute(f"""
                GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO {roles}
            """)

        # Invoice source/tax amounts are immutable after snapshot creation.
        # Only provider result fields may change as KRA responses are reconciled.
        op.execute("""
            CREATE OR REPLACE FUNCTION public.onecore_tax_snapshot_guard()
            RETURNS trigger LANGUAGE plpgsql AS $fn$
            BEGIN
              IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Tax invoice snapshots are append-only';
              END IF;
              IF ROW(NEW.organization_id, NEW.branch_id, NEW.source_type, NEW.source_id,
                     NEW.source_revision, NEW.tax_direction, NEW.invoice_reference,
                     NEW.issue_date, NEW.currency, NEW.customer_pin, NEW.customer_name,
                     NEW.payment_type_code, NEW.subtotal, NEW.tax_total, NEW.total,
                     NEW.snapshot_hash, NEW.created_by, NEW.created_at)
                 IS DISTINCT FROM
                 ROW(OLD.organization_id, OLD.branch_id, OLD.source_type, OLD.source_id,
                     OLD.source_revision, OLD.tax_direction, OLD.invoice_reference,
                     OLD.issue_date, OLD.currency, OLD.customer_pin, OLD.customer_name,
                     OLD.payment_type_code, OLD.subtotal, OLD.tax_total, OLD.total,
                     OLD.snapshot_hash, OLD.created_by, OLD.created_at)
                 OR NEW.lines::text IS DISTINCT FROM OLD.lines::text THEN
                RAISE EXCEPTION 'Tax invoice source snapshots cannot be edited';
              END IF;
              RETURN NEW;
            END;
            $fn$;
            REVOKE ALL ON FUNCTION public.onecore_tax_snapshot_guard() FROM PUBLIC;
            GRANT EXECUTE ON FUNCTION public.onecore_tax_snapshot_guard() TO onecore_api;
            DO $grant$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='onecore_ci_runtime') THEN
                GRANT EXECUTE ON FUNCTION public.onecore_tax_snapshot_guard() TO onecore_ci_runtime;
              END IF;
            END;
            $grant$;
            CREATE TRIGGER trg_tax_invoice_snapshot_immutable
            BEFORE UPDATE OR DELETE ON public.tax_invoice_snapshots
            FOR EACH ROW EXECUTE FUNCTION public.onecore_tax_snapshot_guard();
        """)
        op.execute("""
            CREATE OR REPLACE FUNCTION public.onecore_tax_attempt_guard()
            RETURNS trigger LANGUAGE plpgsql AS $fn$
            BEGIN
              IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Tax transmission attempts cannot be deleted';
              END IF;
              IF ROW(NEW.organization_id, NEW.transmission_id, NEW.attempt_number,
                     NEW.request_hash, NEW.created_at)
                 IS DISTINCT FROM
                 ROW(OLD.organization_id, OLD.transmission_id, OLD.attempt_number,
                     OLD.request_hash, OLD.created_at) THEN
                RAISE EXCEPTION 'Tax transmission attempt request evidence is immutable';
              END IF;
              IF OLD.outcome IN ('accepted','rejected') AND
                 ROW(NEW.outcome, NEW.response_digest, NEW.provider_reference, NEW.detail)
                 IS DISTINCT FROM
                 ROW(OLD.outcome, OLD.response_digest, OLD.provider_reference, OLD.detail) THEN
                RAISE EXCEPTION 'Terminal tax transmission attempt evidence cannot be changed';
              END IF;
              IF NEW.outcome NOT IN ('prepared','unknown','accepted','rejected')
                 OR (OLD.outcome = 'unknown' AND NEW.outcome = 'prepared') THEN
                RAISE EXCEPTION 'Invalid tax transmission attempt state transition';
              END IF;
              RETURN NEW;
            END;
            $fn$;
            REVOKE ALL ON FUNCTION public.onecore_tax_attempt_guard() FROM PUBLIC;
            GRANT EXECUTE ON FUNCTION public.onecore_tax_attempt_guard() TO onecore_api;
            DO $grant$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='onecore_ci_runtime') THEN
                GRANT EXECUTE ON FUNCTION public.onecore_tax_attempt_guard() TO onecore_ci_runtime;
              END IF;
            END
            $grant$;
            CREATE TRIGGER trg_tax_transmission_attempt_immutable
            BEFORE UPDATE OR DELETE ON public.tax_transmission_attempts
            FOR EACH ROW EXECUTE FUNCTION public.onecore_tax_attempt_guard();
        """)


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_tax_invoice_snapshot_immutable ON public.tax_invoice_snapshots")
        op.execute("DROP TRIGGER IF EXISTS trg_tax_transmission_attempt_immutable ON public.tax_transmission_attempts")
        op.execute("DROP FUNCTION IF EXISTS public.onecore_tax_snapshot_guard()")
        op.execute("DROP FUNCTION IF EXISTS public.onecore_tax_attempt_guard()")
        for table in reversed(TABLES):
            op.execute(f"DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.{table}")
            op.execute(f"DROP POLICY IF EXISTS onecore_tenant_scope ON public.{table}")
            op.execute(f"ALTER TABLE public.{table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
    for table in reversed(TABLES):
        op.drop_table(table)
