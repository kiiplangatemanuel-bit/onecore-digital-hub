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


### Procurement variance and partial-flow acceptance matrix

Run this matrix using an isolated PostgreSQL database and disposable organization/branch fixtures. These cases are release-blocking; SQLite contract tests are not substitutes for PostgreSQL row-lock acceptance.

| Scenario | Fixture / action | Required result |
|---|---|---|
| Exact three-way match | PO 10 units at KES 125.00; inspected GRN accepts 10; invoice bills 10 at KES 125.00 | Match succeeds; subtotal KES 1,250.00; AP integration creates one payable |
| Price variance below, at and above tolerance | Submit invoice unit price below, equal to, and above PO price | Current policy is strict zero tolerance: only exact unit-price equality succeeds; below/above are 409 conflicts. Any future tolerance must be explicit, approved, currency-rounded and audited—not implicit |
| Delivered quantity variance | Deliver 12 against PO 10 | GRN creation must reject over-receipt or require an approved PO amendment before accepting the excess |
| Accepted/rejected variance | Receive 10; inspect 8 accepted and 2 rejected with reason | Only 8 enter inventory and invoice-eligible quantity; rejected 2 cannot be invoiced |
| Partial delivery | PO 10; receive/inspect 4, then receive/inspect 6 on a second GRN | Both receipts are independently auditable; accepted aggregate becomes 10; no duplicate stock posting |
| Partial invoicing | Accepted 10; invoice 4, then invoice 3, then invoice 3 | All three invoices may match; cumulative matched/accounted quantity is 10 |
| Over-invoice | Accepted 10; prior invoice 4; attempt invoice 7 | Reject atomically; existing invoices and accepted stock remain unchanged |
| Return before invoicing | Accepted 10; return 2; invoice 9 | Reject; maximum invoice-eligible quantity is 8 |
| Price variance plus partial | Accepted 4 of 10; invoice 2 at exact PO price, then invoice 2 at a different price | First matches; second is rejected even though quantity remains |
| Concurrent invoice match | Two independent PostgreSQL transactions invoice overlapping quantities against the same PO/GRN | PO/PO-line locks serialize both; total committed invoice quantity never exceeds accepted less returned quantity; loser receives conflict |
| Inspection versus invoice race | One transaction inspects a pending GRN while another invoices the same PO | Shared PO-first lock order prevents invoice from observing a partially updated inspection |
| Return versus invoice race | Concurrent supplier return and invoice against same accepted GRN quantity | Shared PO-first lock order ensures committed return + invoice quantities never exceed accepted quantity |
| Duplicate invoice | Replay same supplier invoice number or idempotency payload | Unique tenant-scoped invoice identity / conflict; no duplicate AP integration |
| Positive bank evidence | Import draft statement debit for exact bank account, exact provider reference, exact amount, exact payment date and same branch; verify settlement | Settlement posts once; AP payment and cash journal are created atomically; statement debit is linked to the posted cash journal line |
| Negative bank evidence | Try missing evidence, wrong account, wrong reference, wrong sign, wrong amount, already-matched line, closed statement, out-of-period date or branch mismatch | Reject with 409; settlement remains pending, AP balance unchanged, no journal/payment created |
| Independent supplier statement | Import supplier statement; match invoice/payment/credit note/settlement; reconcile opening + movements to closing | Every line matched exactly once; supplier statement balance agrees with AP subledger and credits/payments; unexplained difference blocks reconciliation |
| Independent bank reconciliation | Reconcile supplier settlement to imported bank debit and posted cash journal line | Supplier settlement, AP payment allocation, journal cash credit and bank debit agree by amount/reference/date/account; no client-supplied reference is treated as proof |

Required PostgreSQL evidence to attach to the PR:
- Test database engine/version and migration head; run migrations from an empty database and from the previous supported head.
- Transaction IDs/thread barrier used for each concurrent test, committed/rejected outcomes, and before/after accepted, returned, invoiced and stock quantities.
- Proof that exactly one journal/payment/stock movement exists after retry and concurrent replay.
- Two-tenant and branch-crossing negative cases proving a foreign tenant cannot inspect, invoice, return, settle or reconcile another tenant's records.
- Seed and teardown instructions; no production database or live supplier payout is permitted.

Current implementation policy and known boundary:
- Invoice unit price must exactly equal the approved PO line unit cost (zero variance tolerance).
- Partial invoice quantity is cumulative across inspected GRNs and prior pending-match/matched/accounted invoices, less posted supplier returns.
- Supplier bank-transfer/manual verification requires a matching unmatched debit line imported into the same organization's bank statement; M-Pesa requires a successful verified Daraja B2C callback.
- Positive SQLite evidence-path coverage is useful for business logic regression, but only PostgreSQL integration runs prove row-lock/concurrency behavior.


## Independent bank settlement and card-terminal provider acceptance

### Bank settlement evidence (provider-neutral)
Use a disposable staging organization and a bank statement imported through the normal statement-import path. Do not manufacture a bank evidence row directly for the positive acceptance case.

- Positive: import a debit line with the exact tenant, bank account, branch, provider reference, amount and payment date; settle the matching AP payment; verify the imported line is consumed once and linked to the posted cash journal line in the same database transaction.
- Negative: reject a manually typed reference without an imported statement line.
- Negative: reject wrong tenant, bank account, branch, reference, amount, currency or payment direction.
- Negative: reject a statement line already matched, reconciled or consumed by another payment.
- Negative: reject a duplicate settlement request and prove that no second cash journal or AP payment is posted.
- Recovery: force a transaction failure between evidence selection and journal posting; verify rollback leaves both payment and evidence unconsumed.
- Reconciliation: compare supplier statement, AP open-item balance, imported bank statement, cash journal and settlement record. Investigate unmatched items; do not auto-clear differences.

### M-Pesa provider acceptance (Safaricom Daraja sandbox)
- Verify callback signature/transport validation and callback correlation to the exact checkout or supplier payout intent.
- Accept only a provider-confirmed successful result with exact amount, currency, account/phone identity and merchant reference.
- Reject invalid credentials, invalid callback, unknown checkout, wrong amount, duplicate receipt, replay, wrong tenant and out-of-order terminal states.
- Simulate timeout after provider submission; query provider status before retrying and preserve an unknown/pending state until resolved.
- Deliver success/failure callbacks more than once and out of order; verify idempotent state transitions and one accounting posting.
- Verify settlement batch totals against independently imported bank evidence. A callback is not itself bank settlement evidence.

### Physical card-terminal acceptance (real acquirer sandbox and device)
- Register a real provider terminal ID against the correct staging branch and verify provider connection/health without exposing credentials to the browser.
- Execute approved, declined, cancelled, timed-out and interrupted card-present transactions using the physical device.
- For approval, independently compare provider transaction ID, merchant reference, terminal ID, amount and currency with the OneCore payment before recording the tender and posting the accounting link.
- Test mismatched amount, currency, terminal, merchant reference and transaction ID; each must be rejected/quarantined without marking the payment settled.
- Test duplicate authorize requests with the same idempotency key, concurrent authorize attempts, unknown outcomes and status polling; never submit a second charge while the first outcome is unresolved.
- Test signed webhook success, invalid signature, malformed payload, oversized payload, replay, duplicate delivery and wrong-tenant reference.
- Verify provider query and webhook races converge on one terminal state and one accounting posting.
- Test reversal/void/refund with the acquirer and verify that a refund is not complete until provider confirmation.
- Reconcile terminal batch totals and fees against the acquirer settlement report and imported bank statement. Record terminal/device serial, acquirer merchant ID, provider transaction ID and masked card metadata only; never store PAN or CVV.

### Evidence required to close provider acceptance
Attach a dated staging run record containing the API and frontend commit SHAs, provider/acquirer and sandbox environment, terminal model/firmware, test case, masked provider reference, expected/actual amount and currency, webhook/request correlation ID, resulting payment and journal IDs, reconciliation result, tester and pass/fail outcome. Redact all secrets and cardholder data.

Provider adapter unit tests or mocked responses do not establish real provider acceptance. Until valid sandbox credentials, a physical terminal, acquirer test access and independent settlement files are available, mark M-Pesa and card-terminal acceptance as **pending external verification**. Never use live customer funds or production payment credentials for this release gate.
