# Inventory catalogue and stock ledger

This increment delivers the first inventory vertical slice on the OneCore shared
platform. It is not a complete warehouse management, procurement or POS product.

## Capabilities

- Organization-scoped product catalogue with SKU uniqueness per tenant.
- Append-only quantity movement ledger using decimal precision (3 decimal places).
- Receipt, issue and adjustment movement types with direction validation.
- Stock balances derived from ledger movements; no independently mutable balance
  counter is exposed.
- Branch ownership validation and branch-scope enforcement for reads and postings.
- Per-organization idempotency keys to make client retries safe against duplicate
  movement creation.
- Audit events for product creation and stock movement posting.
- Accessible browser interface at `/inventory`; API paths are under
  `/api/v1/inventory`.

## API

- `GET /api/v1/inventory/products`
- `POST /api/v1/inventory/products`
- `GET /api/v1/inventory/stock?product_id={id}&branch_id={id}`
- `POST /api/v1/inventory/movements`

All API operations require a valid bearer token and active organization membership
using `X-Organization-ID` on the shared host (or the verified tenant host). Read
operations require the membership read permission; product and movement creation
require create permission. Branch-scoped users must post movements against an
authorized branch.

A receipt uses a positive `quantity_delta`; an issue uses a negative value; an
adjustment accepts either sign but cannot result in negative stock. Every movement
requires a client-generated unique `idempotency_key`. Replaying the same key and
same movement returns the original movement; reusing it for different content
returns HTTP 409.

Example movement:

```json
{
  "product_id": 42,
  "branch_id": "branch-uuid",
  "quantity_delta": "12.500",
  "movement_type": "receipt",
  "reference": "GRN-2026-001",
  "idempotency_key": "grn-2026-001-line-1"
}
```

## Migration and operations

Migration `0002_inventory` creates the inventory product and stock movement
tables, tenant indexes and idempotency uniqueness constraint. Apply it with
`alembic upgrade head` from `onecore-ecosystem`. CI tests upgrade and downgrade
of the migration chain.

## Explicitly not delivered in this slice

- Supplier records, purchase requisitions, purchase orders, approval matrices,
  goods-received notes, supplier invoices and three-way matching.
- Multi-warehouse transfers, reservations, batch/lot/serial tracking, expiry,
  reorder rules, costing methods (FIFO/weighted average), valuation and stocktake
  reconciliation.
- POS checkout, payment capture/refunds, tax invoices, cash drawer/shift control,
  offline transaction queue, conflict resolution and device synchronization.
- Inventory frontend edit/deactivate/search/filter/pagination and richer reporting.
- End-to-end API tests for concurrent idempotency and branch isolation under
  PostgreSQL load.

Do not use this inventory ledger as a substitute for financial accounting or
provider-certified tax/payment workflows.
## Inventory completion workflows (migration 0033)

The extended inventory API adds:

- Tenant/branch-scoped warehouses and transfer orders with dispatch, tracking references, in-transit state and receipt confirmation. Source stock is deducted at dispatch and destination stock is added only on receipt; idempotent movement keys prevent duplicate ledger postings.
- Sales-order and POS-order stock reservations with expiry timestamps, idempotency keys, release and an expiry sweep endpoint. Active unexpired reservations reduce available-to-promise quantities.
- Lot/batch/serial receipt, expiry metadata, FEFO/FIFO batch issuing, and damaged/expired/quarantined disposition with audit events.
- Stocktakes with captured expected and counted quantities, maker-checker approval and append-only variance adjustments.
- Per-warehouse reorder thresholds, lead-time-aware suggested quantities, idempotent draft procurement requisition generation from reorder rules, simple moving-average demand forecasts, multi-store dashboard and inventory alerts.
- Organization and branch-specific price lists with per-product prices and promotion percentages.
- Inventory valuation for batch and non-batch stock using recorded batch receipt costs and configurable product default cost, with FIFO and weighted-average reporting modes.

### API entry points

- `GET/POST /api/v1/inventory/warehouses`
- `POST /api/v1/inventory/transfers`, `POST /api/v1/inventory/transfers/{id}/dispatch`, `POST /api/v1/inventory/transfers/{id}/receive`
- `POST /api/v1/inventory/reservations`, `POST /api/v1/inventory/reservations/{id}/release`, `POST /api/v1/inventory/reservations/{id}/consume`, `POST /api/v1/inventory/reservations/expire`
- `POST /api/v1/inventory/batches/receive`, `POST /api/v1/inventory/batches/issue`, `PATCH /api/v1/inventory/batches/{id}/status`
- `POST /api/v1/inventory/stocktakes`, `POST /api/v1/inventory/stocktakes/{id}/approve`
- `PUT /api/v1/inventory/reorder-rules`, `GET /api/v1/inventory/replenishment`, `POST /api/v1/inventory/replenishment/draft-requisitions`, `GET /api/v1/inventory/forecast`
- `GET /api/v1/inventory/warehouses/{id}/stock`, `GET /api/v1/inventory/valuation`, `GET /api/v1/inventory/dashboard`, `GET /api/v1/inventory/alerts`
- `POST /api/v1/inventory/price-lists`, `PUT /api/v1/inventory/price-lists/{id}/prices`, `GET /api/v1/inventory/price-lists/{id}/prices`

### Operational constraints still requiring deployment/UAT

- Reservations expire when the expiry sweep is run; schedule that endpoint through the deployment's trusted job runner for automatic periodic expiry.
- Replenishment returns suggested purchase quantities; procurement order creation and supplier fulfillment remain separate approval-controlled procurement actions.
- The demand forecast is a transparent simple moving average, not a trained predictive model; tune its window and seasonality against real business data.
- Legacy branch-level movements without a warehouse are attributed to the sole active warehouse at that branch. Where a branch has multiple warehouses, opening stock must be assigned through controlled warehouse opening-balance movements before warehouse-level availability is reliable.
- Provider/carrier GPS tracking is not included; transfer tracking references are entered by staff.
- Validate costing policy, tax treatment, serial/lot regulatory requirements, concurrency and performance with PostgreSQL production-like data before go-live.


## Expiry automation and stock reconciliation (migration 0110)

- `POST /api/v1/inventory/jobs/expire` expires overdue reservations and batch lots for the authenticated organization. It removes expired available lot quantities from sellable ledger stock using a stable per-batch idempotency key and writes audit events.
- Render Blueprint includes a 15-minute cron service in the same OneCore Render project. It signs in using a dedicated organization service account, then calls the API; it never connects directly to PostgreSQL.
- Configure `INVENTORY_EXPIRY_JOB_TOKEN` on the API service (the Blueprint generates it), plus `INVENTORY_EXPIRY_ORGANIZATION_IDS` (comma-separated tenant IDs), `INVENTORY_EXPIRY_LOGIN_EMAIL`, and `INVENTORY_EXPIRY_LOGIN_PASSWORD` on the cron service. The dedicated service account must be an active member with inventory `manage` permission and organization-wide branch scope in every configured organization. The worker logs in once and invokes the API separately for each tenant; a failure for one tenant is reported and does not prevent attempts for the others. The API URL must be HTTPS.
- `GET /api/v1/inventory/reconciliation` compares each visible warehouse/product ledger balance with available batch quantity. Negative unbatched residuals are flagged as ledger/batch exceptions; positive residuals are reported as legacy unbatched stock, not silently forced into a lot.
- Physical count variances continue through stocktakes: create a stocktake, recount any stale lines, then obtain independent manager approval to post append-only adjustment movements.
- `GET /api/v1/inventory/valuation?method=fifo|weighted_average` now uses the selected costing method and includes only approved/capitalized landed-cost allocations. Landed cost is prorated against the remaining quantity of its source batch as stock is issued.

Before enabling the Render cron schedule, set the organization-specific service-account credentials and confirm the account has only the required inventory permissions. Validate scheduler execution, missed-run recovery, batch expiry, reservations, branch isolation and ledger balances in staging.
## Costing method behavior correction

The valuation endpoint method parameter is applied to batch-managed stock:
- FIFO values the remaining newest receipt layers when legacy, non-batch issues have reduced ledger quantity (the oldest layers are treated as consumed first).
- Weighted average calculates a quantity-weighted unit cost across available receipt layers and applies it to the remaining batch-managed quantity.
- Unbatched/legacy quantity continues to use the product configured cost price. Capitalized landed costs are included for batch-managed stock and prorated as remaining units are issued. Valuation does not post to the general ledger.


## Inventory-to-GL operational acceptance — Stage 12

POS sale and return inventory-cost posting is implemented by the accounting POS service as a separate balanced journal from the tender/revenue journal. The source reconciliation report now checks each POS sale and return against immutable sale-line-to-batch cost allocations, the posted COGS/inventory-relief journal, account-level movements, branch, journal date and source quantities. Returns must reverse the original batch cost and cannot allocate beyond the unreturned original cost quantity.

COGS now includes approved, capitalized landed cost on a per-accepted-unit basis, using the same capitalized landed-cost allocations used by inventory valuation. Draft/unapproved landed costs are excluded. The cost journal and allocation records are created in the POS transaction; a failure aborts the source transaction rather than silently posting a sale without its cost evidence.

The shared report fails closed for missing allocations/journals, multiple journals for one source, unbalanced or one-cent-different journals, wrong account movements, invalid allocation quantities, wrong branch, wrong journal date and source-line quantity mismatches. It also reports scan truncation and does not claim readiness when no source rows are present.

Still outstanding before inventory acceptance: PostgreSQL RLS and concurrent checkout/return/GRN/transfer/stocktake tests; source-to-GL adapters for supplier GRNs/AP capitalization, stocktake adjustments, write-offs and transfer custody; valuation method policy consistency (the POS cost allocator currently uses FIFO); and staging reconciliation across stock ledger, batches, landed costs and the general ledger. No external tax/payment or supplier-provider confirmation is implied by these accounting controls.

## Inventory GL reconciliation — Stage 15

The read-only `GET /api/v1/inventory/valuation/reconciliation` control now includes
remaining capitalized landed-cost allocations in the inventory subledger value.
Each allocation is prorated by the source batch's remaining quantity divided by
the accepted receipt quantity, and only approved/capitalized landed costs are
included. Draft or unapproved landed costs remain excluded.

This matches the landed-cost basis used by inventory valuation and POS COGS,
preventing freight, duty and other capitalized receipt costs from appearing as
unexplained inventory-asset GL variances. The reconciliation remains read-only;
it does not create balancing journals or modify stock.


## Inventory end-to-end source acceptance — Stage 16

The read-only `GET /api/v1/inventory/source-reconciliation` control now checks
stocktake gains/losses and damaged/expired write-offs against their cost
allocations, immutable stock movement, and posted balanced journal. It also
checks transfer dispatch/receipt custody: allocated batch quantities, dispatch
and receipt journals, source/destination movement keys, and destination batch
custody. The report is tenant-scoped, respects branch visibility, limits scans
to 10,000 records per source family, reports truncation, and fails closed when
evidence is missing or inconsistent.

The inventory valuation control now includes quarantined batches in physical
quantity reconciliation. Quarantine excludes stock from issue/availability,
but does not remove the stock from physical on-hand until an approved
write-off/disposition movement is recorded.

### Stage 16 acceptance boundary

This is a read-only code-level reconciliation control and regression coverage,
not proof of a successful production-like lifecycle. Before release, run the
full receipt → reservation → issue/return → transfer → stocktake → disposition
workflow against a disposable PostgreSQL database. Include two-tenant and
branch-scope negative cases, concurrent reservation/issue/transfer/stocktake
transactions, migration-upgrade checks, and inventory-to-GL reconciliation
after each posted source. Attach commit SHA, PostgreSQL version, migration
head, test-run metadata and sanitized outcomes. SQLite/source-contract tests
do not prove PostgreSQL locking or Supabase RLS behavior.

No production database mutation, production migration, or deployment is
authorized by this stage.


Stage 16 additionally reconciles POS sale and return batch-cost allocations to their
source-specific posted COGS/return journal, validates allocation arithmetic and
batch/branch ownership, and reports POS allocation counts separately from
stocktake/write-off counts. The acceptance report remains read-only and bounded.
