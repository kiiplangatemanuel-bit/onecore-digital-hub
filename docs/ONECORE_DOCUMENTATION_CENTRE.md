# OneCore Documentation Centre

## Purpose

The OneCore Documentation Centre is the governed corporate knowledge system for OneCore Technologies Ltd and OneCore Digital Hub. It serves public visitors, organization users, developers and Root Superadmins from the existing `knowledge_base_articles` database. Version history, approval records, sources, attachments, feedback and audit events remain part of the existing knowledge lifecycle.

## Four knowledge spaces

| Audience | Intended readers | Content | Surface |
|---|---|---|---|
| `platform_public` | Visitors and customers | Company profile, services, product explanations, customer FAQs, approved public tutorials | Public `/docs` |
| `organization` | Organization members | Role-based manuals, module instructions, workflows, troubleshooting and onboarding | Authenticated organization Knowledge Base |
| `developer` | Users with developer access | API references, SDKs, webhook and integration specifications, technical tutorials | Developer-authorized knowledge |
| `platform_internal` | Root Superadmin | Platform operations, security, governance, deployment, incidents and internal procedures | Superadmin Knowledge Base |

Organization content supports two scopes:
- Tenant-specific procedures have an owning `organization_id` and are visible only to that organization.
- Reusable organization-wide manuals have audience `organization` and a null `organization_id`. They become visible to active members of every organization only after the global-manual RLS migration is deployed.

A global template must never contain one tenant's records, credentials, private procedures or personal information. The database constraint and RLS migration preserve the distinction between global templates and tenant-owned documents.

## Current library inventory

The existing database contains **94 articles**, with **94 pending approval records**, **95 version snapshots**, **95 source citations** and **0 published articles** at the last verified inventory.

| Audience | Articles | Current scope |
|---|---:|---|
| Public | 9 | Platform-wide, awaiting approval |
| Organization | 45 | Tenant-scoped to the current Nexus organization; includes 22 module guides |
| Developer | 8 | Platform-wide, awaiting approval |
| Superadmin internal | 32 | Platform-wide, awaiting approval |
| **Total** | **94** | **None auto-published** |

The 22 module guides were initially imported for Nexus. The new migration enables global organization templates, but those 22 articles remain Nexus-scoped until the migration is safely applied and the content is reviewed for conversion. No production schema migration or bulk scope change is implied by the source branch.

## Review and publishing

1. Import or author content as `draft` or `pending_review`.
2. Attach authoritative source citations and supporting media.
3. Create an immutable version snapshot and pending approval record.
4. Root Superadmin checks accuracy, audience, tenant scope, role permissions, media redactions and current product behaviour.
5. Superadmin may approve an article individually or select multiple pending articles and use **Publish selected**.
6. Bulk publication is atomic: if any selected article is missing, no longer pending or lacks a matching pending approval record, the batch is rejected without partial publication.
7. Publication records the reviewer, decision, timestamp, version snapshot and audit event.
8. Rejected, draft and archived articles never enter public/member assistant retrieval.
9. Material edits create a new version and return the content to review.

Repository-imported articles carry the `system-generated-docs` tag. This allows the designated Root Superadmin review workflow to approve generated drafts even when the same account performed the import; it does not bypass audience, tenant or row-level security controls.

## Media and learning content

- Screenshots must be captured from the current UI, use callouts and alt text, and redact tenant names, personal data, balances, patient/student/employee records, tokens and keys.
- Video lessons require a title, language, captions/transcript, duration and chapter markers.
- The existing private attachment workflow now accepts scanned PNG, JPEG, WebP, MP4 and WebM files as well as document formats. Public article media is served only when the parent public article is published and the attachment scan status is clean.
- Organization-wide media is attached by Root Superadmin to a global manual and delivered only to active organization members through the new scoped route.
- Do not embed private object-storage URLs directly in article text.

## Kiswahili and translations

Kiswahili versions are separate articles, not silent overwrites. Use `lang:sw` and `translation-of:<article-id>` tags until typed translation metadata is added. Keep API names, code identifiers and field names unchanged; have a bilingual reviewer verify the translation before publication.

## Tutorials and role manuals

A procedure should include purpose, intended role, required permission, prerequisites, numbered actions, expected outcome, validation, common errors, safe recovery and escalation. The 22 canonical modules are finance, billing, CRM, POS, HR, customer administration, developer, inventory, procurement, workflows, school, hospital, pharmacy, laboratory, SACCO, property, hotel, restaurant, industry, documents, reports and website.

A manual must reflect the backend permissions and real workflow. It must not instruct a user to perform an action their role cannot perform.

## Knowledge assistant and recommendations

The API now provides:
- `POST /api/v1/knowledge-base/public/assistant` — public, published articles only.
- `POST /api/v1/knowledge-base/assistant` — published articles visible to the active member.
- `POST /api/v1/knowledge-base/platform/assistant` — published platform-wide articles for Root Superadmin; tenant-owned articles are excluded.
- Audience-filtered related-article endpoints for public, organization and platform knowledge.

The assistant must retrieve and authorize articles before model invocation, use published content only, cite article IDs, discard uncited answers and abstain when evidence is missing. It must not use general model knowledge, repository files, web results, drafts, uploads or tenant records as evidence. It cannot approve content, execute transactions or change settings.

## API and RLS

The existing API routers are:
- `/api/v1/knowledge-base` for search, public articles, article management, related recommendations and the knowledge assistant.
- `/api/v1/knowledge-base/lifecycle` for submission, approval, rejection, version history, sources, attachments, media and feedback.

The Superadmin bulk action is `POST /api/v1/knowledge-base/lifecycle/platform/articles/bulk-approve` with `article_ids` and an optional review `note`.

The global organization manual migration adds read policies for active members of the current tenant context. It does not grant access to another tenant's private article, draft, attachment or version.

## Release checks

Before production release:
- Apply and verify migration 0145 in staging; inspect the complete migration chain and RLS policies.
- Run API knowledge-base and lifecycle tests.
- Run frontend lint, tests, type checks and production build.
- Verify public users see only published `platform_public` articles and their clean media.
- Verify organization members see global published manuals plus their own tenant's published articles only.
- Verify organization administrators can manage only tenant-owned drafts and cannot edit shared global templates.
- Verify developers can access developer content only with the required role/permission.
- Verify Root Superadmin can author and review all audiences.
- Test single approval, rejection, bulk approval, invalid batch rollback, version snapshots and audit events.
- Test image/video signatures, malware scan handling, private download URLs and attachment audience checks.
- Test English/Kiswahili assistant answers, citations, unsupported-question abstention and cross-tenant isolation.
- Confirm no draft becomes public before explicit approval.
- Promote only after staging acceptance; do not describe a branch change as a production deployment.
