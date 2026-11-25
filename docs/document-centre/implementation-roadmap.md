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

PR #493 is merged. Continue each subsequent stage on a clearly linked follow-up branch and pull request, with focused automated tests and a reviewable change summary. Do not merge or deploy based solely on code creation. Required gates are backend tests, frontend typecheck/build, two-tenant/multi-branch staging acceptance, private object-storage checks, PDF branding checks, and confirmation that root `src/` is synchronized to `apps/web/`. Production promotion requires separate approval and evidence.

## Implementation progress — follow-up to merged PR #493

### Stage 1 — implemented in PR #493
- Authenticated inline PDF preview, browser printing and individual PDF downloads.
- Server-side search, category/status/date/branch filters and pagination with access filtering before pagination.
- Bounded bulk ZIP export of up to 25 reviewed documents with per-document authorization and audit events.
- DOCX remains deferred until branded, tenant-safe conversion is available.
- Follow-up hardening caps combined bulk-export PDF payloads at 50 MB.

### Stage 2 — implementation in progress
- Published contract/agreement documents can be assigned to an active member of the same organisation and, for branch documents, the same permitted branch.
- Contract metadata includes start/end dates, renewal terms, notice period and optional acknowledgement due date.
- Assigned recipients have a dedicated inbox, can mark the exact document version viewed, and can record an authenticated acknowledgement.
- Acknowledgement evidence binds recipient account, timestamp, document version and SHA-256 content hash; repeat acknowledgement is idempotent.
- Creating a new document version clears the prior assignment and acknowledgement from the new draft while preserving the prior version record.
- This is an authenticated acknowledgement, not a claim of a qualified or jurisdiction-certified electronic signature. The secure signed-PDF attachment flow remains available for externally executed documents.
- Notification delivery and expiry reminders remain Stage 5 work; this stage does not claim that email/SMS has been sent.


## Progress update — retention/governance follow-up

A follow-up implementation branch adds:
- Authenticated document lifecycle metadata, including contract assignment/view/acknowledgement state.
- Organisation-admin legal/retention hold placement and release, with mandatory reason and audit event.
- Organisation-admin category-level retention policy configuration with bounded retention periods and archive preference.
- Route and payload validation tests.

This is a governance foundation, not a complete retention engine. Scheduled archival/disposal, automatic policy enforcement on every file lifecycle operation, legal-hold propagation to all linked source records, and recovery/integrity verification remain required.

## Remaining delivery gates after the follow-up

**Nine-category integration is not yet complete.** The shared Document Centre is available, but each category still needs its own authorized source-record adapters and generation events, covering Finance & Accounting, People & Workforce, Inventory & Supply Chain, Sales & Customer Operations, Education Management, Healthcare Management, Hospitality & Property, Financial Institutions, and Platform & Intelligence. Healthcare adapters require the stricter clinical privacy model; platform-owned PDFs must retain OneCore-only branding.

**Automated reminders are not yet complete.** The repository's existing encrypted email outbox and SMS/WhatsApp notification delivery architecture must be reused. Remaining work is to schedule contract expiry/renewal, pending acknowledgement, review and policy-expiry events; enforce tenant/branch scoping and idempotency; and expose delivery/receipt status. Do not introduce a second notification queue. Provider acceptance must not be labelled as recipient delivery.

**Electronic signatures:** the authenticated acknowledgement flow from PR #496 and uploaded signed-PDF retention are present. A legally qualified electronic-signature provider adapter, signer verification evidence, tamper-evident certificate/receipt validation and jurisdiction-specific legal review remain separate work.


### Reminder scheduler implementation progress

The follow-up branch now adds an API-hosted, PostgreSQL-advisory-lock-protected scheduler that checks published contract documents for 30-day, 7-day, 1-day and expiry events, and checks overdue recipient acknowledgements. It queues privacy-safe email notices into the existing encrypted identity-email outbox, respects active membership and the member's email preference, and records event markers to avoid repeat scheduling. It does not create a second worker database role or separate Render service.

Still required before this can be called complete:
- Add actual delivery-state visibility in the Document Centre and verify provider receipt semantics; email provider acceptance is not mailbox delivery.
- Add tenant/branch behavioural tests, concurrency/idempotency tests, and real staging outbox/worker verification.
- Implement and verify source-record adapters for all nine solution categories. This PR does not yet claim those integrations are complete.
- Add legal-hold enforcement to every linked-file deletion/archive/restore path and implement scheduled retention archival/disposal only after approved retention rules and legal review.
- Add provider-backed qualified electronic-signature support where legally required; authenticated acknowledgement and uploaded signed PDFs remain the supported evidence paths today.


## Follow-up implementation — delivery observability and lifecycle hardening

A further follow-up branch, `feat/document-centre-completion-lifecycle`, adds the following code-level changes:

- Adds an Alembic migration and SQLAlchemy constraint update permitting `document_lifecycle_reminder` in the existing encrypted identity-email outbox. This closes a mismatch between the enqueue service and the database check constraint.
- Changes reminder idempotency markers to be per recipient, so a successful enqueue for one member does not suppress retries for another member. Expired-contract events remain eligible after the contract end date until queued.
- Adds tenant- and branch-scoped Document Centre delivery-history and failed-reminder retry endpoints. The response contains delivery metadata only, never encrypted message content.
- Adds a Document Centre delivery-history panel with status, attempt count, provider status/message reference, delivered timestamp, last error and manual retry action.
- Extends the existing signed Resend webhook purpose allow-list to accept document lifecycle reminders, reusing the existing signature verification and provider-receipt handling.
- Extends managed-file deletion checks to reject deletion when a known linked Document Centre file reference is under legal hold. Signed PDF attachments remain immutable.

These are code changes only. They do not prove provider delivery or legal qualification, and they do not complete the retention or nine-category workstreams.

### Still open before this workstream can be accepted

- Scheduled archival with category-specific retention start rules and a controlled, independently approved disposal process.
- Recovery verification against actual private object-storage versions/backups, including restore drills and checksum validation.
- Universal legal-hold propagation across every source-record and file-linking route, not only references currently represented in Document Centre records.
- Source-record adapters and automatic document-generation hooks for all nine BOS solution categories, with special healthcare clinical access checks and platform-only branding.
- Provider-backed qualified electronic signatures, signer identity verification, validated certificate/receipt evidence and jurisdiction-specific legal review. A provider must be selected and its qualified status verified for the applicable jurisdiction.
- Frontend/API/backend automated tests, two-tenant/multi-branch PostgreSQL acceptance, object-storage tests and live staging provider receipt verification.

No production migration, deployment, archival, disposal or live provider delivery is claimed by this branch.


## Retention execution and BOS source automation follow-up

The follow-up branch `feat/document-centre-retention-and-category-automation` adds:

### Retention
- The existing API process now schedules archive, restore-copy verification and independently approved disposal cycles; no separate database-owning worker is introduced.
- Eligible published documents are archived only after their configured category retention period and only when no active document or linked-source legal hold is found.
- Every referenced ManagedFile and version is copied into a tenant-specific private archive prefix. Each archived object is read back and SHA-256 checked.
- A tenant-scoped archive Record stores a document content snapshot and its checksum alongside the file/version manifest.
- A restore drill copies each archive object to an isolated temporary key, reads it back, verifies SHA-256 and size, then deletes the temporary copy. Snapshot integrity is also checked.
- Disposal is a two-person flow: an organisation administrator requests disposal with a reason; a different organisation administrator approves. The worker rechecks the verified archive, recovery result, elapsed retention period and all linked legal holds immediately before deleting originals and archive objects.
- Partial storage deletion is retryable and idempotent. The document content is redacted only after every object key is confirmed absent.
- The shared ManagedFile deletion route now checks legal holds on all tenant Records, including linked source records, file-version IDs and object-key references.
- Healthcare documents also honour the existing encrypted branch retention policy; a missing policy or active healthcare legal hold blocks archive/disposal, and the healthcare statutory retention period is applied as a minimum.

### Nine-category document automation
- Published templates can be configured with a BOS source category, source module, source record types, placeholder-to-field mapping, title template and optional allowed source statuses.
- Matching source events automatically create draft Document Centre records; they remain subject to the existing maker/checker review and publication lifecycle.
- A transactional SQLAlchemy source-event adapter emits allow-listed projections from Finance invoices, HR employees/payroll/leave, Inventory transfers/stocktakes/reservations, POS/CRM sales, Education attendance/assessments, Healthcare encounters, SACCO membership/transactions/loans.
- Record-backed Hospitality & Property and Platform & Intelligence events are supported through the explicit source-module registry.
- Healthcare source projections deliberately exclude encrypted clinical notes. Generated clinical documents retain patient ID and are checked against OneCore's patient-specific healthcare access grants on Document Centre read/search/PDF routes.
- A guided Document Centre template panel configures automatic generation without a raw JSON editor.

### Boundaries and acceptance still required
- This branch does not change the uploaded signed-PDF workflow into a qualified electronic signature. Uploaded signatures and signed PDFs remain stored evidence with signer metadata and audit history, not a qualified signature certificate.
- Healthcare clinical-note content generation still requires a dedicated clinical projection adapter that uses the healthcare privacy/consent model; encrypted clinical text is intentionally not copied into the general document event stream.
- Category automation requires an approved/published template and an administrator-configured field mapping for each source workflow. A module appearing in the registry does not mean every possible record type in that module is automatically mapped.
- Full staging acceptance is still required: two-tenant and multi-branch isolation, PostgreSQL scheduler concurrency, private object storage copy/restore/delete drills, legal-hold propagation tests for every source-link pattern, clinical patient-grant checks, frontend build, and real workflow-to-document tests for all nine categories.
- No production archival, disposal, database migration or deployment is claimed until those checks pass.
