# OneCore Digital Hub — 75-category delivery and acceptance register

**Baseline:** `main` at branch creation.  
**Source of truth:** `apps/api/app/modules/catalog.json` (75 entries; SHA `09ddfbe3f93ca6ee5c27708a4d02a86116d2096b`).  
**Status rule:** No category is complete based only on a catalogue entry, route, screen, stub, mock, or CI unit test. Mark complete only when all acceptance evidence below is linked and reviewed.

## Universal category acceptance criteria

For each category, record evidence for:
1. Data model, migrations, tenant-safe foreign keys and required row-level security.
2. Backend operations with validation, idempotency where applicable, safe error handling and audit events.
3. Usable frontend workflow in the unified workspace, including loading, empty, error and permission-denied states.
4. Server-enforced tenant, branch, role, action-permission and subscription-entitlement checks on every business API.
5. Integration contracts, sandbox evidence, retries, reconciliation and failure handling for external providers.
6. Automated unit, API, PostgreSQL/RLS, authorization, frontend and regression tests.
7. Staging deployment evidence, monitoring/alerts, operational runbooks and backup/recovery implications.
8. Customer UAT scenarios, named reviewer, dated outcome, defects and sign-off.

## Status vocabulary

- **Not yet evidenced:** implementation may exist, but acceptance evidence is not complete.
- **In progress:** implementation and evidence are being actively completed.
- **Blocked:** a dependency, permission, provider, environment or customer decision prevents progress.
- **Ready for UAT:** implementation and automated/staging gates pass; customer validation remains.
- **Accepted:** all criteria pass and customer UAT is signed off.

## Master 75-category register

| # | Category | Status | Required evidence |
|---:|---|---|| 1 | Company identity and platform principles | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 2 | Five architecture pillars | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 3 | Domain and URL architecture | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 4 | Main website workflow — onecore.co.ke | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 5 | Customer application workflow — app.onecore.co.ke | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 6 | Organization administration workflow | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 7 | Superadmin and OneCore operations workflows | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 8 | Complete 75-category master feature register | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 9 | Pharmacy and Laboratory Management | In progress | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 10 | Finance, SACCO, Microfinance and Chama | In progress | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 11 | HR and Payroll | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 12 | Property Management | In progress | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 13 | Hotel Management | In progress | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 14 | Restaurant Management | In progress | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 15 | Services Management | In progress | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 16 | OneCore AI | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 17 | OneCore Cloud | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 18 | OneCore Connect | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 19 | KRA eTIMS and Tax Management | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 20 | Payments and Financial Infrastructure | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 21 | Communication Centre | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 22 | Website Builder and Digital Presence | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 23 | OneCore E-commerce | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 24 | Data Migration and Digital Transformation | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 25 | Customer Support and Documentation | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 26 | Superadmin Control Centre | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 27 | Organization Admin Portal | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 28 | Subscription, Billing and Licensing Engine | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 29 | White-label and Custom Software Development | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 30 | Partner and Developer Ecosystem | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 31 | Business Intelligence and Advanced Analytics | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 32 | Security, Privacy and Compliance | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 33 | Mobile Applications and Hardware Integration | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 34 | Internal OneCore Company Management | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 35 | Developer Infrastructure and Engineering Operations | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 36 | Advanced Competitive Features | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 37 | Master Module Integration Map | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 38 | Important External Integrations | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 39 | Feature Delivery and Quality Requirements | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 40 | Original Final OneCore Product Inventory | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 41 | Original Integration and Product Inventory Baseline | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 42 | OneCore Public Website | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 43 | Central CMS | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 44 | Multilingual CMS | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 45 | Universal Search | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 46 | SEO and Digital Marketing Centre | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 47 | Media Library and Digital Asset Management | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 48 | Central Notification Engine | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 49 | Ecosystem Analytics Centre | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 50 | Audit and Accountability Centre | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 51 | Maintenance Control Centre | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 52 | Emergency and Incident Management Centre | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 53 | Public System Status Centre | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 54 | Advanced Developer Portal | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 55 | Documentation Centre | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 56 | Advanced Support Portal | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 57 | Secure Files Centre | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 58 | OneCore User Community | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 59 | Advanced Partners Portal | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 60 | Careers Portal | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 61 | Public Security and Trust Centre | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 62 | Central Superadmin CMS and Ecosystem Administration | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 63 | Public and Private Access Management | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 64 | Static Assets and CDN | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 65 | Release and Announcement Management | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 66 | Feature Flags and Controlled Access | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 67 | Service Directory and Integration Registry | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 68 | Backup, Recovery and Business Continuity | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 69 | Operational Monitoring and Observability | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 70 | Customer Onboarding and Adoption Centre | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 71 | Advanced Business Intelligence | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 72 | Enterprise Document and Records Management | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 73 | Enterprise Integration and Data Exchange | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 74 | Advanced POS and Retail Competitive Features | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |
| 75 | Advanced Governance and Compliance | Not yet evidenced | Database/schema; backend APIs; frontend workflow; server-side permissions; validation/audit; integration; automated tests; operational monitoring; documentation; staging evidence; customer UAT |

## Cross-cutting release gates

| Gate | Exit condition |
|---|---|
| Unified workspace | Shared shell, entitlement-driven dynamic sidebar, top navigation, organization/branch switching, role dashboards and accessible navigation verified end-to-end. |
| Authorization | Every business API audited for active membership, module entitlement, role/action permission, tenant scope and branch scope; negative tests prove denial. |
| Shared services | Resend delivery and bounce/error handling; payment provider sandbox and reconciliation; balanced accounting postings; private document access; notification delivery; report correctness and exports. |
| Workflow engine | Configurable approval chains, maker/checker separation, immutable decisions, task assignment, reminders, scheduled escalation and delivery evidence. |
| Governance | Superadmin MFA and separation of duties, tamper-evident audit, monitoring/alerting, encrypted backups, isolated restore rehearsal, incident and compliance evidence. |
| CI and staging | Backend/frontend CI, clean migrations, PostgreSQL RLS/grant tests, API/UI integration tests, staging smoke and security regression tests pass on the exact release commit. |
| Customer UAT | Representative customers execute documented scenarios; defects are triaged; explicit sign-off is recorded. |

## Release safety

- This branch is an integration planning and acceptance baseline, not a production release.
- Keep existing PR #25 draft and its migration/authorization changes under review; do not merge it solely because CI passed.
- Do not merge divergent branches blindly. Reconcile file ownership, migration ancestry and API contracts before integration.
- Do not change production credentials, environment variables, database roles/schema/data, or deploy to production without separate explicit approval.
- Do not claim provider transactions, production-backup restoration, category completion or customer UAT without corresponding evidence.


## Feature-branch evidence update — PR #25

As of the current feature-branch increment, categories 9 and 10 are **In progress**, not accepted.

- **Category 9 — Pharmacy and Laboratory Management:** branch-scoped stock movement and batch reconciliation; pharmacy dispensing-to-inventory and COGS posting; validated laboratory order billing; lab clinical/billing reconciliation; branch-scoped hospital admission, transfer and discharge regression. Evidence is being added in `apps/api/tests/test_healthcare_accounting_and_admissions.py`, `apps/api/tests/test_pharmacy_lab_operations.py`, and `docs/HEALTHCARE_ACCOUNTING_AND_LIFECYCLE_ACCEPTANCE.md`.
- **Category 10 — Finance, SACCO, Microfinance and Chama:** SACCO repayment mapping, balanced shared general-ledger posting, immutable repayment journal linkage and subledger reconciliation. Evidence is in `apps/api/tests/test_sacco_loans.py` and migrations `0077`–`0078`.

Automated backend and frontend CI passed on feature commit `8d54b327191260348ef1ca4352201143b342acce`, including clean PostgreSQL migration application, NOBYPASSRLS tenant-isolation tests, PostgreSQL backup/checksum/isolated-restore rehearsal and frontend API-client verification. Customer UAT, production-like staging evidence, target-customer backup restoration and customer sign-off remain explicit acceptance gates. The remaining 73 categories retain their previous statuses; no category is marked Accepted on the basis of code presence or unit tests alone.



## Current implementation evidence — feature branch only

The following evidence is available on `feat/onecore-workflow-security-delivery`. It is implementation and automated-test evidence, not production acceptance:

| Area | Evidence | Remaining acceptance gates |
|---|---|---|
| Pharmacy and laboratory accounting | `apps/api/app/services/healthcare_accounting.py`; `apps/api/app/api/pharmacy_lab.py`; `apps/api/tests/test_healthcare_accounting_and_admissions.py` | PostgreSQL/RLS integration tests, provider/payment reconciliation, live monitoring, frontend UAT and customer sign-off |
| Hospital billing and shared GL | Healthcare accounting mapping/posting migrations and invoice/payment posting tests in `test_healthcare_accounting_and_admissions.py` | Production-like PostgreSQL migration/restore test, payment-provider settlement evidence, billing role/branch UAT |
| Hospital admissions | Admission, bed occupancy, cross-branch transfer rejection, transfer and discharge API journey in `test_healthcare_accounting_and_admissions.py` | Concurrent transfer/load test, clinical and billing UAT, audit review |
| SACCO repayment accounting | SACCO repayment-to-GL link migration and reconciliation tests in `apps/api/tests/test_sacco_loans.py` | Disbursement accounting, live bank/M-Pesa settlement, PostgreSQL migration/restore, finance UAT |
| Property, hotel and restaurant | Domain resource/lifecycle and linked room/unit/table transitions in `apps/api/tests/test_industry_workflows.py` | Full payment, inventory/procurement, tax, reporting and frontend journeys; tenant/branch PostgreSQL tests and UAT |
| Services | Service catalogue, bookings, appointments, job cards, projects, tasks, quotations, contracts, recurring billing, support and equipment resources/lifecycles | End-to-end scheduling, technician assignment, contract billing, service history, customer portal and UAT |
| Industry branch isolation | Branch-scoped property, hotel, restaurant, industry and services records now require branch ownership on creation; list queries exclude organization-wide and foreign-branch rows for branch-scoped memberships. Regression coverage in `apps/api/tests/test_industry_workflows.py`. | PostgreSQL/RLS and selected-branch integration tests, domain-specific operational validation and frontend UAT |

### CI evidence

- Backend and frontend CI passed on commit `e7d53f29be7dc909e9d1d5f8ae40bf9100da1c69` (workflow runs `43701297741` and `43701297732`).
- Additional branch-scope and journal-integrity regression tests were then committed as `538caa77be99364f82466205046108cbb0d47ee9`; CI for this newer commit must pass before it is treated as the current verified head.
- No production deployment, backup restoration, external-provider settlement, or customer UAT is claimed by this register update.


### Latest in-progress increment

- Pharmacy stock reconciliation now includes every stock-ledger movement for the selected tenant and branch, including products with no remaining batch rows; it compares batch balances with the full movement ledger.
- Pharmacy and laboratory billing reconciliation now validates posted journal status, tenant-owned accounts, exact mapped account IDs, branch, debit/credit equality and expected total—not merely the presence of a posting link.
- Hospital admission, transfer and discharge end-to-end API journey remains covered by the healthcare acceptance tests.
- Property/hotel/restaurant/services operational records now enforce branch ownership at create, list, update and transition boundaries. Organization-wide records are no longer exposed to branch-scoped members through the generic industry list.
- Backend and frontend CI for the latest feature head `95bb820b3dbd40284c57e1c794c5f6f712e73f91` is running; no pass is claimed until that exact commit completes.
