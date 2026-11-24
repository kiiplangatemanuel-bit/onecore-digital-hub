"""Create the normalized OneCore BOS solution and commercial catalogue.

Revision ID: 0150_bos_commercial_catalogue
Revises: 0149_inventory_cost_allocations_branch_scope
"""
from alembic import op
import sqlalchemy as sa

revision = "0150_bos_commercial_catalogue"
down_revision = "0149_inventory_cost_allocations_branch_scope"
branch_labels = None
depends_on = None

CATEGORIES = (
    ("finance-accounting", "Finance & Accounting", "Manage the complete financial position and accounting lifecycle.", "Invoice → receivable → payment → accounting posting → bank reconciliation → financial reporting", ["organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "reporting", "integrations"], 10),
    ("people-workforce", "People & Workforce", "Manage employee records, attendance, leave, payroll and the employee lifecycle.", "Employee onboarding → attendance and leave → payroll → approval → payslip → payment batch → finance journal", ["organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance"], 20),
    ("inventory-supply-chain", "Inventory & Supply Chain", "Connect procurement, suppliers, receiving, warehouses, stock control and supplier liabilities.", "Requisition → approval → purchase order → goods receipt → stock update → invoice matching → accounts payable", ["organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance", "reporting"], 30),
    ("sales-customer-operations", "Sales & Customer Operations", "Connect customer relationships, orders, point of sale, collections, returns and service delivery.", "Customer order → stock and price validation → sale → provider-confirmed payment → inventory and finance updates", ["organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance", "integrations"], 40),
    ("education-management", "Education Management", "Connect admissions, student records, academic delivery, fees and school operations.", "Application → admission → student and class records → academic activity → fee invoice → collection → reconciliation", ["organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance", "reporting"], 50),
    ("healthcare-management", "Healthcare Management", "Connect patient administration, clinical encounters, pharmacy, laboratory and healthcare billing.", "Patient registration → clinical encounter → pharmacy or laboratory service → billing → payment or claim → reconciliation", ["organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance", "reporting"], 60),
    ("hospitality-property", "Hospitality & Property", "Connect hotel, restaurant, guest, tenancy, property, maintenance and settlement operations.", "Booking or lease → allocation → services and charges → invoice → payment → finance and reconciliation", ["organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance", "integrations"], 70),
    ("financial-institutions", "Financial Institutions", "Connect SACCO membership, savings, shares, credit, disbursement, repayments and accounting.", "Member registration → savings and shares → credit assessment → loan approval → disbursement → repayment → ledger", ["organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "finance", "reporting"], 80),
    ("platform-intelligence", "Platform & Intelligence", "Provide governed platform intelligence, AI, developer services, automation and cross-solution reporting.", "Authorised request → policy and entitlement checks → approval where required → API-mediated execution → audit and reporting", ["organisation", "identity", "permissions", "workflow", "documents", "notifications", "audit", "reporting", "integrations"], 90),
)

# Explicit ownership only. Matching is never inferred from a substring of a
# capability name, which prevents similarly named modules being misclassified.
CAPABILITIES = {
    "finance-accounting": ("finance", "billing", "accounting", "invoice", "payment", "payments", "subscription", "subscriptions", "budget", "budgets", "journal", "journals", "reconciliation", "fixed-assets", "tax"),
    "people-workforce": ("hr", "humanresource", "payroll", "attendance", "leave", "employees", "workforce"),
    "inventory-supply-chain": ("inventory", "procurement", "supplier", "warehouse", "stock", "purchasing"),
    "sales-customer-operations": ("crm", "pos", "customer", "customeradministration", "customer-admin", "sales", "orders", "returns", "loyalty"),
    "education-management": ("school", "education", "student", "students", "academics"),
    "healthcare-management": ("hospital", "healthcare", "pharmacy", "laboratory", "lab", "patient", "clinical"),
    "hospitality-property": ("property", "hotel", "restaurant", "hospitality", "booking", "tenancy"),
    "financial-institutions": ("sacco", "member", "membership", "savings", "loans", "shares"),
    "platform-intelligence": ("ai", "developer", "documents", "document", "reports", "workflows", "integration", "integrations", "automation", "analytics", "files"),
}

def _admin_policy(table, policy):
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY {policy} ON public.{table} FOR ALL
        USING (EXISTS (
            SELECT 1 FROM public.users actor
            WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
              AND actor.is_active = true
              AND actor.platform_role IN ('root_superadmin','platform_admin')
        ))
        WITH CHECK (EXISTS (
            SELECT 1 FROM public.users actor
            WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
              AND actor.is_active = true
              AND actor.platform_role IN ('root_superadmin','platform_admin')
        ))
    """)
    op.execute(f"""
        DO $catalog_grants$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
            EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{table} TO onecore_api';
            EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO onecore_api';
          END IF;
        END
        $catalog_grants$
    """)

def upgrade():
    op.create_table(
        "platform_solution_categories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("category_key", sa.String(80), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("workflow", sa.Text(), nullable=False, server_default=""),
        sa.Column("shared_engines", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('draft','active','disabled','deprecated')", name="ck_solution_category_status"),
    )
    op.create_index("ix_platform_solution_categories_category_key", "platform_solution_categories", ["category_key"])
    op.create_index("ix_solution_category_status_order", "platform_solution_categories", ["status", "sort_order"])
    op.create_table(
        "platform_solution_capabilities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("platform_solution_categories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("module_key", sa.String(120), sa.ForeignKey("platform_modules.module_key", ondelete="RESTRICT"), nullable=False),
        sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("category_id", "module_key", name="uq_solution_capability_category_module"),
        sa.UniqueConstraint("module_key", name="uq_solution_capability_single_owner"),
    )
    op.create_index("ix_platform_solution_capabilities_category_id", "platform_solution_capabilities", ["category_id"])
    op.create_table(
        "platform_commercial_packages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("discount_percent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("package_code", "version", name="uq_commercial_package_code_version"),
        sa.CheckConstraint("discount_percent BETWEEN 0 AND 100", name="ck_commercial_package_discount"),
        sa.CheckConstraint("status IN ('draft','active','disabled','retired')", name="ck_commercial_package_status"),
        sa.CheckConstraint("version > 0", name="ck_commercial_package_version"),
    )
    op.create_index("ix_platform_commercial_packages_package_code", "platform_commercial_packages", ["package_code"])
    op.create_table(
        "platform_package_categories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("platform_commercial_packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("platform_solution_categories.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("selection_mode", sa.String(16), nullable=False, server_default="included"),
        sa.UniqueConstraint("package_id", "category_id", name="uq_package_category"),
        sa.CheckConstraint("selection_mode IN ('included','optional')", name="ck_package_category_selection_mode"),
    )
    op.create_table(
        "platform_solution_category_prices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("platform_solution_categories.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("monthly_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("annual_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("change_reason", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("category_id", "version", name="uq_solution_category_price_version"),
        sa.CheckConstraint("monthly_amount > 0 AND annual_amount > 0", name="ck_solution_category_price_positive"),
        sa.CheckConstraint("currency = upper(currency)", name="ck_solution_category_price_currency_upper"),
        sa.CheckConstraint("effective_to IS NULL OR effective_to > effective_from", name="ck_solution_category_price_effective_window"),
    )
    op.create_index("ix_platform_solution_category_prices_category_id", "platform_solution_category_prices", ["category_id"])
    op.create_index("ix_solution_category_price_current", "platform_solution_category_prices", ["category_id", "is_current"])
    op.create_index(
        "uq_solution_category_price_current",
        "platform_solution_category_prices",
        ["category_id"],
        unique=True,
        postgresql_where=sa.text("is_current = true"),
        sqlite_where=sa.text("is_current = 1"),
    )
    

    bind = op.get_bind()
    category_ids = {}
    for key, name, description, workflow, engines, order in CATEGORIES:
        category_insert = sa.text("""
            INSERT INTO platform_solution_categories
              (category_key,name,description,workflow,shared_engines,status,sort_order)
            VALUES (:key,:name,:description,:workflow,:engines,'active',:sort_order)
            RETURNING id
        """).bindparams(sa.bindparam("engines", type_=sa.JSON()))
        result = bind.execute(category_insert, {
            "key": key, "name": name, "description": description,
            "workflow": workflow, "engines": engines, "sort_order": order,
        })
        category_ids[key] = result.scalar_one()

    for category, keys in CAPABILITIES.items():
        for module_key in keys:
            exists = bind.execute(sa.text("SELECT 1 FROM platform_modules WHERE module_key=:key"), {"key": module_key}).first()
            if exists:
                bind.execute(sa.text("""
                    INSERT INTO platform_solution_capabilities(category_id,module_key,is_required)
                    VALUES (:category_id,:module_key,false)
                    ON CONFLICT DO NOTHING
                """), {"category_id": category_ids[category], "module_key": module_key})

    package_rows = (
        ("starter", "Starter", "Integrated entry package with finance and sales essentials.", 0, ("finance-accounting", "sales-customer-operations")),
        ("custom", "Custom", "Select the integrated solution categories required by the organisation.", 0, ()),
        ("enterprise", "Enterprise", "The complete configured OneCore solution portfolio.", 10, tuple(key for key, *_ in CATEGORIES)),
    )
    package_ids = {}
    for code, name, description, discount, categories in package_rows:
        package_ids[code] = bind.execute(sa.text("""
            INSERT INTO platform_commercial_packages(package_code,name,description,discount_percent,status,version)
            VALUES (:code,:name,:description,:discount,'active',1) RETURNING id
        """), {"code": code, "name": name, "description": description, "discount": discount}).scalar_one()
        for category in categories:
            bind.execute(sa.text("""
                INSERT INTO platform_package_categories(package_id,category_id,selection_mode)
                VALUES (:package_id,:category_id,'included')
            """), {"package_id": package_ids[code], "category_id": category_ids[category]})

    # Preserve already configured category prices when upgrading from the
    # legacy versioned JSON configuration. Existing snapshots remain untouched.
    legacy = bind.execute(sa.text("""
        SELECT value, created_by_user_id FROM platform_global_configs
        WHERE config_key='solution_category_pricing' AND is_current=true
        ORDER BY version DESC LIMIT 1
    """)).first()
    if legacy:
        values, actor_id = legacy
        if isinstance(values, dict):
            for category, configured in values.items():
                if category not in category_ids or not isinstance(configured, dict) or configured.get("enabled") is not True:
                    continue
                try:
                    monthly = sa.Numeric().python_type(str(configured.get("monthly_amount")))
                    annual = sa.Numeric().python_type(str(configured.get("annual_amount")))
                    currency = str(configured.get("currency") or "KES").upper()
                    if (not monthly.is_finite() or not annual.is_finite()
                            or monthly <= 0 or annual <= 0 or len(currency) != 3
                            or not currency.isalpha() or actor_id is None):
                        continue
                except Exception:
                    # Legacy JSON may contain disabled, incomplete or malformed
                    # commercial settings. Do not make a schema migration fail
                    # because of a non-publishable price.
                    continue
                bind.execute(sa.text("""
                    INSERT INTO platform_solution_category_prices
                      (category_id,version,monthly_amount,annual_amount,currency,is_current,change_reason,created_by_user_id)
                    VALUES (:category_id,1,:monthly,:annual,:currency,true,'Migrated from versioned category pricing',:actor)
                """), {"category_id": category_ids[category], "monthly": monthly, "annual": annual,
                       "currency": currency, "actor": actor_id})

    if bind.dialect.name == "postgresql":
        for table in ("platform_solution_categories", "platform_solution_capabilities", "platform_commercial_packages", "platform_package_categories", "platform_solution_category_prices"):
            _admin_policy(table, table + "_admin_access")
        op.execute("""
            CREATE POLICY platform_solution_categories_public_read
            ON public.platform_solution_categories FOR SELECT USING (status='active')
        """)
        op.execute("""
            CREATE POLICY platform_solution_capabilities_public_read
            ON public.platform_solution_capabilities FOR SELECT USING (
                EXISTS (SELECT 1 FROM public.platform_solution_categories c
                        WHERE c.id=category_id AND c.status='active')
            )
        """)
        op.execute("""
            CREATE POLICY platform_commercial_packages_public_read
            ON public.platform_commercial_packages FOR SELECT USING (status='active')
        """)
        op.execute("""
            CREATE POLICY platform_package_categories_public_read
            ON public.platform_package_categories FOR SELECT USING (
                EXISTS (SELECT 1 FROM public.platform_commercial_packages p
                        JOIN public.platform_solution_categories c ON c.id=category_id
                        WHERE p.id=package_id AND p.status='active' AND c.status='active')
            )
        """)
        op.execute("""
            CREATE POLICY platform_solution_category_prices_public_read
            ON public.platform_solution_category_prices FOR SELECT USING (
                is_current=true AND effective_from <= now()
                AND (effective_to IS NULL OR effective_to > now())
                AND EXISTS (SELECT 1 FROM public.platform_solution_categories c
                            WHERE c.id=category_id AND c.status='active')
            )
        """)

def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in ("platform_solution_category_prices", "platform_package_categories", "platform_commercial_packages", "platform_solution_capabilities", "platform_solution_categories"):
            op.execute(f"DROP POLICY IF EXISTS {table}_public_read ON public.{table}")
        for policy, table in (
            ("platform_solution_categories_public_read", "platform_solution_categories"),
            ("platform_solution_capabilities_public_read", "platform_solution_capabilities"),
            ("platform_commercial_packages_public_read", "platform_commercial_packages"),
            ("platform_package_categories_public_read", "platform_package_categories"),
            ("platform_solution_category_prices_public_read", "platform_solution_category_prices"),
        ):
            op.execute(f"DROP POLICY IF EXISTS {policy} ON public.{table}")
            op.execute(f"DROP POLICY IF EXISTS {table}_admin_access ON public.{table}")
            op.execute(f"ALTER TABLE public.{table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
    op.drop_table("platform_solution_category_prices")
    op.drop_table("platform_package_categories")
    op.drop_table("platform_commercial_packages")
    op.drop_table("platform_solution_capabilities")
    op.drop_table("platform_solution_categories")
