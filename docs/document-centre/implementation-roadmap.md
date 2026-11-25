# OneCore Document Centre — staged implementation plan

This roadmap extends the existing Document Centre in PR #493. It is not a replacement document system. All stages must reuse the existing tenant-scoped Record persistence, ManagedFile/private object storage, membership and branch scope, shared permissions, workflow engine, audit events and organisation PDF branding.

## Non-negotiable compatibility rules

- Preserve PR #493's organisation identity, private PNG logo storage, signed-PDF version pinning, maker/checker publication and organisation/platform PDF branding.
- Preserve the existing FastAPI modular monolith, PostgreSQL/Alembic history, Render API and Vercel frontend.
- No new public API, parallel document database, direct object-store URLs without authorization, or production migration without an explicit need and staging evidence.
- Never expose another organisation's or branch's document metadata, content, preview, export, or signed attachment.
- Never silently overwrite a published or signed version. A change creates a new immutable version and approval cycle.
- Every sensitive action must be audited, and signed-file retention/deletion safeguards must remain effective.
- Root `src/` is the frontend source of truth; verify generated/synchronised `apps/web/` before Vercel promotion.

## Stage 1 — document usability and controlled exports

**Implementation status:** Code added to PR #493 for authenticated inline PDF preview, print request auditing, audited individual PDF download, server-side searchable/filterable/paginated register, active-branch/date/category/status filters, and a maximum-25-item ZIP export. Automated execution and two-tenant staging acceptance remain pending because the current GitHub Actions jobs fail before running steps. DOCX export is deliberately deferred until an equivalent branded and tenant-safe renderer can be validated.

Deliver:
- Authenticated inline PDF preview using the existing server-side organisation branding callback.
- Explicit PDF download and browser print from the preview.
- Editable DOCX export only after equivalent organisation identity/branding and tenant-safe rendering are implemented; do not ship an unbranded or misleading export.
- Document register search and filters for category, status, branch and date, with server-side pagination and access filtering before results are returned.
- Bounded bulk export (initial cap 25 documents), with each item individually authorized, audit records for the export, safe filenames and no cross-tenant aggregation.
- Audit preview, download, print/export initiation, and bulk export without recording document body or sensitive placeholder values in audit details.

Acceptance:
- Preview and download require authentication, active membership, document read permission, branch access and category-level access.
- Drafts remain unavailable for official preview/export; in-review visibility follows the existing approval policy and must not imply publication.
- PDF preview and download are byte-equivalent and retain the organisation's logo/identity and exact footer on every page.
- Search/filter cannot reveal counts or metadata from inaccessible records.
- Bulk export fails closed on any unauthorized item; size/count limits are enforced.
- Tests cover two organisations, multiple branches, HR-sensitive categories, audit events, PDF branding and response headers.

## Stage 2 — contract lifecycle and acknowledgement

Deliver:
- Employee/recipient assignment and controlled document delivery.
- Electronic acknowledgement/signature capture with signer identity, explicit consent text, timestamp, document version/hash, request metadata and immutable evidence.
- Contract states: draft, in review, approved, published, sent, viewed, acknowledged/signed, expired, superseded, terminated.
- Contract start/end dates, renewal terms, notice periods and expiry reminders.
- Preserve externally signed PDF upload as a supported path; do not describe a typed name as a legally qualified digital signature.
- Signed document and evidence are immutable; corrections create a superseding version.

Acceptance:
- Maker/checker remains independent.
- Recipient can only access documents assigned to them, with tenant and branch checks.
- Signature/acknowledgement evidence is bound to exact document version and content hash.
- Expiry/renewal transitions are idempotent and auditable.
- Legal validity is configurable and reviewed for the relevant jurisdiction before production use.

## Stage 3 — governance, security and retention

Deliver:
- A document permission matrix aligned with shared roles, entitlements, branch access and sensitive HR/clinical classifications.
- Explicit retention schedules, legal holds, archival and controlled disposal workflows.
- Access/download/print/signature audit coverage, with sensitive values excluded from logs.
- Signed-document immutability and object-version integrity checks.
- Malware scan state and quarantine handling for all uploaded document types.
- Secure, short-lived access links; no public object keys.

Acceptance:
- Negative tests cover tenant/branch boundary crossing, unauthorized downloads, privilege escalation, deletion of signed/legal-held files and stale/replayed links.
- Retention jobs are dry-run capable, idempotent and auditable; no automatic permanent deletion without approved policy.
- Recovery tests prove metadata and object versions remain consistent.

## Stage 4 — OneCore-wide document service integration

Integrate through shared document APIs/events, not independent document stores:
- Finance & Accounting: invoices, receipts, statements, vouchers, reports.
- People & Workforce: contracts, letters, policies, payslips and HR records.
- Inventory & Supply Chain: requisitions, RFQs, purchase orders, goods receipts and supplier agreements.
- Sales & Customer Operations: quotations, invoices, receipts, customer statements.
- Education: admissions, fee statements, report cards and student letters.
- Healthcare: authorized clinical, laboratory, pharmacy and billing records with stricter clinical privacy.
- Hospitality & Property: bookings, tenancy/lease agreements, rent statements and maintenance records.
- Financial Institutions: member, loan, guarantor, repayment and statements.
- Platform & Intelligence: platform-owned legal/policy documents with OneCore-only branding.

Acceptance:
- Shared document references and permission checks are used by each category.
- Organisation-owned documents receive organisation branding; platform-owned documents receive OneCore-only branding.
- No customer or clinical data is exposed through platform administration or cross-category search.

## Stage 5 — reminders, delivery and operational automation

Deliver:
- Contract, licence, policy and insurance expiry reminders.
- Pending review/signature reminders and overdue approval escalation.
- Multi-channel delivery through existing notification/outbox services, with provider receipts, retry/backoff and idempotency.
- Delivery preferences, recipient consent and delivery history.

Acceptance:
- Retries cannot duplicate signed requests, published versions or business actions.
- Failed delivery is visible and recoverable; provider acceptance is not misreported as recipient delivery.
- Tenant-specific schedules and quiet-hour policies are respected.

## Delivery gates

Each stage is implemented on the existing PR #493 feature branch (or a clearly linked follow-up PR if the original has merged), with focused automated tests and a reviewable change summary. Do not merge or deploy based solely on code creation. Required gates are backend tests, frontend typecheck/build, two-tenant/multi-branch staging acceptance, private object-storage checks, PDF branding checks, and confirmation that root `src/` is synchronized to `apps/web/`. Production promotion requires separate approval and evidence.

## Progress update — 2026-11-25

Implemented on the existing feature branch:
- Added authenticated document lifecycle metadata endpoint: `GET /{document_id}/lifecycle`.
- Added authenticated, version-bound acknowledgement endpoint: `POST /{document_id}/acknowledgements`. It requires explicit consent text, records the authenticated user, timestamp and SHA-256 fingerprint of the version content, and rejects duplicate acknowledgement by the same user for the same version. This is an acknowledgement record, not a qualified electronic signature.
- Added organisation-admin retention/legal-hold control: `POST /{document_id}/retention-hold`, with a reason and audit event for placement/release.
- Added route/payload validation tests for these additions. Tests have been authored but not executed.

Still not complete and must not be represented as production-ready:
- Recipient assignment, employee/recipient self-service access, legally reviewed e-signature provider integration, and contract term/renewal/expiry lifecycle.
- A retention schedule engine, archival/disposal execution, legal-hold enforcement across every file deletion/restore route, and object-integrity verification.
- Automatic document generation from each of the nine solution categories. The shared Document Centre and PDF renderer exist, but domain-specific lifecycle hooks and source-record authorization are not yet wired.
- Document-specific reminders and delivery receipts. The repository has shared workflow email/SMS/WhatsApp outboxes and worker architecture, but the Document Centre has not yet been integrated with these services for contract expiry, signature and review reminders. Worker/provider production readiness remains separately gated.

Next implementation must inspect and reuse the existing notification outboxes and employee lifecycle records, then add tenant/branch-scoped domain adapters with per-category tests. Do not add a parallel notification engine or direct worker database access.
