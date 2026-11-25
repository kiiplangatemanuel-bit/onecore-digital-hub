"""Mark the minimum integrated capabilities required for each BOS category.

Revision ID: 0159_bos_category_core_requirements
Revises: 0158_merge_sacco_workforce_healthcare_heads
"""
from alembic import op

revision = "0159_bos_category_core_requirements"
down_revision = "0158_merge_sacco_workforce_healthcare_heads"
branch_labels = None
depends_on = None

CORE_CAPABILITIES = (
    ("finance-accounting", "finance"),
    ("finance-accounting", "billing"),
    ("people-workforce", "hr"),
    ("inventory-supply-chain", "inventory"),
    ("inventory-supply-chain", "procurement"),
    ("sales-customer-operations", "crm"),
    ("sales-customer-operations", "pos"),
    ("education-management", "school"),
    ("healthcare-management", "hospital"),
    ("healthcare-management", "pharmacy"),
    ("healthcare-management", "laboratory"),
    ("hospitality-property", "hotel"),
    ("hospitality-property", "restaurant"),
    ("hospitality-property", "property"),
    ("financial-institutions", "sacco"),
    ("platform-intelligence", "developer"),
    ("platform-intelligence", "documents"),
    ("platform-intelligence", "reports"),
    ("platform-intelligence", "workflows"),
)


def _values_sql():
    return ",\n".join(
        f"('{category}', '{module}')" for category, module in CORE_CAPABILITIES
    )


def upgrade():
    values = _values_sql()
    op.execute(f"""
        DO $bos_core_requirements$
        DECLARE missing text;
        BEGIN
            SELECT string_agg(core.category_key || ':' || core.module_key, ', ' ORDER BY core.category_key, core.module_key)
              INTO missing
              FROM (VALUES {values}) AS core(category_key, module_key)
              LEFT JOIN public.platform_solution_categories category
                ON category.category_key = core.category_key
              LEFT JOIN public.platform_solution_capabilities capability
                ON capability.category_id = category.id
               AND capability.module_key = core.module_key
             WHERE capability.id IS NULL;
            IF missing IS NOT NULL THEN
                RAISE EXCEPTION 'Cannot mark BOS core capabilities required; missing catalogue mappings: %', missing;
            END IF;
        END
        $bos_core_requirements$;
    """)
    op.execute(f"""
        UPDATE public.platform_solution_capabilities capability
           SET is_required = TRUE
          FROM public.platform_solution_categories category,
               (VALUES {values}) AS core(category_key, module_key)
         WHERE capability.category_id = category.id
           AND category.category_key = core.category_key
           AND capability.module_key = core.module_key;
    """)


def downgrade():
    values = _values_sql()
    op.execute(f"""
        UPDATE public.platform_solution_capabilities capability
           SET is_required = FALSE
          FROM public.platform_solution_categories category,
               (VALUES {values}) AS core(category_key, module_key)
         WHERE capability.category_id = category.id
           AND category.category_key = core.category_key
           AND capability.module_key = core.module_key;
    """)
