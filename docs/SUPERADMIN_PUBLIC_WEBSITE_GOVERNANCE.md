# Superadmin Public Website Governance — implementation increment

## Objective
Govern every public OneCore website surface from the existing Superadmin Control Centre. Preserve one frontend, one FastAPI service, one production database, existing identity/MFA, public URLs and existing role/tenant protections. Do not create a second CMS, admin portal, identity store or database.

## Existing repository findings
- Public routes already exist for community, events, careers, documentation, status, partners and other public surfaces.
- `apps/api/app/api/portal_workflows.py` stores typed portal records and provides published-only public reads, plus partial community, event and applicant workflows.
- `apps/web/src/routes/superadmin.tsx` has announcements and maintenance notices, but not a complete public-site governance workspace.
- Existing platform roles include `cms_admin` and `recruitment_admin`; privileged roles require MFA and backend permission checks.
- The Superadmin tracker already records central CMS, media, careers, community, docs and events governance as incomplete.

## Public surfaces under Superadmin
1. Homepage, public pages, navigation, calls to action and SEO metadata.
2. Products, solutions and public pricing display metadata (authoritative catalogue remains the source of commercial prices).
3. News, announcements, release notes and public notices.
4. Community suggestions, discussions, comments/replies, votes/reactions, reports, moderation, locking and archiving.
5. Events, venues/online links, timezones, registration windows, capacity, waitlists, cancellations, attendance and materials.
6. Careers: categories, vacancies, applications, CV/cover letters, screening, interviews, feedback, offers, notifications and retention.
7. Documentation and knowledge base: drafts, review, approval, versions, categories, tags, search and translations.
8. Partners, developer resources, trust/security disclosures, public status and incident communications.
9. Maintenance notices, downloadable resources, media library, contact details, social links and newsletter campaigns.
10. Sitemap, robots/noindex, redirects, accessibility, translations, analytics and content expiry.

## Superadmin workspace
Add a permission-filtered **Public Website** navigation group: Overview; Pages & Homepage; Products & Solutions; News & Announcements; Community; Events; Careers; Documentation; Partners; Developer Resources; Trust & Status; Maintenance; Media Library; Navigation & SEO; Translations; Newsletter/Campaigns; Analytics; Publishing Queue.

Each section requires real API-backed list/detail/create/edit/archive flows, search/filter/pagination, preview, and responsive loading/empty/error states. Use guided forms, not raw JSON editors.

## Publication lifecycle
- Draft -> Pending Review -> Approved -> Scheduled/Published -> Archived/Withdrawn.
- High-impact content requires a second authorized approver; author cannot approve their own submission.
- Root Superadmin break-glass actions require a reason and audit record.
- Scheduling/expiry is timezone-aware and server-side.
- Public endpoints return only approved, published, non-expired content.
- Preview is authenticated and noindex.
- Audit create/edit/submit/approve/publish/schedule/withdraw/archive/moderation with actor, timestamp, reason and before/after metadata.
- Publishing must be idempotent and safe under retries.

## Community
Public visitors can read published suggestions/discussions. Posting, commenting, replying and voting require authenticated user accounts and rate limits. Enforce one vote per user per suggestion, allow vote changes, and provide abuse reports, moderation queue, edit history, lock/archive and reasoned removal. Sanitize rendered content and protect personal data.

## Events
Provide public listing/detail, timezone-aware schedules, registration/cancellation, capacity, waitlist promotion, confirmations/reminders and attendance. Attendee records remain private; public responses never expose registration lists or personal information.

## Careers
Public vacancy listing and applications remain separate from privileged recruitment workflows. Candidate CVs and applications are private and owner-scoped. Recruitment Admin manages pipeline, interview feedback, permitted status transitions, applicant communications and retention/deletion requests. Never expose applicant data through public content endpoints.

## Security and permissions
Add granular platform permissions per domain (read/create/edit/submit/approve/publish/moderate/archive/export/media/SEO). Grant least privilege to CMS Admin and Recruitment Admin. Enforce backend authorization on every endpoint; UI visibility is not security. Preserve MFA, session validation, audit, tenant/branch boundaries and applicant privacy. Validate uploads, separate public/private storage, scan files and use signed access for private assets.

## Data/API design
Reuse `portal_workflow_records` only where its ownership and lifecycle semantics fit. Add normalized additive migrations for approvals, revisions, media, votes/reactions, moderation reports, event capacity/waitlist and scheduled publication as needed. Add constraints/indexes and PostgreSQL RLS for private/user-owned records. Global content must not be represented as tenant-owned content. Public reads are read-only, published-only, bounded and paginated. Use typed schemas, reject unsafe HTML/secret-like fields and enforce state transitions.

## Frontend
Preserve current public visual design and URLs while connecting them to real APIs. Public routes include `/`, `/community`, `/events`, `/careers`, `/docs`, `/partners`, `/developers`, `/trust` and `/status`. Editors and previews live inside the existing admin application; private/admin pages remain noindex and absent from public navigation/sitemaps. Keep applicant and organization workspaces separate from platform administration.

## Verification gates
- Unit/API tests for all lifecycle transitions.
- Permission matrix tests for Root Superadmin, CMS Admin, Recruitment Admin, unrelated platform roles, ordinary users and anonymous visitors.
- Negative tests proving public endpoints never return drafts, applications, CVs, attendee lists or moderation-only data.
- PostgreSQL migration upgrade/downgrade/re-upgrade and RLS behavior tests.
- Frontend typecheck/lint/build and browser E2E for create -> review -> approve -> publish -> public visibility; suggestion -> comment/vote/moderation; event registration/waitlist; vacancy application/recruitment.
- Regression tests for login/MFA, notices, maintenance banner, public pages and applicant portal.
- Staging UAT, backup/restore and rollback evidence before production promotion.

## Delivery order
1. Permission model, shared publishing lifecycle, audit, migration and API contracts.
2. Superadmin Public Website shell and publishing queue.
3. Community suggestions/discussions and moderation.
4. Events management and registration lifecycle.
5. Careers management and candidate lifecycle.
6. Homepage/pages/media, announcements, docs, partners, developer/trust/status content.
7. SEO, translations, newsletter/campaigns, analytics and full acceptance.

## Release rule
This document is a scope and acceptance contract, not evidence of completed implementation. No section is complete until code, tests, migration checks and staging evidence exist. Do not deploy or modify production data without explicit release approval.
