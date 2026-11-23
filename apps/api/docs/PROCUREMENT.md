# Procurement suppliers, purchase orders and goods receipt

This is the first procurement vertical slice. It connects supplier records and
purchase-order approval to the inventory stock ledger.

## Capabilities

- Tenant-owned supplier directory.
- Purchase orders with supplier, branch, currency, notes and product lines.
- Purchase order quantities and unit costs use decimal precision.
- Draft purchase orders require organization-manage permission for approval.
- Goods receipt is only allowed for approved or partially received orders.
- GRNs are recorded as pending inspection; delivered quantities reserve the PO balance.
- Inspection must account for every delivered unit as accepted or rejected.
- Rejected quantities require a reason; only accepted quantities enter the inventory stock ledger.
- GRN receipt keys and accepted-stock movement keys are idempotent.
- Branch scope checks and audit events.
- API under `/api/v1/procurement`.

## API

- `GET/POST /api/v1/procurement/requisitions`
- `GET /api/v1/procurement/requisitions/{id}`
- `POST /api/v1/procurement/requisitions/{id}/submit`
- `POST /api/v1/procurement/requisitions/{id}/approve`
- `POST /api/v1/procurement/requisitions/{id}/reject`

- `GET/POST /api/v1/procurement/suppliers`
- `GET/POST /api/v1/procurement/orders`
- `POST /api/v1/procurement/orders/{id}/approve`
- `POST /api/v1/procurement/orders/{id}/cancel` (manager/admin only; requires a reason; draft/approved orders with no GRN or supplier invoice only)
- `POST /api/v1/procurement/orders/{id}/goods-receipts`
- `GET /api/v1/procurement/goods-receipts`
- `GET /api/v1/procurement/goods-receipts/{id}`
- `POST /api/v1/procurement/goods-receipts/{id}/inspect`
- Legacy direct-to-stock `POST /api/v1/procurement/orders/{id}/receive` returns HTTP 410

A purchase order is draft on creation. Only a user with organization manage
permission can approve it. Receiving requires an approved or partially received PO.
Each GRN line references a purchase-order line, a positive delivered quantity and a unique
idempotency key. The GRN remains pending inspection and does not increase stock. An
authorized manager must account for each delivered unit as accepted or rejected;
rejected units require a reason of at least five characters. Only accepted units create
inventory receipt movements, using a stable GRN-line movement key. Inspection is a
single atomic action; successful completion marks the GRN inspected. The PO's received
quantity tracks delivered quantities, not accepted stock.

## Requisition workflow increment — 7 November 2026

A requisition can be created as a draft with a branch, justification and one or more
unique product lines. The requester submits it for review. Only a manager with
organization-manage permission can approve or reject a submitted request, and the
requester cannot review their own request. Rejection requires a reason. All reads and
writes are organization- and branch-scoped, status transitions are locked while being
changed, and create/submit/approve/reject actions are audited. This is a separate
request-control workflow; approval does not automatically create a purchase order.

Migration `0014_procurement_requisitions` creates requisition headers and lines and
supports downgrade. The procurement workspace provides draft creation, submission,
and manager review actions. Automated tests cover schema constraints, duplicate
product prevention, model registration and API route registration. CI must pass
migration upgrade/downgrade/re-upgrade, compilation and the complete test suite before
this increment is considered verified.

## Controlled purchase-order cancellation

Managers and organization administrators can cancel a draft or approved PO using
 `POST /api/v1/procurement/orders/{id}/cancel` with a JSON `reason` of at least five
 characters. The operation locks the PO row, enforces tenant and branch scope, and
 refuses cancellation once any goods receipt (including pending inspection) or supplier
 invoice exists. It does not delete lines, reverse stock, alter AP, or erase approval
 history; it changes the PO status to `cancelled` and records an audit event. Orders with
 downstream activity must be resolved through their receipt, return, invoice and AP
 workflows rather than being silently rolled back. Supplier notification/acknowledgement
 is not implied by this internal status change.

## Remaining implementation and production gates

The current mainline includes the requisition, PO approval, RFQ/quotation, supplier invoice matching, returns, AP integration, supplier settlement/remittance, supplier statement reconciliation, delegated approval, supplier portal and discrepancy/reconciliation workflows described below. Do not use the earlier "Remaining gaps" bullets as a current statement that those delivered features are absent.

Still not evidenced as complete in the current repository:
- Full tax/freight/discount jurisdiction handling and foreign-currency landed-cost treatment. Base-currency landed-cost bills, value/quantity/equal allocation, AP posting and independent batch capitalization are implemented below.
- Automated supplier email/RFQ/remittance notifications and reliable delivery tracking beyond supplier-reported updates.
- Full CSV bulk import/export and detailed on-time delivery analytics/dashboard exports.
- Direct bank-provider payment initiation; bank statement import/matching and independently verified settlement recording exist separately.
- PostgreSQL concurrency/locking tests for receipts, invoice allocation, landed-cost capitalization and settlements; end-to-end branch-isolation tests, accessibility audit and production UAT.

Versioned PO amendments, supplier acknowledgement, scheduled delivery milestones, GRN evidence, supplier CSV workflows and base-currency landed-cost capitalization are implemented. Do not treat implementation presence as production acceptance; the remaining release gates require passing PostgreSQL and staging evidence.



## GRN inspection increment — 7 November 2026

Migration `0015_procurement_grn_inspection` adds GRN headers and lines. A GRN is created
against an approved/partially received PO and moves to `pending_inspection`. PO line
received quantities are reserved at delivery to prevent over-receipt. An organization-
and branch-scoped manager inspects the entire GRN in one operation. Accepted plus
rejected must equal delivered quantity for every line; rejected quantity requires a
reason. Accepted stock alone is posted to the inventory movement ledger, and its
idempotency key is derived from the immutable GRN line ID. Re-inspection is rejected.
The former direct receive endpoint is deprecated and returns HTTP 410 so new receipts
cannot bypass inspection. The workspace includes GRN creation and inspection forms.

Tests cover payload validation, unique receipt line/key constraints, model and route
registration, legacy endpoint deprecation and workspace controls. CI migration and test
results are the verification gate for this increment.


## Procurement completion increment — 7 November 2026

### Requisition conversion

`POST /api/v1/procurement/requisitions/{id}/convert-to-order` converts an approved
requisition into a draft PO using its original branch, products and requested quantities.
The caller selects the supplier, currency and unit costs. A requisition is guarded
against duplicate conversion; PO approval remains a separate control.

### RFQ and quotation comparison

`POST /api/v1/procurement/rfqs` creates an RFQ, its product/quantity lines and supplier
invitations. Invited suppliers can submit one complete quotation per RFQ. Comparison
returns line pricing, tax, delivery days and total by currency. Awarding a complete
quotation creates a draft PO and closes the RFQ; the PO must still pass its approval
workflow. Currency totals are deliberately not compared across different currencies.

### Approval policy

`PUT /api/v1/procurement/approval-rules` replaces the organization's sequential PO
approval tiers. Rules define amount ranges, level and required role. The PO approval
endpoint records one distinct approver per level, prevents the PO creator from approving,
and only releases the order after all applicable levels have approved. Approval
history is available from `/procurement/orders/{id}/approvals`. Manager/admin roles
are checked at each approval step.

### Supplier invoice matching

`POST /api/v1/procurement/supplier-invoices` validates supplier and PO identity, exact
PO unit prices, and invoice quantities against accepted, non-returned and not-yet-
invoiced inspected GRN quantities. Duplicate supplier invoice numbers are rejected by
a database unique index. Successfully matched invoice records are retained with their
line details and totals. This endpoint does not yet post an AP journal or settle payment.

### Supplier returns and performance

`POST /api/v1/procurement/goods-receipts/{id}/returns` returns previously accepted
quantities only, rejects duplicate/excess returns and insufficient stock, and writes
negative stock ledger movements with unique idempotency keys. The return records the
supplier's credit-note reference. `/procurement/supplier-performance` reports PO/GRN
counts, delivered/accepted quantities and acceptance rate.

### Database, UI and tests

Migration `0016_procurement_completion` adds approval tiers/actions, RFQs/invitations/
quotes, supplier invoices and supplier returns. The procurement workspace now exposes
forms for conversion, RFQs, quotation comparison/award, approval policy, invoice
matching, supplier returns and performance reporting. Automated tests cover payload
constraints, model/table registration, OpenAPI route registration and workspace
controls. CI must pass migration upgrade, downgrade/re-upgrade, compilation and pytest.


## Procurement settlement and supplier governance increment

Branch: `feature/procurement-settlement-governance`; migration `0033_procurement_workflows`.

### Supplier settlement and remittance
- `POST /api/v1/procurement/supplier-settlements` creates an idempotent settlement instruction with one or more allocations to posted AP invoices for the same supplier, currency and branch.
- Allocations are locked and checked against each AP invoice's remaining balance. The payment account must be an active asset account and settlement currency must equal the organization's base currency.
- Manual/bank-transfer instructions remain pending verification until an authorized manager confirms the external reference. M-Pesa supplier payouts use Safaricom Daraja B2C, configured initiator/security credential and HTTPS result/timeout callbacks.
- Daraja initiation is persisted before the network call. Callback tokens are high-entropy and only their SHA-256 hashes are stored. Supplier payouts use the same configured B2C result/timeout URL base as the existing POS refund integration; the shared `/api/v1/integrations/mpesa/callbacks/b2c/result/{token}` and timeout handlers dispatch to POS refund or supplier settlement intents. Callback processing checks conversation/originator correlation, exact amount, receipt presence and duplicate receipts, with a partial unique database index for M-Pesa supplier receipts. Successful callbacks set `provider_confirmed`; a separate authorized manager verification posts the AP/cash journal and invoice-payment allocations.
- Unknown/timeout B2C outcomes are not automatically retried; reconcile with Safaricom before any new payout instruction.
- `GET /supplier-settlements/{id}/remittance` returns a remittance advice with the invoice allocation breakdown and posted journal reference.

### Credit notes and supplier statement reconciliation
- `POST /supplier-returns/{return_id}/post-credit-note` converts returned accepted quantities into a posted supplier AP credit note against the AP invoice linked to the matched procurement bill.
- It allocates quantities to the original AP invoice lines, subtracts previously posted credit-note quantities, reverses the expense/asset and input-tax accounts, debits AP, and posts a balanced journal in an open fiscal period.
- Supplier statements can be imported, matched line-by-line to original gross AP invoices, AP payments, posted supplier credit notes or consolidated supplier settlement remittances, then reconciled only when every line is matched and opening balance plus statement movements equals closing balance.

### Delegated approvals and supplier portal
- Delegations are tenant-scoped, time-bounded, branch-aware, auditable and reject overlapping active windows for the same principal. A delegate can approve only the next applicable purchase-order approval tier for the delegated principal's role; the creator cannot approve their own order. Managers can escalate a pending tier to a higher-authority approver through a time-limited substitution.
- Supplier portal tokens are random, stored as SHA-256 digests, scoped to one supplier, expiring and revocable. The portal supports invited RFQs, quote submission, purchase-order details, supplier invoices and delivery updates. Tokens are shown only once at creation.

### Discrepancy and reconciliation controls
- Invoice discrepancies can be opened against matched/accounted source invoices and resolved with an auditable resolution note after the invoice returns to a matched/accounted state. An evidence-based auto-resolution action rechecks purchase-order prices, accepted/returned receipt quantities, source/AP totals and duplicate references; unresolved discrepancies remain open for manual correction.
- `GET /accounting-reconciliation` compares procurement source invoice gross values to AP net values after posted supplier credits, checks each settlement allocation against its AP payment record, verifies AP-control debits and cash/bank credits in the posted journal, and requires the cash journal line to be matched to an imported bank statement line.

### API routes added
- `POST /supplier-invoices/{id}/integrate-to-ap`
- `POST/GET /supplier-settlements`
- `POST /supplier-settlements/{id}/verify`
- `GET /supplier-settlements/{id}/remittance`
- `POST /supplier-settlements/callbacks/b2c/result/{token}`
- `POST /supplier-settlements/callbacks/b2c/timeout/{token}`
- `POST/GET /approval-delegations`, `POST /approval-delegations/{id}/revoke`
- `POST /orders/{id}/approve-as-delegate`
- `POST /supplier-portal/tokens`, `POST /supplier-portal/tokens/{id}/revoke`
- `GET /supplier-portal/rfqs`, `POST /supplier-portal/rfqs/{id}/quotes`
- `GET /supplier-portal/purchase-orders`, `GET /supplier-portal/purchase-orders/{id}`
- `GET /supplier-portal/invoices`, `POST /supplier-portal/delivery-updates`
- `POST /supplier-statements`, `GET /supplier-statements/{id}`
- `POST /supplier-statements/{id}/lines/{line_id}/match`, `POST /supplier-statements/{id}/reconcile`
- `POST /supplier-returns/{id}/post-credit-note`
- `POST /supplier-invoices/{id}/discrepancies`, `POST /invoice-discrepancies/{id}/resolve`
- `GET /accounting-reconciliation`

### Production boundaries and release gates
- Migration `0033_procurement_workflows` adds durable settlement/allocation, delegation, portal-token, discrepancy and supplier-statement records. Alembic registers the new mapped models.
- The M-Pesa path requires production Daraja B2C entitlement, Safaricom-approved initiator and encrypted credential, public HTTPS callbacks, production secrets and provider UAT. Sandbox checks do not prove production disbursement.
- Bank-transfer settlement is recorded and manager-verified; there is no direct bank API initiation in this increment. Bank reconciliation uses the existing accounting statement matching workflow.
- Supplier delivery updates are supplier-reported events, not GPS/carrier tracking. Email delivery of remittance advice and automated supplier notifications require configured outbound messaging and are not claimed here.
- Invoice discrepancy records support auditable exception resolution; they do not silently rewrite supplier invoices or override price/quantity/tax controls.
- Run migration upgrade, downgrade/re-upgrade, Python compilation, the full pytest suite, PostgreSQL concurrency tests and end-to-end provider/bank UAT before merge/deployment. Do not regard the branch as verified until its latest CI checks pass.


## Versioned purchase-order amendments

The amendment workflow is implemented in the OneCore repository. Production acceptance remains gated on migration, API, frontend and PostgreSQL acceptance evidence.

- An organization manager creates a versioned amendment against an approved, partially received or received PO. The proposal stores immutable before/after values and a reason; it does not immediately mutate the PO.
- Supplier portal tokens must carry the explicit `acknowledge_amendments` scope. Suppliers can list proposals for their own POs and accept or reject each pending version. Rejection requires a reason.
- A buyer manager can approve only a supplier-acknowledged amendment. Approval locks the PO and affected PO lines, verifies the proposal's before-values have not changed, and rechecks received and invoiced quantities before applying the amendment atomically.
- A quantity cannot be reduced below quantities already received or invoiced. Unit cost cannot be changed after a supplier invoice exists for that PO line.
- Concurrent pending amendments are rejected. All actions are tenant-scoped and branch-checked for organization users.

API:
- `POST /api/v1/procurement/orders/{order_id}/amendments`
- `GET /api/v1/procurement/supplier-portal/purchase-orders/{order_id}/amendments`
- `POST /api/v1/procurement/supplier-portal/purchase-orders/{order_id}/amendments/{amendment_id}/respond`
- `POST /api/v1/procurement/orders/{order_id}/amendments/{amendment_id}/approve`

Migration: `0109_procurement_amendments`, reversible after `0105_pos_peripheral_delivery_retry_lease`.


## Supplier delivery milestones

Migration `0110_procurement_delivery_milestones` adds tenant-owned, branch-checked delivery plans linked to individual purchase-order lines.

- Buyers can create one or more future, timezone-aware delivery milestones against an approved PO.
- Each milestone records a positive expected quantity, expected delivery timestamp, sequence number, and supplier acknowledgement state.
- The API locks the PO and PO lines while validating that newly scheduled quantities plus existing active milestones and received quantities do not exceed the ordered quantity.
- Supplier portal tokens must carry the `delivery_updates` scope. Suppliers can view milestones for their own purchase orders and accept or reject each pending milestone; rejection requires a reason.
- Supplier acknowledgement is recorded with the portal token's issuing user and timestamp. It does not create a goods receipt, increase stock, or imply carrier tracking.
- Buyer milestone list access is organization- and branch-scoped; the new table has forced PostgreSQL RLS.

API:
- `POST /api/v1/procurement/orders/{order_id}/delivery-milestones`
- `GET /api/v1/procurement/delivery-milestones`
- `GET /api/v1/procurement/supplier-portal/purchase-orders/{order_id}/delivery-milestones`
- `POST /api/v1/procurement/supplier-portal/purchase-orders/{order_id}/delivery-milestones/{milestone_id}/respond`

This records supplier-confirmed planned dates, not actual shipment tracking, proof of delivery, or automatic GRN creation. PostgreSQL concurrency and supplier-portal end-to-end acceptance remain release gates.


## Delivery receipt evidence and supplier performance analytics

Migration `0111_procurement_delivery_receipt_evidence` adds an optional, unique goods-receipt-line reference and actual receipt timestamp to each delivery milestone.

- A buyer can complete a supplier-acknowledged milestone only by linking an inspected GRN line from the same PO and PO line.
- The received quantity and accepted quantity must both exactly match the milestone quantity. Rejected or partially accepted deliveries cannot falsely complete a milestone.
- A GRN line can be used as evidence for only one milestone.
- The actual receipt timestamp is taken from the persisted GRN creation time, not a client-supplied date.
- Supplier delivery analytics calculate on-time/late milestone counts, on-time percentage and average variance days using linked, inspected GRN evidence only.
- A CSV export is available for the same tenant- and branch-scoped analytics.

API:
- `POST /api/v1/procurement/delivery-milestones/{milestone_id}/confirm-receipt`
- `GET /api/v1/procurement/supplier-performance/delivery-analytics`
- `GET /api/v1/procurement/supplier-performance/delivery-analytics.csv`

This measures recorded GRN receipt time; it is not carrier GPS tracking or independent third-party proof of delivery. Validate reporting against PostgreSQL staging data before release.



## Procurement master-data and purchase-order CSV exports

The API exposes read-only CSV exports for organization suppliers and purchase orders.

- `GET /api/v1/procurement/suppliers/export.csv` exports supplier identity and contact/tax-reference fields for the active organization.
- `GET /api/v1/procurement/orders/export.csv` exports one row per PO line (and one row for a PO with no lines), including supplier, branch, status, ordered/received quantities and unit cost.
- `GET /api/v1/procurement/supplier-invoices/export.csv` exports supplier invoice headers and matched invoice-line quantities/prices, joined to the supplier and PO.
- `GET /api/v1/procurement/goods-receipts/export.csv` exports GRN headers and line-level received, accepted and rejected quantities, including inspection timestamps and rejection reasons.
- The exports require procurement read permission, enforce organization scoping, and cap a single response at 10,000 rows rather than silently returning a truncated file.
- Branch scope is applied in SQL before rows are returned.
- Text values that could be interpreted as spreadsheet formulas are prefixed to prevent formula execution when opened in spreadsheet software.

The customer workspace exposes authenticated download actions for supplier, PO, invoice, GRN and delivery-analytics CSV endpoints. Supplier-master CSV import is documented separately below; PO, invoice and GRN bulk imports remain outstanding.


## Supplier CSV import

- `POST /api/v1/procurement/suppliers/import/preview` accepts a JSON body with `csv_text`. The CSV header must be exactly `name,email,phone,tax_pin`; files are limited to 1 MB and 500 supplier rows.
- The preview normalizes email to lowercase and tax PIN to uppercase, validates required names, email and phone lengths, detects duplicate email/tax PIN values within the file and checks existing supplier identities in the active organization.
- The preview returns row-level errors and up to 20 normalized rows. A preview is advisory; the import endpoint repeats all validation and duplicate checks.
- `POST /api/v1/procurement/suppliers/import` creates the batch atomically. It locks the organization row and rechecks duplicates before inserting, so concurrent imports and manual supplier creation serialize through the same organization lock.
- Any validation error or existing email/tax PIN duplicate rejects the entire batch. Successful imports produce one audit event. Manual supplier creation now applies the same email/tax PIN duplicate check and organization lock. The customer workspace provides a guided file picker, shows the validation result, and requires an explicit confirmation before the import request is sent.

The import is intentionally supplier-master only; PO, invoice and GRN bulk imports remain separate work because they require foreign-key resolution and transaction-specific controls.


## GRN receipt-cost layers (valuation foundation)

When an inspected GRN belongs to a branch with exactly one active inventory warehouse, inspection now creates a receipt-linked inventory batch for each accepted GRN line. The batch records the accepted quantity and the corresponding purchase-order line unit cost; its lot reference is deterministic from the GRN and receipt-line IDs. The stock movement is linked to that same warehouse. Rejected quantities never create inventory batches or stock movements.

The inspection response and audit detail report how many lines were batch-managed. To preserve existing GRN workflows, branches with zero or multiple active warehouses retain the legacy unbatched movement path rather than selecting a warehouse arbitrarily. Such receipts continue to use the existing product-cost fallback in inventory valuation and are not eligible for landed-cost capitalization until a warehouse is explicitly resolved.

This is the receipt-linked batch valuation foundation. The later landed-cost workflow below adds AP-backed allocation and independent capitalization into batch valuation. GRN inspection itself does not create a landed-cost journal; foreign-currency/tax treatment, consumed-cost accounting reconciliation, reversals and PostgreSQL concurrency acceptance remain release gates.


## Landed-cost capitalization workflow

Inspected accepted GRN lines are linked to their exact inventory batches. Migration 0110 backfills the deterministic GRN lot references already present in older batch-managed receipts before creating new landed-cost records. A landed-cost document (freight, duty, insurance or handling) is created against an inspected GRN using value-, quantity- or equal-weight allocation. The endpoint creates a supplier AP draft with the inventory asset account as its debit mapping and a pending maker-checker approval. It does not capitalize inventory while the AP bill is still a draft.

After the normal accounting invoice approval workflow posts the linked AP bill, a different authorized manager calls `POST /api/v1/procurement/landed-costs/{id}/capitalize`. Capitalized allocation amounts follow the original receipt batch and are prorated against remaining batch quantity in both FIFO and weighted-average inventory valuation. Replays are idempotent; the landed-cost total must equal the sum of its allocation rows.

Routes: `POST /api/v1/procurement/goods-receipts/{receipt_id}/landed-costs`, `GET /api/v1/procurement/landed-costs`, and `POST /api/v1/procurement/landed-costs/{landed_cost_id}/capitalize`.

The migration `0110_inventory_landed_costs` adds receipt-to-batch linkage and tenant-RLS-protected landed-cost headers and allocations. This initial slice requires a single active warehouse on the GRN branch (the current GRN batch-management rule) and base-currency supplier bills. Tax treatment for freight/duty bills and staging reconciliation against the general ledger remain acceptance checks.


## Landed-cost accounting and requisition-to-payment

### Landed-cost bill and allocation

Inspected accepted GRN lines are linked to their exact inventory batches. `POST /api/v1/procurement/goods-receipts/{receipt_id}/landed-costs` creates a supplier AP draft for freight, duty, insurance or handling. Allocation supports `value`, `quantity` or `equal` bases and distributes rounding residue to the final eligible receipt line so the allocation sum equals the invoice subtotal.

The bill debits the selected inventory asset account and credits the selected AP control account through the existing accounting invoice approval/posting flow. Optional recoverable tax is mapped separately to an input-tax asset account; tax is not included in the capitalized batch allocation. The invoice remains a draft pending maker-checker approval. The creator cannot capitalize their own landed-cost document.

Only after the linked AP invoice is posted may an independent manager call `POST /api/v1/procurement/landed-costs/{id}/capitalize`. The capitalized amount follows its original GRN batch and is included in FIFO and weighted-average valuation, prorated for remaining batch quantity. Replays return the existing result. `GET /api/v1/procurement/landed-costs` lists the tenant-visible documents.

### Requisition-to-payment lifecycle

1. Create and submit a requisition; an authorized independent reviewer approves or rejects it.
2. Convert the approved requisition to a draft PO, selecting the supplier, currency and line prices.
3. Submit the PO through its configured approval tiers. Supplier acknowledgement/amendment controls remain separate from buyer approval.
4. Create a GRN against an approved/partially received PO. Inspect every line; accepted quantities alone create inventory movements and, when the branch has exactly one active warehouse, receipt-linked batches.
5. Match the supplier invoice against PO prices and accepted, non-returned GRN quantities. Integrate the matched invoice to a draft AP bill using explicit ledger account mappings.
6. Add any separate landed-cost supplier bills against the inspected GRN. Approve and post each AP bill through the normal accounting maker-checker flow, then capitalize landed costs independently.
7. Create supplier settlements against posted AP invoices. M-Pesa payouts require successful provider callback confirmation; manual/bank transfers require independent verification against imported bank evidence. Verification posts the cash/AP journal and payment allocations.
8. Reconcile supplier statements and bank statements; unresolved discrepancies remain visible and block reconciliation.

The new migration `0110_inventory_landed_costs` is reversible and enables/forces tenant RLS on landed-cost headers and allocations. The first release supports base-currency landed-cost bills and batch-managed GRNs. Foreign-currency landed costs, freight tax jurisdiction validation, multiple active warehouse branches and production accounting UAT remain explicit release gates.

GRN inspection accepts an optional `expiry_date` for each receipt line and stores it on the linked inventory batch (valid through the stated calendar day). A GRN line that supplies an expiry date must be batch-managed; the API rejects expiry metadata when the branch has zero or multiple active warehouses rather than silently losing the expiry control.