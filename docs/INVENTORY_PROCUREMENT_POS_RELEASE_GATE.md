# Inventory, procurement and POS release gate

This checklist separates frontend verification from backend/deployment acceptance. The workspace frontend must not be marked production-ready solely because its forms render or the API accepts a request.

## Frontend and build verification

- [x] Replace raw JSON editors in Inventory, Procurement and POS create/action flows with schema-driven guided fields.
- [x] Support adding/removing object-array line items and editing nested cash-count fields.
- [x] Add Vitest coverage for multi-line editing and denomination controls.
- [ ] Pass CI lint, production build and all Vitest tests on the final PR commit.
- [ ] Run browser acceptance at desktop and mobile widths with a tenant test account.

## Inventory API acceptance (isolated test tenant)

1. Create a test product and warehouse; confirm both are visible only to the owning organization and authorized branch.
2. Seed opening stock through an auditable movement. Confirm the ledger and on-hand/available quantities agree.
3. Submit two concurrent reservations whose combined quantity exceeds available stock. The database must serialize/lock the balance so the accepted reservations never exceed available-to-promise stock.
4. Replay the same idempotency key and payload; confirm no second reservation or movement is posted. Reuse the key with a different payload and confirm a conflict.
5. Consume, release and expire reservations; confirm available quantity is adjusted exactly once.
6. Run concurrent stock movements against the same SKU/warehouse and reconcile ledger totals to the stock balance.
7. Complete a stocktake with maker-checker approval; verify only the approved variance is posted.
8. Verify valuation against the configured costing policy using a known receipt/issue fixture.

## Procurement API acceptance (isolated test tenant)

1. Create an RFQ, invite test suppliers, submit supplier quotations and compare them.
2. Award a quotation; verify it creates a draft purchase order and does not bypass PO approval.
3. Receive goods with accepted/rejected quantities and inspection evidence. Confirm only accepted stock posts to inventory.
4. Submit a supplier invoice matching the supplier, PO, accepted receipt quantities, unit prices, currency and tax totals.
5. Confirm mismatched supplier, price, over-billed quantity, duplicate invoice number and already-invoiced receipt quantities are rejected.
6. Integrate the matched invoice to accounts payable once; verify duplicate integration is idempotent.
7. Create a supplier settlement, approve it, submit it to the configured payment provider and record settlement only from provider-confirmed evidence. A submitted reference alone is not proof of payment.
8. Reconcile supplier statement, AP balance, settlement and bank/provider reference.

## POS API acceptance (isolated test tenant and provider sandbox)

1. Open a cashier-owned shift and confirm another cashier cannot mutate or close it.
2. Submit a checkout with multiple lines and payment tenders; verify the backend prices from its live catalogue and atomically records sale, stock issues and tenders.
3. Replay the same client transaction ID and idempotency key; verify no duplicate sale, stock issue or payment.
4. Submit concurrent checkouts for the final available stock. Confirm overselling is prevented and any losing checkout is rejected or held for an explicit conflict decision.
5. Return part of a sale and then attempt an over-return; the latter must be rejected. Verify refund amounts cannot exceed the original captured tender and provider refunds are not marked complete before confirmation.
6. Record cash-in, cash-out and safe drops. Verify the cash equation: opening float + cash sales - cash refunds + cash-in - cash-out/safe drops = expected till cash.
7. Close the shift with denomination counts; verify counted cash, variance and reconciliation status. Require independent review where configured.
8. Exercise payment callback races, duplicate callbacks and delayed/out-of-order provider notifications in provider sandbox.

## Tenant and branch isolation

Use two separate test organizations with distinct users and branch memberships.

- Verify each user can list and read only their own tenant's records.
- Probe a known record ID from tenant A using tenant B's token and organization header; expect 403 or non-disclosing 404.
- Repeat for branch-scoped warehouse, stock, RFQ, PO, supplier invoice, POS sale and shift resources.
- Verify a client-supplied organization header never grants membership or permission.
- Verify unauthorized create, approve, post, refund, settle and close actions fail server-side and create no business record.
- Verify audit events record actor, tenant, branch, action and correlation/idempotency key.

## Deployment prerequisites and safety

The frontend repository documents that the FastAPI backend is deployed and managed separately. Do not run mutating workflow tests against production inventory, supplier balances or customer tenders. Run the above against a dedicated seeded test tenant and payment-provider sandbox.

A live verification run requires the actual deployed HTTPS API origin, the Render service/deployment identity, two test-tenant credentials, branch/resource fixture IDs, and sandbox provider configuration. These are deployment secrets/operational inputs and must be supplied through the approved secret store, not committed to this repository or exposed in `VITE_*` variables.

Until those inputs are available and the live tests pass, mark API integration, concurrency, tenant-isolation, supplier payout and provider refund acceptance as **not yet verified**.
