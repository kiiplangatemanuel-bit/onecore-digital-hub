"""Add M-Pesa STK settlement intents for hotel guest folios."""
from alembic import op
import sqlalchemy as sa

revision = "0081_hotel_mpesa_folio_settlement"
down_revision = "0080_sacco_disbursement_general_ledger_link"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "hotel_mpesa_payment_intents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("folio_id", sa.Integer(), sa.ForeignKey("records.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payment_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("receivable_account_id", sa.Integer(), sa.ForeignKey("accounting_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("phone_number", sa.String(16), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("callback_token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("checkout_request_id", sa.String(100), nullable=True, unique=True),
        sa.Column("merchant_request_id", sa.String(100), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="initiating"),
        sa.Column("result_code", sa.String(40), nullable=False, server_default=""),
        sa.Column("result_description", sa.String(500), nullable=False, server_default=""),
        sa.Column("mpesa_receipt_number", sa.String(40), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_hotel_mpesa_payment_intents_organization_id", "hotel_mpesa_payment_intents", ["organization_id"])
    op.create_index("ix_hotel_mpesa_payment_intents_branch_id", "hotel_mpesa_payment_intents", ["branch_id"])
    op.create_index("ix_hotel_mpesa_payment_intents_folio_id", "hotel_mpesa_payment_intents", ["folio_id"])
    op.create_index("ix_hotel_mpesa_folio_status", "hotel_mpesa_payment_intents", ["organization_id", "folio_id", "status"])
    op.create_index("ix_hotel_mpesa_idempotency", "hotel_mpesa_payment_intents", ["organization_id", "idempotency_key"], unique=True)

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.hotel_mpesa_payment_intents ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.hotel_mpesa_payment_intents FORCE ROW LEVEL SECURITY")
        op.execute("""
            CREATE POLICY provider_callback_tenant_scope ON public.hotel_mpesa_payment_intents
            FOR ALL
            USING (
                callback_token_hash = NULLIF(current_setting('app.provider_callback_token_hash', true), '')
                OR organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                OR EXISTS (
                    SELECT 1 FROM memberships m
                    WHERE m.organization_id = hotel_mpesa_payment_intents.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
                OR public.onecore_is_platform_admin()
            )
            WITH CHECK (
                organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                OR EXISTS (
                    SELECT 1 FROM memberships m
                    WHERE m.organization_id = hotel_mpesa_payment_intents.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
                OR public.onecore_is_platform_admin()
            )
        """)
        op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.hotel_mpesa_payment_intents TO onecore_api")
        sequence = bind.execute(sa.text("SELECT pg_get_serial_sequence('public.hotel_mpesa_payment_intents', 'id')")).scalar_one_or_none()
        if sequence:
            op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_api")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS provider_callback_tenant_scope ON public.hotel_mpesa_payment_intents")
        op.execute("ALTER TABLE public.hotel_mpesa_payment_intents NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.hotel_mpesa_payment_intents DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_hotel_mpesa_idempotency", table_name="hotel_mpesa_payment_intents")
    op.drop_index("ix_hotel_mpesa_folio_status", table_name="hotel_mpesa_payment_intents")
    op.drop_index("ix_hotel_mpesa_payment_intents_folio_id", table_name="hotel_mpesa_payment_intents")
    op.drop_index("ix_hotel_mpesa_payment_intents_branch_id", table_name="hotel_mpesa_payment_intents")
    op.drop_index("ix_hotel_mpesa_payment_intents_organization_id", table_name="hotel_mpesa_payment_intents")
    op.drop_table("hotel_mpesa_payment_intents")
