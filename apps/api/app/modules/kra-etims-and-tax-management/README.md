# KRA eTIMS and Tax Management

Master specification category: **19**

## Source scope
KRA PIN, branch/till and tax classification; VAT; invoice transmission via the applicable authorized OSCU/VSCU method; KRA responses/identifiers/QR where returned; credit/debit notes, corrections and permitted cancellations; supplier invoices; history/export; retries/duplicate prevention; VAT summaries, tax periods, estimates, reminders, payment references and reconciliation. Returns filing and tax payments are separate unless KRA explicitly authorizes those APIs.

## Implementation status
**In progress — not accepted.** The existing `ETIMS_*` settings and provider registry prove configuration visibility only. They do not implement an eTIMS adapter or prove KRA connectivity. The existing statutory-tax-summary endpoint is a general-ledger workpaper, not statutory filing or eTIMS compliance.

The verified gap register, required sequence and release gates are maintained in [Stage 19 KRA eTIMS acceptance](../../docs/STAGE_19_KRA_ETIMS_ACCEPTANCE.md).

## Non-negotiable safety boundaries
- Tenant and branch isolation applies to all taxpayer, tax-code, invoice, supplier-document, period and transmission records.
- Use only the current KRA-authorized OSCU/VSCU method and the approved taxpayer-specific contract.
- Never fabricate KRA acceptance, receipt numbers, invoice control numbers, QR data or filing/payment status.
- Treat a timeout after dispatch as an unknown outcome; reconcile before retrying.
- Persist immutable invoice revisions and stable idempotency keys before dispatch.
- Do not infer return filing or tax payment capabilities from invoice-transmission access.
- Keep live transmission disabled until provider onboarding, sandbox evidence and release approval are complete.

## Required implementation
- Taxpayer registration and effective-dated branch/till/device configuration.
- Effective-dated tax classifications, exemptions and reviewed GL mappings.
- Immutable source invoice snapshots and tax calculation evidence.
- Durable transmission outbox, provider adapter, response history and unknown-outcome recovery.
- Linked credit/debit-note and permitted correction/cancellation lifecycle.
- Supplier tax invoice evidence, VAT workpapers, period controls, estimates/reminders and payment-reference reconciliation.
- Responsive workspace, tenant/branch/RLS tests, PostgreSQL migration tests, integration tests and role-based UAT.
