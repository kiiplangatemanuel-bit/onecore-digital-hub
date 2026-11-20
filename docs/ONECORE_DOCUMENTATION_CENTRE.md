# OneCore Documentation Centre

## Purpose

The OneCore Documentation Centre is the governed source for public help, organisation procedures, developer references and restricted platform operations guidance. Article content is stored in the existing `knowledge_base_articles` database table. The existing article version, approval, source, attachment and feedback tables remain the lifecycle record.

## Audience and access model

| Audience | Intended readers | Publication surface |
|---|---|---|
| `platform_public` | Visitors and all OneCore users | Public `/docs` knowledge centre |
| `organization` | Members of the owning organisation | Authenticated organisation Knowledge Base |
| `developer` | Users with the developer role | Developer-authorized knowledge search |
| `platform_internal` | Root Superadmin only | Superadmin Knowledge Base |

Organisation articles always retain their `organization_id`. Public and platform-wide articles have no organisation owner. The API filters the audience and tenant before returning article content; frontend filtering is not an authorization boundary.

## Review and publishing

1. Documentation is imported or authored as `draft` or `pending_review`.
2. Pending articles have an approval record and an immutable version snapshot.
3. Root Superadmin reviews each article, its audience, source and content.
4. Superadmin may approve an article individually or select multiple pending articles and use **Publish selected**.
5. Bulk publication is atomic: if any selected article is missing, no longer pending, or lacks a matching pending approval record, the batch is rejected without partial publication.
6. Publication records the reviewer, decision, timestamp, version snapshot and audit event.
7. Rejected or archived articles are not returned by public or ordinary member knowledge queries.

Repository-imported articles carry the `system-generated-docs` tag. That tag permits the designated Root Superadmin to approve generated drafts even when the same account performed the import. It does not grant access to manually submitted articles or bypass the audience/tenant authorization filters.

## Current repository import

The initial production import contains 60 repository-derived draft articles:

- 3 public guides
- 22 organisation guides for the current Nexus organisation
- 7 developer references
- 28 Root Superadmin-only operational and implementation references

All 60 articles were imported as `pending_review`, with one version snapshot, one pending approval record and one repository source citation each. None was published by the import. Public content remains hidden until Superadmin approval.

## Content governance

- Treat repository-derived implementation and operational documents as review material, not as proof that every described feature is currently enabled in production.
- Confirm current UI paths, role names, permissions, provider behavior, statutory rules and workflow status before publication.
- Never publish credentials, access tokens, secrets, personal data, patient records, payroll data, tenant-specific records, internal recovery instructions or exploitable security details to public or organisation audiences.
- Keep platform security, production database, recovery and privileged operations documents in `platform_internal`.
- Keep developer/API material in `developer` and verify that examples contain placeholders rather than live credentials.
- Keep organisation procedures scoped to their owning organisation.
- Record authoritative sources and update article versions when guidance changes.

## API workflow

The existing API routers are:
- `/api/v1/knowledge-base` for public, organisation and platform knowledge queries and article management.
- `/api/v1/knowledge-base/lifecycle` for submission, approval, rejection, version history, sources, attachments and feedback.

The Superadmin bulk action is `POST /api/v1/knowledge-base/lifecycle/platform/articles/bulk-approve` with `article_ids` and an optional review `note`. It requires a Root Superadmin session.

The public documentation list is `GET /api/v1/knowledge-base/public/articles`. It returns only published `platform_public` articles with no organisation owner.

## Release checks

Before announcing the centre as production-ready:
- Run API knowledge-base and lifecycle tests.
- Run frontend lint, tests and production build.
- Verify public users can see only published `platform_public` articles.
- Verify organisation members see public articles plus published articles for their own organisation only.
- Verify developers can access developer documentation only when their role permits it.
- Verify Root Superadmin can review all audiences, including tenant-scoped articles, without changing their tenant ownership.
- Test single approval, rejection, batch approval, invalid batch rollback, version snapshots and audit events.
- Confirm no repository-derived draft becomes public before an explicit approval.
