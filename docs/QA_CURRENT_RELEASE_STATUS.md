# OneCore release QA status — 17 November 2026

## Scope and 75-category status

OneCore's master acceptance register contains 75 product categories across the wider platform; the 22 workspace modules are only the customer-facing business module subset. Current category status at this audit: 75 tracked categories — 37 in progress, 37 not yet evidenced, 1 blocked, and 0 accepted. See the linked 75-category register for each category's evidence requirements.

## Release decision

**NOT READY FOR PRODUCTION PROMOTION.** This register records source-level findings and implementation changes on the completion branch. It does not represent a passing end-to-end test run. The latest Render production deployment attempt failed during Alembic migration 0090_white_label_website_module.py; the root cause is being fixed on this branch. The current live deployment remains the previous known-good service version.

## 22 customer workspace modules

| Workspace module | Backend route families inspected | Implementation assessment | Verification still required |
|---|---|---|---|
| Billing & Subscriptions | platform_commerce.py, accounting invoice routes | API-backed plans, subscriptions, invoice lifecycle and payment references | Payment provider reconciliation, entitlement enforcement and staging workflow |
| Finance & Accounting | accounting_statements.py, accounting_completion.py, accounting_pos.py, finance_payroll_ops.py | Journals, statements, bank reconciliation, FX, fixed assets and POS ledger posting present | PostgreSQL concurrency, month-end close, bank feed and two-tenant E2E |
| HR & Payroll | hr_payroll.py, finance_payroll_ops.py | Employee, attendance, leave, rule-set approval, payroll runs, accounting and payment batches present; PDF download/print controls added in this branch | CI payroll suite, PDF extraction/permissions, actual printer acceptance and statutory provider UAT |
| CRM | crm_campaigns.py, crm_automation.py, crm_analytics.py | Contacts/leads, campaigns, automation and analytics route families present | Complete frontend CRUD, worker delivery, tenant/branch negative tests and campaign UAT |
| Inventory | inventory_completion.py | Stock movements, batches, transfers, reservations, counts and valuation route families present | Concurrent stock tests, transfer/adjustment E2E and accounting reconciliation |
| POS | pos_completion.py, accounting_pos.py, mpesa.py, card_terminal_routes.py | Checkout, shifts, returns, settlement, device commands, card adapter and accounting reconciliation implemented/extended; card/bank refunds now remain pending until external verification | CI, provider sandbox, real device, duplicate callback and cash-shift UAT |
| Procurement | procurement_workflows.py | Requisitions, RFQs, quotation award, PO approval, receipts, supplier invoices and settlement routes present | Full procurement-to-AP/stock E2E, supplier sandbox and branch negative tests |
| Documents | platform_commerce.py | Private file/folder/version/share routes present | S3 and ClamAV configuration, malware rejection, signed URL expiry and restore |
| Reports & Audit | accounting statements, CRM analytics, workspace dashboard and audit routes | Live reporting and audit endpoints present | Report parity, exports, scheduled reporting and cross-tenant tests |
| Developer | developer_api_keys.py, developer_webhooks.py | API-key and webhook management route families present | Key rotation/revocation, webhook retries/signatures and developer UAT |
| Customer Administration | platform_admin.py, workspace_access.py, workspace_permissions.py | Members, invitations, branches, role/permission and domain workflows present | Complete owner setup → invite → verify → accept E2E and cross-tenant/branch denial |
| Support | support.py, AI platform support actions | Ticket and support workflow routes present | Email delivery, attachments, resolution lifecycle and tenant isolation |
| School | school_advanced.py and core school routes | Student, class, attendance, assessment, fees and timetable route families present | Registrar/teacher/bursar permission matrix, fee-to-ledger and school UAT |
| Hospital | healthcare_hospital.py, healthcare_privacy.py | Admissions, wards/beds, patient movement, clinical workflows and privacy routes present | Clinical access audit, emergency/transfer concurrency, billing and clinical UAT |
| Pharmacy | pharmacy_lab.py | Medicine, batches, prescription validation, dispensing, returns and stock controls present | Prescription safety, batch/expiry, pharmacist permissions and physical stock UAT |
| Laboratory | pharmacy_lab.py | Orders, specimens, result validation/release and quality-control route families present | Result release permissions, audit, QC and lab UAT |
| SACCO | sacco.py, sacco_loans.py | Member/KYC, savings/transactions, loan products, assessment, approval, disbursement and repayment routes present | Member KYC, maker/checker, ledger posting, bank/M-Pesa settlement and SACCO UAT |
| Property | industry_workflows.py | Tenant-scoped property/unit/tenant/lease/rent/maintenance/inspection resource lifecycles present | Rent collection/arrears, lease approvals, property accounting and tenant UAT |
| Hotel | industry_workflows.py, hotel_accounting.py | Room/guest/reservation/housekeeping/folio workflows present | End-to-end booking/check-in/folio/checkout, taxes, payments and hotel UAT |
| Restaurant | industry_workflows.py, restaurant_pos.py | Menu/recipe/table/order/kitchen/reservation and POS integration routes present | Kitchen ticket/device, stock/waste, checkout/refund and restaurant UAT |
| Industry & Services | industry_workflows.py, services_billing.py, department_operations.py | Generic work orders/assets/quality/field workflows and service contract/recurring billing routes present | Domain-specific validation, work-order-to-inventory, recurring invoice and technician UAT |
| OneCore AI | ai_routes.py, ai_platform_routes.py | Text AI, provider controls, tenant settings, agent approval/job model and approved-action worker are present; worker loop added in this branch | Worker secret configuration, live approved-job execution, failure/retry/monitoring, allowed-action coverage and AI UAT |

**Important:** route presence and a generic Record lifecycle do not mean a specialist workflow is complete. Property/hotel/restaurant/industry/service records use a shared industry register for several operations; specialist accounting, POS and billing routes supplement it. Every domain still needs its named workflow tests and user acceptance.

## Cross-cutting platform controls

| Area | Source-level finding | Release status |
|---|---|---|
| Superadmin | Platform overview, organization/user status, plans/subscriptions, payment review, notices, audit and permission routes exist | Not E2E verified |
| Organization administration | Organization creation, branches, invitations, memberships and permissions routes exist | Invitation email/acceptance and isolation E2E pending |
| Tenant and branch security | 194/194 production public tables had RLS enabled in read-only inspection; AI jobs RLS is being tightened in this branch and POS refunds gain a restrictive branch-scope policy through their parent return in migration 0095 | Negative tests and post-migration RLS audit pending |
| Payroll PDF | Authenticated approved/paid-only PDF attachment route and download/print UI added | CI and physical printer tests pending |
| Receipt printer bridge | Local Python bridge added for OS print queues, private LAN TCP 9100, paired Bluetooth SPP/BLE GATT and ESC/POS drawer pulse; Linux/Windows user-service installers included; checkout queues receipt when shift is device-bound | Must test on real printer/OS/firmware; proprietary BLE is not supported by default |
| Card terminal | Server-side HMAC/JSON provider adapter, tenant terminal config, idempotent authorize/status/cancel and signed callback lifecycle added; card/bank refunds require verified external reference until a vendor refund API adapter is certified | Generic compatibility contract only; vendor-specific acquirer sandbox and physical terminal are still required |
| AI execution | Protected tick route, DB worker context and API lifespan worker loop added | Disabled until ONECORE_AI_WORKER_TOKEN is set; live execution not verified |
| Database migrations | Production reported Alembic 0091_invitation_token_lock_policy; failed 0090 migration fixed; 0093 merge revision converges the identified heads | Fresh PostgreSQL upgrade and production-like restore test not run |
| Backups/recovery | CI workflow includes a backup/restore rehearsal; no verified production restore evidence was available in this audit | Blocked pending successful CI and restore drill |
| Render deployment | Last two attempted deploys failed at 0090 migration; current service remains live on previous successful release | New branch not deployed |
| Vercel deployment | Vercel's check on PR #99 failed with the daily build-rate limit; deployment API access also returned an authorization failure during this audit | Project/team access required for verification and promotion |

## Database findings

Read-only production query on 17 November 2026 returned PostgreSQL 17.11, current Alembic version 0091_invitation_token_lock_policy, 194 public base tables, 194 tables with RLS enabled, and zero public base tables without RLS. Supabase's own migration-history listing was empty; this is separate from the application Alembic version table.

The Supabase project status is ACTIVE_HEALTHY. The security advisor currently reports one INFO item: public.alembic_version has RLS enabled with no policies; this is migration metadata and should remain inaccessible to application roles unless a migration-specific need is proven. The health advisor reports no lints.

The performance advisor reports 271 unindexed foreign keys, 268 RLS init-plan warnings, 427 unused indexes, 91 multiple-permissive-policy warnings and 5 duplicate indexes. These are performance/maintenance findings, not automatically exploitable security defects. Token-based file/invitation policies and platform catalogue read policies explain some overlapping policy pairs. Review each policy's roles, USING and WITH CHECK predicates before changing it. Do not bulk-drop unused/duplicate indexes or add hundreds of foreign-key indexes without workload and constraint review.

Supabase's own migration registry returns no entries, while the application Alembic version table reports 0091_invitation_token_lock_policy. Alembic is the application's schema source of truth; the empty Supabase migration list is a separate dashboard-history gap. No production DDL or data changes were made during this audit.

## Current branch changes

See PR #99. This branch includes payroll PDF download/print, POS local hardware bridge and device-token-only polling, card-terminal provider adapters and POS payment register, accounting posting after confirmed settlement, AI approved-action worker scheduling and RLS tightening, failed website migration correction, and Alembic head merge.

## Latest CI and deployment checks

On PR #99 head 3edee5baec7d6abc20a2c4ed78f0e89b3f5baba5, backend workflow run 43965935888 initially failed with an empty step list; its latest retry is queued and still has no executable steps. The latest frontend workflow run 43965237935 also failed with an empty step list. These are runner/workflow-start blockers, not test assertion results. The Vercel status check failed with the daily build-rate limit. Render remains on the prior successful main deployment; the new branch has not been deployed.

## Latest validation attempt (2026-11-17)

The latest PR head `d9cf88b79a933ed4640cfcab5b510c7977cc015d` triggered backend run `44034300146` and frontend run `44034300196`. Both jobs terminated as failed before exposing any executable steps; GitHub returned null step lists and no downloadable job logs. This confirms the runner/startup failure is still blocking execution, not that the application test suites passed or failed. The PR branch is mergeable at the GitHub mergeability check but is five commits behind main; keep it draft until rebased and all gates pass.

## Mandatory merge/release gates

1. Backend and frontend CI jobs execute and pass; no skipped or runner-empty jobs.
2. alembic heads returns exactly one head; fresh PostgreSQL alembic upgrade head passes from empty and from the production 0091 revision.
3. Restore the CI backup into an isolated database and run migrations plus tenant/RLS tests.
4. Payroll integration tests pass, including approved/paid PDF, forbidden role, branch and cross-tenant cases.
5. POS checkout queues and prints a receipt on supported physical hardware; payment/card/M-Pesa settlement reconciles to a balanced journal.
6. Card provider's actual protocol is confirmed with its vendor documentation and sandbox credentials; approved, declined, pending, timeout, cancel, reversal, callback replay and settlement tests pass.
7. AI worker secret is configured only in Render; approved jobs execute in staging with audit/read-after-write verification and Superadmin visibility.
8. Every one of the 22 modules passes its route-specific CRUD/workflow, role, tenant/branch and financial/stock integration tests.
9. Owner setup, invitation email, invitation acceptance, organization separation and branch isolation pass with two independent tenants.
10. Render and Vercel deploy the same reviewed commit; readiness, smoke tests, monitoring, rollback and customer UAT are signed off.

Until all ten gates have evidence, the overall product remains **in progress**, not accepted or production-certified.
