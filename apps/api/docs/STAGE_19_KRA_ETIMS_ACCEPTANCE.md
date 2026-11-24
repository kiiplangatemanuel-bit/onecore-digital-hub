# Stage 19 — KRA eTIMS and Tax Management Acceptance

**Status: IN PROGRESS — NOT ACCEPTED.** This document records the verified repository gap audit and the release contract. It does not claim KRA connectivity, statutory certification, filing, or payment execution.

## Repository audit

The Stage 19 module directory currently contains only a README, module metadata and a Python module-key scaffold. The existing `ETIMS_*` settings and provider registry establish configuration visibility only. The provider registry correctly reports configured providers as `configured_unverified`; environment variables are not a successful KRA handshake.

The existing accounting statutory-tax-summary endpoint is a ledger workpaper only. Its documentation explicitly excludes Kenyan tax treatment, tax-invoice validation, statutory liability calculation, returns filing and eTIMS connectivity. POS tax percentages are organization-configured and do not establish KRA tax-category mapping, exemptions, compliant numbering or device certification.

## Mandatory boundaries

- Preserve the existing OneCore API, tenant database, Render service and frontend deployment. Do not provision a second API or database.
- Every tax configuration, invoice, supplier document, tax period, transmission attempt, response, reminder and reconciliation record must be organization-scoped and branch-scoped where applicable.
- The KRA adapter must use only the current authorized OSCU/VSCU integration method and the exact approved request/response contract for the taxpayer's onboarding path.
- Never fabricate a KRA receipt, invoice control number, QR code, success response or tax status.
- A timeout or transport failure after request dispatch is an **unknown outcome**, not a safe retry. Reconcile/query the provider using its supported correlation mechanism before resubmission.
- Use a stable local invoice UUID/idempotency key and persist the exact request hash and provider correlation before network dispatch. Prevent a second transmission for the same invoice revision.
- Credit/debit notes and cancellation/correction operations must reference the original accepted invoice and follow only provider-authorized state transitions.
- Tax return preparation, statutory filing and tax payments remain distinct workflows. No filing or payment endpoint may be inferred from invoice-transmission access.
- No production schema migration, live credential use, invoice transmission or deployment is authorized by this stage branch.

## Gap register

| Area | Existing evidence | Required closure |
|---|---|---|
| Taxpayer identity | Organization profile contains general tax PIN/VAT fields | Dedicated validated tax registration, legal name, PIN, VAT status, effective dates and audit history |
| Branch/till/device | No Stage 19 domain records | Tenant-owned branch/till/device registrations, authorization state and environment separation |
| Tax classification | POS has generic organization-configured percentages | Effective-dated tax codes, inclusive/exclusive treatment, exemptions/zero-rated rules and explicit reviewed GL mappings |
| Sales invoice source | Sales/POS/accounting invoices exist | Immutable invoice snapshot and validated source-to-tax mapping; preserve the originating transaction |
| eTIMS transmission | ETIMS environment settings only | Versioned authorized OSCU/VSCU adapter, credential handling, signed/secure transport as specified by KRA, request/response persistence and provider reconciliation |
| Idempotency/retries | Generic provider status only | Unique invoice-revision key, durable outbox, attempt history, duplicate prevention and unknown-outcome reconciliation |
| KRA response | No Stage 19 response model | Store provider IDs, receipt/control number, QR payload/URL only when actually returned, accepted/rejected status and raw-response digest |
| Credit/debit notes | Existing accounting credit-note workflows | Link to original eTIMS invoice; transmit only supported correction/credit/debit operations and reconcile the provider result |
| Supplier invoices | Procurement/AP workflows exist | Supplier tax invoice metadata, validation evidence and source-to-AP/tax workpaper linkage |
| Tax periods/workpapers | General ledger tax summary exists | Period lifecycle, draft/locked/submitted evidence states, VAT output/input schedules and drill-down to source documents |
| Estimates/reminders | No Stage 19 lifecycle found | Configurable reminders and estimates clearly labelled as estimates, not filed returns or tax advice |
| Tax payment references | Existing bank/payment evidence workflows | Record authorized external payment references and reconcile only imported/provider-confirmed settlement evidence |
| Workspace | No dedicated Stage 19 workflow found | Registration, tax-code mapping, invoice queue, rejection resolution, supplier invoices, period workpapers, history and exports |
| Verification | No Stage 19-specific tests found | API, tenant/branch/RLS, migration, concurrency, idempotency, retry, unknown-outcome, source-to-GL and browser acceptance tests |

## Required implementation sequence

1. Taxpayer registration and branch/till/device configuration with maker-checker approval and audit.
2. Tax codes/rates/exemptions and reviewed mapping to existing accounting control/revenue accounts.
3. Immutable invoice tax snapshots sourced from existing sales/POS/accounting transactions.
4. Durable eTIMS transmission outbox and provider-neutral contract; keep dispatch disabled until the authorized KRA contract is configured.
5. OSCU/VSCU adapter for the approved taxpayer route, including request signing/authentication exactly as KRA specifies, response parsing, correlation and unknown-outcome recovery.
6. Credit/debit-note and permitted cancellation/correction lifecycle linked to accepted source invoices.
7. Supplier tax invoice capture and evidence, VAT period workpapers, estimates/reminders, exports and tax payment-reference reconciliation.
8. Workspace integration and full regression/integration tests.

## Release gates

- Exact current KRA onboarding route, official technical specification/version, approved environment/base URL, credentials/certificates, taxpayer/device registration and callback/query contract must be supplied through the authorized KRA onboarding process.
- Provider sandbox tests must demonstrate accepted and rejected invoices, duplicate dispatch prevention, timeout/unknown outcome recovery, credit/debit-note references and provider response persistence.
- Run Alembic upgrade/downgrade/re-upgrade on disposable PostgreSQL; test runtime-role least privilege, forced tenant/branch RLS, cross-tenant and cross-branch negative cases, concurrency and recovery.
- Demonstrate source invoice → eTIMS response → accounting/tax workpaper reconciliation in isolated staging.
- Obtain finance/tax owner UAT and independent tax/legal review before production use.
- Do not merge, deploy or enable live transmission until all evidence is attached and release approval is recorded.

## Current acceptance decision

**Not accepted.** The repository currently has a scaffold and generic accounting tax workpaper, not an eTIMS/tax-management implementation. External KRA connectivity cannot be completed or truthfully verified without the taxpayer's authorized integration method, current provider contract and credentials. No production data or services are to be changed to bypass that dependency.
