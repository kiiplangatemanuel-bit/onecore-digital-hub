# Cross-industry accounting, PostgreSQL isolation and operational acceptance

**Assessment date:** 2026-11-19  
**Status:** Implementation evidence is partial; staging acceptance is not complete.  
**Safety boundary:** This register does not authorize production migrations, provider live transactions or physical terminal payment tests.

## 1. Shared accounting and reconciliation baseline

OneCore already has a shared chart of accounts, journals, fiscal periods, bank statements and statement-line matching. Several domain workflows post to that ledger, but a common cross-industry source-to-ledger acceptance contract is not yet demonstrated for every industry.

| Industry/workflow | Existing implementation evidence | Remaining end-to-end reconciliation |
|---|---|---|
| School | School fees and learner-account workflows are present in the school API/domain | Fee receipt → student balance → receivable/cash journal → bank statement; bursar reversal/refund and branch controls |
| Hospital | Healthcare accounting bridge posts clinical invoices and payments to shared journals with tenant-scoped source posting links | Admission/encounter invoice → insurer/patient allocation → receipt → GL and bank; credit note/refund and discharge balance |
| Pharmacy | Healthcare accounting posts pharmacy revenue and COGS/inventory issue; stock reconciliation compares batch quantities with inventory movements | Purchase receipt → batch valuation → dispense → COGS → sales receipt → GL; returns, expiry/write-off and branch valuation |
| Laboratory | Healthcare accounting bridge posts laboratory invoices and payments; billing reconciliation checks validated tests and invoice/GL totals | Order → specimen validation → invoice → receipt → GL; refunds, insurer allocation and settlement |
| SACCO | Loan repayment allocation and repayment-to-GL mapping/linkage exist | Disbursement → loan principal subledger → schedule → principal/interest/penalty allocation → cash/bank → GL; savings and member statement reconciliation |
| Property | Property/unit/lease/rent lifecycle records exist | Rent invoice → tenant receivable → cash receipt → deposit liability → arrears/credit note → GL and bank |
| Hotel | Folio accounting posts charges, deposits, deposit applications, refunds and payments as balanced idempotent journals | Reservation → folio → tax/charge/deposit/payment/refund → guest balance → bank/card settlement; night audit and room revenue reconciliation |
| Restaurant | Restaurant orders integrate with POS; POS accounting posts sales and payment sources | Recipe/ingredient consumption and waste → POS sale/tender → tax → refunds → cash/card/M-Pesa settlement → GL |
| Services | Service quotations, contracts and recurring billing workflows exist | Work order/completion → accepted quotation/contract → invoice → payment → deferred/earned revenue and GL; recurring billing idempotency |

### Shared invariants required for every industry

1. Every financial source has a tenant-owned immutable source-to-journal reference and a unique idempotency key.
2. Posting locks the source row, validates organization, branch, currency, account ownership/type and open fiscal period, and commits source state and journal atomically.
3. Journal debits equal credits; posted journals cannot be silently edited or deleted.
4. Refunds, reversals, write-offs and credit notes are separately authorized, linked to the original source, and auditable.
5. Subledger balances reconcile to GL control accounts; external receipts reconcile to bank/provider evidence before settlement is marked complete.
6. Reconciliation reports expose source ID, journal ID, branch, period, currency, expected total, posted total, variance and exception reason.
7. A duplicate request returns the original posting; a reused key with changed financial data returns conflict.

A module is not accepted merely because it calls the shared journal helper. It must prove the source-to-journal link, balance, idempotency, reversal and reconciliation cases above.

## 2. PostgreSQL tenant and branch isolation

### Existing evidence

- Migration `0076_branch_scope_rls` dynamically installs restrictive branch-scope policies on public tables containing `branch_id`.
- `test_postgres_tenant_rls_behavior.py` exercises the non-owner NOBYPASSRLS runtime role and proves tenant separation for representative `records`, `memberships`, audit events and workflow notification deliveries; it also checks branch scope narrowing and denied cross-tenant writes.
- Industry operational resources stored as `industry_operations` records share the tenant-owned `records` table and therefore use its tenant RLS boundary.
- Healthcare and SACCO have domain-specific PostgreSQL models and migration/RLS work; the evidence must be exercised under the deployed runtime role, not a table owner or superuser.

### Acceptance still required

- Run the full Alembic chain against a clean, isolated PostgreSQL database and verify all heads, upgrade/downgrade/re-upgrade behavior and grants.
- For each industry-specific table, test tenant A cannot select, insert, update, delete, export or reference tenant B rows under the actual non-owner runtime role.
- Test branch A cannot access branch B rows for reads, writes, background jobs, reports and file downloads; verify organization-wide rows remain visible only where intended.
- Test callback/service roles with their explicit narrow contexts; do not grant blanket tenant or branch bypass.
- Include concurrency tests for stock, reservations, folios, loan repayment allocations, source-to-journal posting and duplicate provider callbacks.
- Exercise backup, isolated restore and post-restore reconciliation before promotion.

The generic PostgreSQL RLS behavior test is important evidence, but it is not a substitute for domain-table and full workflow acceptance in every industry.

## 3. Frontend acceptance across industries

The workspace uses shared module/resource UI patterns and API clients. A rendered screen or registered route does not prove an operational workflow is connected end-to-end.

For each of school, hospital, pharmacy, laboratory, SACCO, property, hotel, restaurant and services, staging acceptance must capture:

- Authenticated role-specific entry and denied access for an unauthorized role.
- Real API-backed list, create, update, transition and detail retrieval; no placeholder-only state.
- Branch selector/context propagated to reads and writes.
- Guided forms with server validation and actionable error display; no raw JSON-only business workflow.
- Financial action confirmation, maker/checker separation, audit trail and notification receipt.
- Receipt/invoice/payslip or other relevant document retrieval and print/PDF behavior.
- Reload persistence, duplicate submission behavior, network failure recovery and empty/error/loading states.
- API/database assertions for the same workflow, including tenant and branch negative tests.

Capture browser test artifacts and backend request/audit evidence against staging. Do not mark frontend acceptance from component tests alone.

## 4. Provider-specific integration verification

| Provider | Current source-level baseline | Acceptance gate |
|---|---|---|
| Safaricom Daraja M-Pesa | Provider adapter and callback workflows exist for implemented STK/B2C flows | Sandbox request, signed/correlated callback, duplicate/replay, timeout recovery, receipt uniqueness, statement match and GL reconciliation |
| KRA eTIMS | Configuration schema/registry exists | Current KRA-authorized API contract, credential onboarding, device/branch mapping, invoice submission, response signature/reference, retry and fiscal receipt verification |
| SHA/DHA AfyaLink | Configuration schema/registry exists | Facility onboarding, approved scope, patient-data controls, eligibility/claim request, provider response, claim reconciliation and audit |
| Bank / Cooperative Bank | Configuration schema exists; bank evidence can be matched through accounting statements | Bank-approved API/file specification, authenticated sandbox, account/statement import, payment initiation where authorized, bank-confirmed reference, settlement and statement reconciliation |
| Email/SMS/WhatsApp | Provider configuration/dispatch foundations exist | Sandbox delivery receipt, opt-out/consent, provider failure, retry/dead-letter and duplicate prevention |

Environment variables being present are not a successful connection. The registry now reports configured providers as unverified until an actual handshake/UAT is performed. Keep live transaction flags disabled until provider and business acceptance.

## 5. Physical card-terminal acceptance

The current card-terminal implementation is a generic HTTPS/HMAC adapter contract. It is not evidence of a named acquirer certification or a paired physical terminal.

Required acceptance for each named terminal provider/device:
1. Obtain the provider's official API/protocol, terminal model, firmware, merchant ID and supported transaction lifecycle.
2. Implement a provider-specific adapter; validate terminal identity, amount, currency, merchant reference, provider transaction ID and signed callback.
3. Pair a real device in an isolated staging branch and verify purchase, decline, timeout/unknown recovery, cancellation, reversal/refund and duplicate callbacks.
4. Confirm provider/acquirer settlement report against OneCore POS tenders, bank statement and GL journal.
5. Verify network loss/retry does not create duplicate charges; never retry an ambiguous payment without querying its original provider transaction.
6. Retain provider receipts, device identifiers, test timestamps, reconciliation evidence and customer sign-off.

For Co-operative Bank of Kenya specifically, its public merchant-acquiring material confirms merchant POS terminal services and merchant onboarding, but does not publish a terminal integration protocol or developer API contract. The bank's public B2B integration offering is a collection-validation/notification service and must not be mistaken for a card-terminal authorization API. Obtain the merchant acquiring technical pack and terminal/ECR integration specification directly from the bank before implementing a named adapter: [Co-op merchant onboarding](https://www.co-opbank.co.ke/ways_to_bank/become-a-co-op-merchant/) and [Co-op B2B integration overview](https://www.co-opbank.co.ke/corporate/embassies/). A mocked adapter test, HTTP 2xx response or software-only simulation is not physical terminal acceptance. No live payment or device acceptance is claimed by this register.

## 6. Release decision

**Current decision: NOT READY for production acceptance of the complete cross-industry scope.**

The implementation PRs and automated test sources are not production evidence. Promote only after isolated PostgreSQL CI, staging frontend/API acceptance, provider sandbox evidence, terminal-device acceptance, monitoring and backup/restore checks, and customer UAT sign-off are attached to the release.
