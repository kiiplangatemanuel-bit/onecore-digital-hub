# OneCore POS checkout, receipts and controlled returns

The POS workflow now covers server-priced checkout, stock deduction, tender allocation,
cashier shifts, denomination-based close, independent shift review, sale receipts,
partial/full returns, provider-evidenced refunds, cash controls, offline sync/conflict
review, trusted devices, loyalty, printer/drawer commands, local hardware bridge,
card-terminal adapters and a POS-to-general-ledger accounting bridge. Production
readiness still depends on provider, physical-device, PostgreSQL concurrency and
customer acceptance testing; a sandbox or API acknowledgement is not proof of live
settlement or physical print quality.

## Checkout and offline synchronization

- `GET /api/v1/pos/catalog?branch_id={branch_id}`
- `GET /api/v1/pos/shifts/current?branch_id={branch_id}`
- `POST /api/v1/pos/shifts/open`
- `POST /api/v1/pos/shifts/{id}/close`
- `POST /api/v1/pos/sync`

Checkout prices are read from the tenant product catalogue (`sale_price`), not
accepted from the client. The sale API validates an open shift owned by the cashier
at the selected branch, validates tenant product ownership, checks branch stock,
and requires payment allocations to equal the server-calculated total. A sale and
its inventory issue movements, lines and payment records are committed atomically.
Client transaction IDs are tenant-unique; a canonical request hash makes identical
replays idempotent and conflicting reuse return HTTP 409.

Shift close compares denomination-counted cash with opening float, cash sales,
cash-in, cash-out/safe drops and confirmed cash refunds, then records the variance
for independent review. Credit tenders remain unsettled receivables. M-Pesa is only
settled after a verified Daraja callback; card terminal and bank-transfer settlement
require their provider or imported bank-statement evidence respectively.

## Sale receipts and returns

- `GET /api/v1/pos/sales/{sale_id}` returns a tenant- and branch-scoped receipt
  payload, including original sale lines, payment tender records and remaining
  returnable quantity for each line.
- `POST /api/v1/pos/sales/{sale_id}/returns` records a partial or full return.
  The caller must hold the tenant `manage` permission (supervisor/manager).
- A return can only reference lines from the original posted sale. Quantities already
  returned are aggregated and a new return cannot exceed the remaining sold quantity.
- Refund allocations must equal the server-calculated return value and cannot exceed
  the remaining recorded original tender for each refund method. Unsettled credit
  tender is not treated as collected funds.
- Return stock is added through append-only inventory receipt movements in the
  original sale branch. Return IDs are tenant-unique and canonical request hashes
  protect safe retries; conflicting reuse returns HTTP 409.
- Cash and bank-transfer refund rows remain operational records until independently confirmed. Configured physical card-terminal refunds can be initiated against the original provider-confirmed card payment and are recorded only after the provider refund response/status is validated. M-Pesa refunds can be sent through the Daraja B2C flow and are marked paid only after a successful result callback.
- Return valuation uses the original tax-inclusive discounted line snapshots.
  POS returns create a pending accounting bridge until every allocated payout is confirmed.

## Browser offline behavior and shift controls

The POS shell can be cached after the first authenticated visit. The branch catalogue,
pending transactions and a bounded 24-hour local session envelope are encrypted with
AES-GCM in IndexedDB using a non-extractable key. The service worker attempts
Background Sync where supported; foreground online, tab-focus and manual retry paths
remain available. Server sync revalidates stock, shift ownership, device lease,
permissions and idempotency. Offline revocation cannot take effect until reconnect;
expired sessions or closed shifts can require re-authentication and supervisor review.

Shift close is a two-stage control: the cashier submits the denomination count and
the server calculates expected cash and variance; a separate authorized reviewer
accepts or rejects the close. Cash movements are append-only, reference- and
idempotency-protected, and cash refunds are included once only after linked cash-out
verification. See the trusted terminal, offline security and hardware sections below
for supported device behavior and limitations.

## POS operational acceptance gates

- Configure tenant POS accounting mappings and verify every sale and return has one
  balanced, branch-scoped journal link. Use the pending integration report to repair
  missing mappings and post pending/backfilled sources; investigate every failure reason.
- Reconcile cash, card clearing, bank clearing, M-Pesa clearing, credit receivables,
  sales revenue, discounts, output tax and sales returns against the source sale,
  provider statement and posted journal.
- Run PostgreSQL concurrency tests for duplicate checkout, stock races, shift close,
  refund allocation, provider callback replay and multiple tills.
- Complete Daraja and acquirer sandbox/provider UAT. Co-operative Bank terminal
  support requires its official ECR/terminal SDK or protocol and a real terminal test;
  generic REST support does not establish bank certification.
- Complete a supported printer/drawer model and operating-system matrix, and verify
  physical receipt quality, drawer kick, failure recovery and device revocation.
- Complete two-tenant/two-branch authorization tests, offline expiry/recovery tests,
  accessibility review, performance testing, security review and customer UAT.

## Product tax and controlled POS discounts

Product tax is configured on the tenant-owned inventory product using `tax_rate` (percentage, 0–100). The POS catalogue exposes this configured rate; the client cannot choose or override it at checkout. The rate is snapshotted on every posted sale line so later product tax edits do not rewrite historic receipts.

Checkout supports a per-line `discount_percent` (0–100). Any non-zero discount requires the caller's `manage` permission; ordinary cashier checkout remains available with zero discount. Offline request hashes include the discount percentage, preventing a queued transaction ID from being replayed with different discount terms.

Calculation order is explicit:
1. Gross line subtotal = rounded unit price × quantity.
2. Discount = rounded subtotal × discount percentage.
3. Taxable base = subtotal − discount.
4. Tax = rounded taxable base × product tax rate.
5. Line total = taxable base + tax.

Sale headers and receipt responses include subtotal, discount, tax and final total. Each sale line stores its original tax and discount snapshot.

Partial and full returns now use the original tax-inclusive discounted line value rather than the unadjusted unit price. Returned discount and tax values are also snapshotted. When the final outstanding quantity on a line is returned, the return absorbs any prior rounding residue so cumulative returns cannot exceed the original line total.

### Boundaries

- Tax percentages are organization-configured product settings; no automatic KRA tax category mapping, VAT exemptions, withholding tax, eTIMS device certification, invoice numbering compliance or statutory filing is asserted.
- Discounts are controlled by the existing `manage` permission, not a configurable threshold/approval matrix. Per-cashier discount limits and manager override PINs remain future work.
- M-Pesa B2C payout is supported for eligible refunds; cash/card/bank payout execution
  remains manual. A B2C timeout is treated as an uncertain outcome and must be reconciled
  with Safaricom before retrying to avoid duplicate disbursement.
- The tax/discount calculation is tax-exclusive and rounds monetary line amounts to two decimal places. Confirm applicable product tax treatment with the organization's tax adviser before production use.


### Product tax administration

- Inventory product creation accepts a configured `tax_rate` percentage.
- `PATCH /api/v1/inventory/products/{product_id}/tax-rate` updates a product's rate and writes an audit event; manage permission is required.
- The Inventory workspace provides the manager-only tax-rate update form.
- New POS transactions snapshot the rate. Existing sale lines and receipts are immutable when the product configuration changes.


## Automatic POS-to-accounting journals

Posted POS sales and approved POS returns now create their corresponding general-ledger journal automatically in the same database transaction as the source POS record whenever the organization has configured its POS ledger mapping. This prevents a source sale/return from committing while its generated journal is only half-written.

Configure tenant-owned active accounts through `PUT /api/v1/accounting/pos-mapping` (manager permission):
- Cash tender → cash asset account
- Card tender → card clearing asset account
- Bank tender → bank clearing asset account
- Credit tender → receivables asset account
- Net sales → sales revenue
- Discounts → sales discounts (contra-revenue)
- Output tax → output tax liability
- Refunds → sales returns (contra-revenue), with tax reversed separately

A sale journal debits each tender/receivable account and discounts, then credits net sales and output tax. A return journal debits sales returns and reverses the tax liability, then credits the relevant refund tender/clearing accounts. Monetary amounts are rounded to two decimal places and each journal is checked for exact debit/credit equality before posting.

- `GET /api/v1/accounting/pos-mapping`
- `PUT /api/v1/accounting/pos-mapping`
- `GET /api/v1/accounting/pos-integrations?status=pending|posted`
- `POST /api/v1/accounting/pos-integrations/post-pending`

Every source has one unique organization/source-type/source-ID bridge link. Replays do not create duplicate journals. When mappings are not configured, or a source date falls in a closed fiscal period, the POS transaction remains operationally recorded and its bridge link stays pending with a reason. After correcting the mapping or period issue, an authorized manager can post pending integrations. The backfill endpoint discovers legacy sales/returns that predate the bridge and processes them in bounded batches. The integration list is branch-scoped.

The mapping uses the organization's chart of accounts and base currency. POS currency must therefore be consistent with the accounting base currency; foreign-currency conversion, payment-gateway settlement, card/M-Pesa execution and bank reconciliation are not performed by this bridge. Finance must verify account classification and statutory tax treatment before production use.


## Safaricom M-Pesa Daraja collections and refunds

The POS accepts an `mpesa` tender allocation as **unsettled**. After the POS sale is
synchronized, an authorized manager initiates an STK Push using
`POST /api/v1/integrations/mpesa/pos/sales/{sale_id}/payments/{payment_id}/stk-push`
with a Kenyan phone number. The customer must approve the prompt on their handset.
The initiation response is not proof of payment. Only a matching Daraja STK callback
with a successful result, matching CheckoutRequestID, exact amount and a receipt
number changes the tender to recorded and retries the pending POS journal.

Payment status is available at
`GET /api/v1/integrations/mpesa/pos/sales/{sale_id}/payments`.
Duplicate callbacks are idempotent. Callback URLs contain high-entropy one-time tokens;
only token hashes are stored. Callback handlers do not require a logged-in user.

For refunds, the return flow can record an `mpesa` refund allocation as pending.
A manager initiates its B2C disbursement through
`POST /api/v1/integrations/mpesa/pos/returns/{return_id}/refunds/{refund_id}/b2c`.
The refund is marked recorded only after a successful B2C result callback with a
transaction receipt. Timeouts and failed results do not claim that money was sent.
B2C requires an approved Daraja shortcode, initiator name, pre-encrypted security
credential, and registered result and timeout callback URLs. A B2C intent in
`initiating`, `pending`, `success`, `unknown`, `timeout` or `exception`
cannot be submitted again automatically. In particular, transport failures and
timeouts are ambiguous provider outcomes; reconcile the transaction with Safaricom
before any manual retry. Only a definitive provider rejection/failure is eligible
for a new attempt.

A callback may arrive before the initiation HTTP response is saved. The one-time
callback token can bind that first callback to its provider checkout/conversation ID,
and the later initiation response is checked against the callback-bound ID instead
of overwriting a completed result. This preserves successful collections/refunds
even when the provider response races the callback or the client connection drops.

M-Pesa receipt references are unique within an organization for payment tenders and
refund allocations. A receipt already allocated elsewhere is quarantined as an
exception and cannot settle a second transaction. A B2C request whose provider
correlation IDs are missing is retained as unknown and cannot be retried automatically.

A successful STK callback must include the exact checkout request ID, payer phone,
whole-KES amount and a receipt. A successful B2C callback must include the expected
conversation ID, exact transaction amount and a receipt. Missing or mismatched
provider fields put the intent into `exception` and leave the POS tender/refund
unsettled. Provider receipts are checked against previously applied receipts to
prevent duplicate settlement. The Daraja API base URL must be HTTPS on a
Safaricom-owned host. The POS creates M-Pesa tenders as unsettled; the sales journal
does not debit the M-Pesa clearing account until the successful STK callback.
Likewise, the return journal does not credit the M-Pesa clearing account until the
successful B2C result callback.

### Required environment configuration

- `INTEGRATION_MPESA_ENABLED=true`
- `MPESA_BASE_URL=https://sandbox.safaricom.co.ke` (or approved production Daraja host)
- `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`
- `MPESA_SHORTCODE`, `MPESA_PASSKEY`, and `MPESA_TRANSACTION_TYPE` (`CustomerPayBillOnline` or `CustomerBuyGoodsOnline`)
- `MPESA_CALLBACK_URL=https://your-public-host/api/v1/integrations/mpesa/callbacks`
- For B2C: `MPESA_INITIATOR_NAME`, `MPESA_SECURITY_CREDENTIAL` (Safaricom-encrypted),
  `MPESA_B2C_RESULT_URL`, and `MPESA_B2C_TIMEOUT_URL`.

STK and B2C Daraja amounts are whole KES shillings. Fractional-shilling tenders or
refunds are rejected for provider execution and must be handled by another tender
or a separately approved reconciliation process. The organization's POS accounting
mapping currently posts confirmed M-Pesa collections/refunds to the configured bank
clearing account; configure that account as the M-Pesa clearing control account.
Safaricom sandbox credentials and registered callback URLs are required for live
end-to-end verification. Production activation also requires a Safaricom-approved
shortcode and B2C permissions; these cannot be provisioned by repository code.


## POS shift reconciliation and cash management

Opening float is recorded when a cashier opens a shift. Cash-in, cash-out and safe-drop operations are append-only, tenant-idempotent records. Cash-out and safe drops require manager permission. The cash ledger is available at GET /api/v1/pos/shifts/{shift_id}/reconciliation and movements are created at POST /api/v1/pos/shifts/{shift_id}/cash-movements.

Expected till cash = opening float + recorded cash sales - recorded cash refunds + cash-in - cash-out - safe drops. Unsettled tenders and unconfirmed refunds are excluded. Shift close supports KES denomination counts (1, 5, 10, 20, 40, 50, 100, 200, 500 and 1,000) and validates their sum against the declared count. Non-zero variances are sent to manager review with approve/reject and mandatory notes; zero-variance shifts auto-reconcile. All actions are tenant/branch scoped and audit logged.


## Shift reconciliation and till cash management

Every cashier shift has a branch-scoped cash ledger. The expected till balance is
calculated from the opening float, recorded cash tenders, confirmed cash refunds,
cash-in movements, and cash-out/safe-drop movements. Unsettled M-Pesa and credit
tenders are excluded until they are recorded as collected cash.

- `GET /api/v1/pos/shifts/{shift_id}/reconciliation` returns the expected balance,
  component totals, denomination count, variance, review status and movement history.
- `POST /api/v1/pos/shifts/{shift_id}/cash-movements` records cash-in, cash-out or
  safe-drop entries. Cash-out and safe-drop require manager permission. An
  organization-scoped idempotency key prevents duplicate movement recording, and
  reusing a key with different movement details is rejected.
- Cash-out and safe-drop amounts cannot exceed the calculated available till balance.
- `POST /api/v1/pos/shifts/{shift_id}/close` requires a physical KES denomination
  breakdown; the sum must equal the declared closing cash. It snapshots expected
  cash and variance and closes the shift.
- A zero-variance shift is automatically reconciled. A non-zero variance is marked
  `pending_review`; a manager must approve or reject it with a mandatory note using
  `POST /api/v1/pos/shifts/{shift_id}/review`.
- Cash movement records are append-only operational records and produce audit
  events. Shifts and movements are tenant/branch scoped; cashiers can manage their
  own open shifts, while managers can review shifts and authorize outflows.
- The POS screen includes cash movement entry, live reconciliation, denomination
  counting, shift close and variance review controls.

This is a single-cashier shift control workflow. It does not yet provide physical
cash drawer hardware integration, multi-cashier shared tills, bank deposit
reconciliation or production till-count pilot sign-off.


## Trusted devices, offline conflict handling and operations controls

The POS completion API adds organization/branch-scoped device registration and a supervisor approval lifecycle. Device credentials are high-entropy random tokens; only SHA-256 hashes are stored, and the raw token is returned once at registration. Device APIs require the `X-POS-Device-Token` header. The POS sign-in form accepts the approved device ID and one-time token; after loading an open shift it binds that shift to the authenticated cashier and device. Bound-device sale sync validates device status, token and offline lease. Revocation immediately rejects subsequent online device API calls. Approved devices receive a bounded 24-hour offline authorization lease which a manager can renew after the device reconnects. Re-enrolment uses a new device identity; revoked identities cannot be reactivated.

- `POST /api/v1/pos/devices/register`, `POST /api/v1/pos/devices/{id}/approve`, `POST /api/v1/pos/devices/{id}/renew-offline`, `POST /api/v1/pos/devices/{id}/revoke`.
- `POST /api/v1/pos/devices/{id}/bind-shift?shift_id=...` binds an open shift to a trusted device only when the authenticated user is the shift's cashier. A device can have only one open shift bound through this workflow.
- `POST /api/v1/pos/devices/{id}/conflicts` records client-reported conflicts. In addition, `/api/v1/pos/sync` automatically records device-bound conflicts for stale/insufficient stock, closed shifts, duplicate transaction IDs with changed payloads, missing products, revoked devices and expired offline leases. Client and server snapshots are retained for supervisor review.
- `GET /api/v1/pos/conflicts` and `POST /api/v1/pos/conflicts/{id}/resolve` provide a maker/reviewer queue. Decisions are auditable. Resolution deliberately does not replay a queued sale or payment: the cashier must first reconcile tender capture, preventing duplicate charges.
- `POST /api/v1/pos/devices/{id}/sync-heartbeat` and `GET /api/v1/pos/sync/monitor` provide per-device sync status, last success, stale devices, failures and pending conflict counts.
- `GET /api/v1/pos/operations/report` aggregates posted sales, sales by branch, shift states and unsettled tender counts across the caller's permitted branch scope.

## Customer membership and loyalty

- `POST /api/v1/pos/customers`, `GET /api/v1/pos/customers?q=...`, and `GET /api/v1/pos/customers/{id}/history` maintain tenant-owned customer membership and purchase history.
- Checkout accepts an optional `customer_id` on `POSSaleSyncIn`; online and offline queued sales are linked to that tenant customer atomically when posted and earn one point per 100 currency units of sale value. Customer ID is part of the canonical offline request hash, so changing the customer on a replay is a conflict. `POST /api/v1/pos/customers/{id}/sales` remains available to link a previously posted sale. Unique sale/ledger keys prevent double earning.
- `POST /api/v1/pos/customers/{id}/rewards/redeem` performs supervisor-authorized, idempotent point redemption and refuses negative balances. Redemption is a points ledger operation; it is not automatically a cash discount or tender allocation. A configured reward-to-currency policy and checkout discount integration remain required before points can reduce an invoice total.
- Customer points and spend are tenant-scoped. Do not put payment-card data or sensitive identity documents in customer profile fields.

## Cash drawer and receipt printer bridge

- `POST /api/v1/pos/peripherals/commands` queues a receipt-print, test-print or drawer-open command for an approved device.
- The local device bridge polls `GET /api/v1/pos/devices/{id}/peripherals/commands` using the device token and acknowledges through `POST /api/v1/pos/devices/{id}/peripherals/commands/{command_id}/ack`.
- Commands are queued/delivered/completed/failed with device results. The API does not itself drive USB, Bluetooth, serial or network hardware; a signed local bridge/driver, supported printer model matrix, drawer kick-port configuration and physical acceptance test are required.

## Settlement verification and operational limitations

`POST /api/v1/pos/payments/{id}/verify-settlement` accepts bank-transfer tenders only and requires an imported `AccountingBankStatementLine` with the exact reference and positive amount. It posts a balanced settlement journal (debit bank, credit POS bank clearing) and matches the statement line to the bank-side journal line. Bank refunds use the same evidence requirement with an exact negative statement amount and the reverse settlement journal. M-Pesa payments and refunds must complete through Daraja callback verification. Physical card refunds require the original approved terminal transaction and provider refund response (`POST /api/v1/pos/refunds/{id}/terminal/execute`, then poll `/terminal/status`). Cash refunds remain pending until an exact, authorized `cash_out` movement with reference `POS-REFUND-{refund_id}` is linked through `/refunds/{id}/verify-cash-disbursement`. Cash refund movements are counted once in shift reconciliation. Card and cash refunds are not posted to the ledger until the respective provider or cash-control evidence is confirmed.

## Offline security and acceptance boundaries

The POS client now persists an encrypted 24-hour local session envelope and restores the last cashier shift and encrypted queue after a browser restart in the same profile. This is bounded recovery, not an offline authentication server: a disconnected device cannot learn that its credentials were revoked until reconnecting, and an expired JWT/closed shift can prevent queued transactions from syncing until re-authentication and supervisor review. The server-side device registry/lease is a separate control plane; binding device tokens to every checkout and validating hardware-backed device attestation remain required for high-assurance managed terminals. Browser IndexedDB/WebCrypto is not hardware-backed device attestation.

Before production sign-off, run a real device matrix covering browser/app restart during queue writes, 24+ hour offline windows, clock rollback, token theft/revocation, duplicate and out-of-order sync, concurrent stock sales, supervisor conflict decisions, payment callback races, printer paper-out/jam, drawer failure, network loss during command acknowledgement, and multi-terminal shift close. Run PostgreSQL concurrency/load and security tests plus pilot acceptance on each supported terminal/printer/drawer. Sandbox CI cannot verify live provider settlement or physical hardware.


## Trusted terminal controls and resilient synchronization

Trusted POS terminals are registered within an organization and branch, approved by a manager, bound to a cashier-owned open shift, and authenticated with a high-entropy one-time-issued device credential whose hash is stored server-side. Revocation blocks the next online request; a terminal that is disconnected cannot receive a revocation until it reconnects. The offline lease is bounded and must be renewed online.

The POS service worker uses the browser Background Sync API (onecore-pos-sync) when the browser supports it. It reads the encrypted IndexedDB session and queue, posts transactions through the same idempotent POS sync endpoint, and keeps failed/conflicting items encrypted for review. It stops at the first conflict to preserve FIFO sale order. A 401/403 pauses sync and requires the cashier to reconnect and sign in again. Browsers without Background Sync use the foreground online, tab-focus and manual retry paths. This is not a native always-on worker and browser/OS scheduling is not guaranteed.

The local AES-GCM key is non-extractable and persisted in the same browser profile as the encrypted queue/session. This protects against casual plaintext inspection but is not hardware-backed device attestation and does not protect against a compromised browser profile, malicious extension, same-origin script compromise or device administrator. Use managed devices, HTTPS, restrictive browser policies and physical access controls.

Database uniqueness guards prevent two open shifts from binding to the same trusted device and prevent duplicate non-empty customer phone numbers within an organization, including concurrent requests.

Background synchronization does not automatically initiate M-Pesa STK prompts or replay cash/card refunds. A successfully synchronized M-Pesa sale remains subject to customer approval and the authoritative Daraja callback. A supervisor decision on an offline conflict is an audited resolution record, not permission to blindly replay a possibly paid sale.


## Configurable loyalty redemption at checkout

Migration 0047 adds a tenant-scoped reward policy and immutable sale/line snapshots for redeemed points and their currency value. Managers configure points earned per 100 currency units, points required per currency unit, the maximum percentage of pre-tax discounted line value that can be redeemed, and whether redemption is enabled.

- Existing organizations without a policy retain the previous earning behavior (one point per 100 currency units); redemption remains disabled until a manager configures and activates the policy.
- Cashiers can load a customer membership balance and request a whole number of points at checkout. The API locks the customer row, verifies the live balance, applies the configured conversion, enforces the sale cap, allocates the pre-tax discount proportionally across sale lines, and recalculates each line's tax before validating payment allocation.
- Points redemption, loyalty ledger entries, sale lines, inventory movements, tenders, and POS accounting bridge creation commit in the same database transaction.
- Loyalty points are earned from the final discounted sale amount. A checkout redemption is part of the canonical offline request hash; zero-point sales preserve the legacy hash so old offline queue items remain replay-compatible.
- Point redemption is online-only because the authoritative customer balance must be checked at checkout; the API also rejects redemption requests with a missing or stale checkout timestamp. Normal zero-redemption sales continue to work offline. The legacy standalone points-deduction endpoint is disabled because it had no sale price, tender or accounting evidence.
- Receipts retain redeemed points and discount allocations. Returns restore redeemed points and reverse earned points proportionally to cumulative returned value, with idempotent loyalty ledger entries.


### M-Pesa provider statement reconciliation

- `POST /api/v1/integrations/mpesa/settlements` imports a KES Daraja/provider statement using an organization-scoped idempotency key. Only receipts already confirmed by a successful STK/B2C callback (or a provider-confirmed supplier payout) can match; amount differences, duplicate receipts and unknown references remain exceptions.
- `GET /api/v1/integrations/mpesa/settlements` lists batches and `GET /api/v1/integrations/mpesa/settlements/{batch_id}` returns their lines.
- If a statement is imported before its asynchronous provider callback arrives, an authorized finance user can call `POST /api/v1/integrations/mpesa/settlements/{batch_id}/reconcile` after the callback. This retries only `unmatched` lines, recalculates batch totals and records an audit event. It does not initiate a payment, create a journal, or auto-clear duplicate/already-imported/amount-mismatch exceptions.
- Statement matching is reconciliation evidence, not a bank transfer or journal posting. Accounting posting remains a separate controlled finance action; no settlement is inferred from a client-supplied reference.


## Local physical hardware bridge

The repository now includes \`apps/pos-bridge/\`, a workstation-side service for approved ESC/POS receipt printers and cash drawers. It supports:
- USB/office printers through an installed CUPS or Windows OS print queue;
- fixed private-LAN Ethernet printers on raw TCP 9100;
- paired Bluetooth Serial Port Profile devices through a configured COM or \`/dev/rfcomm*\` serial port (pyserial);
- explicitly mapped ESC/POS cash-drawer kick pulses.

Install and configure the bridge using \`apps/pos-bridge/README.md\` and \`config.example.json\`. The listener binds only to loopback. The browser bridge API requires an exact allowed Origin and a local bridge key. Device polling and acknowledgements use the high-entropy POS device token only; they do not require a long-lived human JWT on the cashier workstation. The device must still be approved, active and within its authorization lease. Device revocation takes effect on the next successful online poll.

The bridge accepts bounded text receipt lines only; it does not accept arbitrary printer bytes, shell commands, serial paths or network destinations from the browser. Network printers must be preconfigured with a private IP and TCP 9100. Proprietary BLE GATT printers require a vendor-specific adapter and are not claimed as supported by this bridge.

A successful API acknowledgement proves the bridge reported the command result; it does not prove paper quality or physical output. Complete real-device acceptance for each model/OS/firmware before marking it supported.


## Checkout-to-ledger, returns and shift-close acceptance

The supported end-to-end transaction sequence is:

1. Configure tenant POS ledger mappings for cash, card clearing, bank clearing, credit receivables, sales revenue, discounts, output tax and sales returns.
2. Open a cashier shift for an authorized branch. Checkout reads the server catalogue price/tax, checks stock and shift ownership, validates tender allocations, writes inventory issue movements and persists the sale atomically.
3. A posted sale automatically creates a balanced `POS-S` journal and a source link when mappings are valid. Missing mappings/currency or a closed fiscal period leave a visible pending link for later posting; the operational sale is not silently treated as reconciled.
4. Create a manager-authorized return against original sale lines. The server locks the original sale, enforces remaining returnable quantities, reverses the original line tax/discount snapshots and writes an append-only stock receipt movement.
5. Refund records remain pending until cash-out movement verification, imported bank-statement matching, M-Pesa B2C success callback or signed card-terminal provider confirmation is received. Failed/unknown provider outcomes are not treated as paid.
6. Once refund evidence is recorded, the return accounting bridge posts a balanced `POS-R` journal reversing sales/discount/tax and crediting the corresponding tender clearing/cash accounts. The original sale journal must already be posted.
7. Cashier submits denomination counts at shift close. The API calculates expected cash from opening float, recorded cash tenders, confirmed cash refunds and cash movements. Non-zero variances require an independent manager review; zero variances are recorded as reconciled.
8. Finance reviews `/api/v1/accounting/pos-integrations` and posts any pending sale/return links after correcting mappings or period issues. Bank and M-Pesa settlement journals require independent external evidence.

Acceptance tests must cover split tenders, tax and discounts, partial returns, cumulative return caps, duplicate checkout/return/callback requests, failed/timeout provider refunds, cash refund cash-out evidence, terminal refund status, branch isolation, shift variance review and balanced GL totals. Hardware acceptance must separately test the actual terminal/printer/drawer bridge and provider sandbox/live certification; API command acknowledgement is not proof that a physical device completed the action.
## Checkout-to-ledger reconciliation

Every posted checkout invokes `post_pos_source` inside the same database transaction as the sale, stock issue movements, tender records and hardware print/drawer commands. If the POS account mapping is missing or the journal cannot be balanced, the sale remains committed with a durable `pending` accounting link; it is not silently dropped or treated as posted.

Use `GET /api/v1/accounting/pos-integrations/reconciliation` to compare tenant/branch-scoped posted sales and returns with their accounting bridge links and posted journal balances. The response identifies missing source links, pending links and reasons, missing journals, unbalanced journals, unsettled tenders and pending refunds. It returns `reconciled` only when all source-to-ledger link and journal-balance checks pass; settlement and refund evidence are reported separately.

Resolve mapping/closed-period exceptions, then use `POST /api/v1/accounting/pos-integrations/post-pending` to retry durable links or `POST /api/v1/accounting/pos-integrations/backfill` to create links for legacy sales/returns. Re-run the reconciliation report and retain the returned exception evidence.

The workspace now exposes a dedicated POS-to-ledger reconciliation resource with actions for pending posting and historical backfill. Cash/card/bank/M-Pesa refund completion remains method-specific: physical cash movements, imported bank statement lines, terminal provider confirmation or Daraja callback are required; a manually typed reference alone is not settlement evidence.

## POS hardware and refund acceptance

The workstation bridge is a local service and must be installed on the actual cashier OS. Automated bridge tests cover bounded text-only ESC/POS output, fixed drawer pulses, HTTPS-only API configuration and rejection of public network-printer destinations. API tests cover device-token-only polling, delivery leases, acknowledgement attempts, dead-lettering and tenant/branch context.

Refund settlement is deliberately tender-specific. Cash requires a recorded cash-out movement with independent verification; bank requires a matching imported bank statement line; card requires the configured terminal provider's signed refund response/status; M-Pesa requires a successful Daraja B2C callback. The legacy generic confirm-execution route now rejects requests so it cannot mark a refund paid from a manually entered reference.

No physical printer, drawer, terminal or payment-provider sandbox is available to this source-level change. Model/firmware/OS certification, real terminal provider receipts, paper output, drawer pulse, offline/reconnect and duplicate callback acceptance must be recorded in staging.
