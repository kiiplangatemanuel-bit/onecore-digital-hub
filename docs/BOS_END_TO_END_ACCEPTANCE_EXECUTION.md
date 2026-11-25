# OneCore BOS — end-to-end acceptance execution register

**Status:** implementation foundations exist; acceptance is not signed off.  
**Base commit:** `2264c8479fd35f978ce0d07724e5bbaeaedc8fea`  
**Rule:** run destructive, concurrency, migration, RLS and provider tests only on disposable PostgreSQL and provider sandboxes. Never use the production Supabase database for acceptance.

## 1. Tenant and branch isolation

### Existing executable coverage
- `apps/api/tests/test_postgres_tenant_rls_behavior.py::test_runtime_role_enforces_tenant_reads_writes_and_append_only_audit` — non-owner, NOBYPASSRLS runtime role; tenant-owned resources, audit append-only and branch scope behavior.
- `apps/api/tests/test_postgres_tenant_rls_behavior.py::test_postgres_api_enforces_two_tenant_and_multi_branch_isolation` — two organizations, two branches in tenant A, a branch in tenant B, authenticated API requests, multi-branch membership, selected-branch denial and tenant-switch denial.
- `apps/api/tests/test_organization_admin_api_workflows.py` — tenant-owned member/invitation IDs and rejection of foreign-tenant branches.
- `apps/api/tests/test_workspace_access.py` — branch context validation, route entitlement guards and selected-branch semantics.

### Required extension before acceptance
- Run the two PostgreSQL tests with the production-equivalent `onecore_api` runtime role (or CI role with the exact same grants and NOBYPASSRLS), not a table owner.
- Add API negative cases for read, detail, update, delete, search, export, workflow action and private-file download using a foreign tenant's real resource IDs.
- Add branch-limited membership tests for read, write, report/export, document download and background-job fan-out; include organization-wide rows and explicitly assigned multiple branches.
- Assert denied writes leave no row, audit side effect or financial/stock mutation.
- Include two independent users per tenant and two branches per tenant in the final acceptance fixture.

**Current status:** test code exists; latest commit has no verified CI execution or staging evidence. Do not call this accepted.

## 2. Company registration → payment → provisioning → first workspace

### Existing executable coverage
- `apps/api/tests/test_bos_company_registration.py::test_bos_registration_uses_normalized_capabilities_and_versioned_category_prices` — BOS registration, normalized category selection, versioned price snapshot, inactive organization pending payment and owner membership.
- `apps/api/tests/test_platform_commerce.py::test_subscription_payment_is_idempotent_and_activates_only_after_admin_verification` — idempotent payment submission, duplicate and conflicting payment attempts, separate verification, entitlement activation and renewal.
- `apps/api/tests/test_platform_commerce.py` — Superadmin provisioning, owner invitation, branch ownership, subscription lifecycle, audit and registration constraints.
- `apps/api/tests/test_workspace_first_login_setup.py::test_first_login_setup_is_tenant_scoped_and_safe_to_retry` — idempotent branch, department, fiscal-year and MFA first-login setup.

### Missing end-to-end proof
- One integrated PostgreSQL/API test must perform the entire sequence with one synthetic company: register → verify email → create payment intent/order → accept provider-confirmed payment → independently review only where the payment rail requires manual review → activate subscription/entitlements → accept owner invitation/set credentials → sign in → complete first workspace setup → load the entitlement-filtered workspace.
- Replay the registration request, payment initiation and provider callback; assert exactly one organization, owner membership, subscription, payment, branch and first-login setup record.
- Prove an unconfirmed, rejected, expired or duplicate payment never activates entitlements.
- Prove changed payload under the same idempotency key returns conflict.
- Capture API response, DB rows, audit events and first workspace response from the same test run.

**Current status:** separate component tests exist; one full end-to-end PostgreSQL run is still required.

## 3. Shared-service lifecycles

| Service | Existing implementation/tests | Acceptance still required |
|---|---|---|
| Permissions and entitlements | `test_workspace_access.py`, organization-admin workflows, route permission mapping | Complete role × action × category matrix; direct API denial, object-ID substitution, expired entitlement and cross-tenant/branch denial |
| Approvals/workflows | `test_workflow_engine.py`, `test_workflow_postgres_concurrency_acceptance.py`, escalation and notification suites | Execute sequential, any/all/quorum, impossible quorum, maker/checker, concurrent decisions, replay, SLA escalation and workflow-version migration on PostgreSQL |
| Notifications | `test_workflow_multichannel_notifications.py`, provider-security and receipt-ingress suites | Real provider sandbox receipts, retries, worker restart, dead-letter recovery, consent/opt-out and forged/stale/duplicate callback rejection |
| Audit | RLS behavior tests, platform commerce and workflow tests | Route inventory, immutable PostgreSQL trigger/privilege proof, denied-action audit and actor/org/branch/request correlation |
| Documents | `test_platform_commerce.py` upload/version/share tests | Private object store + malware scanner sandbox, quarantine on scanner timeout/infection, expiring/revoked shares, cross-tenant/branch download denial, restore and retention |
| Webhooks/integrations | `test_developer_webhooks.py`, provider callback and registry tests | Signed callback verification, tenant resolution, replay protection, retry lease recovery, provider event reconciliation and credential rotation |
| Reconciliation/reporting | accounting, POS, inventory, payroll, SACCO and healthcare reconciliation suites | One-to-one matching, split allocations only when explicitly allowed, duplicate/mismatch/reversal cases, branch exports and subledger/control-account tie-outs |

**Current status:** substantial code and tests exist. Runtime delivery, PostgreSQL concurrency, provider receipt and immutable-audit evidence are not yet accepted.

## 4. Nine integrated BOS solution categories

A category is one connected business system. Internal capabilities are not separately sold or independently managed applications.

| BOS category | Minimum lifecycle to execute end-to-end | Required accounting/reconciliation evidence |
|---|---|---|
| Finance & Accounting | Quote/order or supplier bill → invoice/AP/AR → approval → payment/receipt → journal → bank reconciliation → close/report | Balanced journals, source-to-journal link, AP/AR subledger to GL, bank statement match, FX revaluation/settlement, reversal and period controls |
| People & Workforce | Candidate → offer → hire → onboarding → attendance/leave → approved payroll → payslip → payment batch → statutory remittance | Payroll snapshot to gross/net/payables, statutory liabilities and remittances, bank settlement, payroll journal and payslip totals |
| Inventory & Supply Chain | Requisition → approval → RFQ → PO → inspected GRN → batch/warehouse stock → issue/transfer/return → supplier invoice → payment | Stock movement to batch quantity/value, landed cost, inventory asset, COGS, AP and bank; stocktake/write-off/transfer journals and reversals |
| Sales & Customer Operations | Lead/customer → quote/order → POS checkout → provider-confirmed tender → fulfilment → return/refund → settlement | Sales, tax, discount, tender, receivable, inventory relief/COGS, refund and provider/bank settlement tie-out |
| Education Management | Applicant → admission → learner/class → attendance/assessment → fee invoice → receipt/allocation → statement | Student account, fee receivable, receipts, scholarship/credit adjustments and fee income/control-account GL |
| Healthcare Management | Patient → encounter/admission → orders → pharmacy/lab service → invoice/claim → receipt/settlement → discharge | Patient billing, pharmacy stock/COGS, laboratory charges, insurer/SHA receivables, receipts and GL reconciliation |
| Hospitality & Property | Reservation/lease → allocation → folio/rent charges → services/maintenance → invoice → payment/refund → close | Guest/tenant balance, deposits/liabilities, rent/room revenue, tax, refunds, bank/card settlement and GL |
| Financial Institutions | Member/KYC → savings/shares → credit application → committee approval → disbursement → repayment allocation → statement | Principal, interest, fees, penalties, savings/shares and cash/bank subledgers to GL; portfolio ageing, reversal and member statement parity |
| Platform & Intelligence | Integration/catalogue assignment → credentials → approved AI/developer job → API execution → result/notification/document → audit | Usage/charge allocation where enabled, provider consumption, execution audit, webhook delivery and cross-solution reporting controls |

### Existing suites to run
- Finance: `test_accounting.py`, `test_accounting_invoices.py`, `test_accounting_reconciliation.py`, `test_accounting_postgres_acceptance.py`.
- Workforce: HR workflow, payroll, payslip and statutory tests; include PostgreSQL leave/payroll RLS tests.
- Inventory: `test_inventory_cost_accounting.py`, `test_pos_accounting.py`, procurement and inventory PostgreSQL tests.
- Sales/POS: `test_mpesa.py`, `test_mpesa_accounting.py`, `test_mpesa_settlements.py`, POS and refund suites.
- Education: school lifecycle, fee, payment and school accounting tests.
- Healthcare: `test_healthcare_accounting_and_admissions.py`, pharmacy/lab operational and PostgreSQL RLS suites.
- Hospitality/Property: `test_industry_workflows.py`, hotel folio, property rent and restaurant accounting tests.
- Financial Institutions: SACCO loan, repayment, accounting and PostgreSQL RLS suites.
- Platform & Intelligence: AI platform/worker, developer webhook, integration registry, document, notification and reporting suites.

**Current status:** automated domain tests are present, but a single release-candidate acceptance run per category with source records, journals, reconciliations, role/branch checks and UAT is still outstanding. A green unit suite alone does not certify a category.

## 5. External provider acceptance

| Provider/device | Source baseline | Required proof before enabling live traffic |
|---|---|---|
| M-Pesa Daraja | STK/B2C adapter and callback/settlement paths | Safaricom sandbox credentials; successful, failed, timeout and duplicate callback tests; receipt uniqueness; statement settlement and GL tie-out |
| KRA eTIMS | Integration registry/configuration foundation | Current authorized KRA contract/onboarding; device/branch mapping; sandbox invoice acceptance/rejection; retry/replay; fiscal receipt/QR verification |
| Banks / Co-operative Bank | Statement matching and generic bank configuration | Bank-approved API/file contract and sandbox; account ownership; statement import; payment initiation only if authorized; bank-confirmed reference and settlement reconciliation |
| Card terminals | Generic HTTPS/HMAC provider contract | Named acquirer protocol and sandbox; real terminal purchase/decline/timeout/cancel/reversal/refund; signed callback; acquirer settlement to POS/bank/GL |
| POS hardware | Local printer/device bridge and peripheral APIs | Physical USB/network/Bluetooth printer and supported OS/firmware; receipt/cash-drawer tests; device auth, reconnect, offline queue and recovery; workstation isolation |
| OneCore AI | API-governed approved-job execution; embedded worker default | Staging-only model credentials; explicit execution flag; approval and permission recheck; API-mediated DB access; audit/read-after-write; retry/dead-letter; no worker DB credentials; worker health and kill-switch test |

**Current status:** no provider is certified by a source-level adapter or configuration flag. Provider sandbox and physical device evidence is outstanding. Keep live provider traffic and AI execution disabled until separately approved.

## 6. Release evidence and safety

The current acceptance CI must run against disposable PostgreSQL, execute Alembic upgrade and downgrade/re-upgrade, provision a non-owner NOBYPASSRLS role, run backend and frontend integration suites, backup/checksum/restore into a separate disposable database, and upload logs/artifacts. Empty job steps, skipped acceptance tests, missing provider sandbox evidence or an absent staging environment are blockers.

Production database revision and provider secrets must not be changed by these tests. No new paid infrastructure should be provisioned without explicit cost approval.

## 7. Sign-off fields

- Commit SHA:
- Migration head:
- PostgreSQL version:
- CI run IDs and artifact links:
- Staging API/frontend deployment IDs:
- Test tenant and branch IDs:
- Provider sandbox/device evidence:
- Category owner sign-offs:
- Open defects and severity:
- Customer UAT decision:
- Release approver and date:

**Overall status: NOT ACCEPTED.** Update this register only with actual run evidence and signed approvals.
