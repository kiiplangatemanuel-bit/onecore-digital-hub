# OneCore Knowledge Base workspace

## Workspaces
- Root Superadmin manages platform articles at `/superadmin-knowledge-base`; the existing Superadmin knowledge tab remains available.
- Organisation administrators manage articles for their active organisation at `/app/knowledge-base`.
- Organisation article queries are scoped by the active membership and PostgreSQL RLS. Drafts and review queues are administrator-only.
- Developer articles use the `developer` audience and are visible to active memberships with the `developer` role. Root Superadmin can author and manage them.
- Public platform articles are published-only and have unauthenticated read endpoints. Platform-internal articles are Root Superadmin-only.

## Categories
The workspace provides Finance, HR, Payroll, Inventory, POS, School, Healthcare, SACCO, Procurement, Property, Hotel, Restaurant, Services, Billing, Payments, Developer, Security, Support and General categories. Category values are stored as normalized keys so new module categories can be added without schema changes.

## Search
- Article search uses the authorized article set.
- Combined search endpoints add repository module and workflow results from the versioned OneCore knowledge index.
- Repository result citations retain source paths and line/commit provenance produced by the indexer.
- Developer repository chunks are returned only when the active membership has the developer role; public users receive only public chunks; Root Superadmin can search internal content.
- Search does not grant access to a source. Article reads and repository retrieval independently enforce their audience filters.

## Article lifecycle
- Authors create drafts or submit for review.
- Submitted articles enter `pending_review`; direct publication is not accepted by the article schema.
- A different administrator must approve or reject the submission. The author cannot approve their own article.
- Rejected articles can be edited and resubmitted.
- Edits and review decisions create immutable JSON snapshots in `knowledge_article_versions`.
- All lifecycle actions are recorded in the audit log.

## Citations, attachments and feedback
- Source references are stored separately from article text and exposed with the article workspace.
- Organisation attachments link to an existing managed file belonging to the same organisation. The API checks the file is not deleted, is not a folder and has a clean malware-scan status before linking it.
- The attachment record stores filename, media type, byte size, SHA-256 and scan status. Actual bytes and download authorization remain owned by the managed-file service.
- Root Superadmin can upload platform documents (PDF, TXT, Markdown, CSV, DOCX, XLSX and PPTX, up to 20 MB) into a separate private object-storage prefix. Uploads fail closed unless the malware scanner and private object storage are configured; clean status, checksum and object reference are recorded.
- Platform attachment downloads require Root Superadmin authorization for internal articles, active developer membership for developer articles, or no login for published public articles. All use short-lived presigned URLs. Tenant files are never exposed as global platform attachments.
- Organisation readers can submit a 1–5 rating, comments and an evidence reference. Evidence should be specific enough for an administrator to reproduce the correction.

## Freshness and indexing
- Workspace status reports whether the repository index is available, its file modification time, whether it is older than 24 hours, published article count and articles not updated in 90 days.
- Repository indexing remains a separate source-generation workflow. A missing index is shown as unavailable; the API does not claim that the knowledge corpus is current when no index artifact exists.

## Database and security
Migration `0137_knowledge_article_lifecycle` adds version, source, attachment metadata, feedback and approval tables. Migration `0138_knowledge_developer_audience` adds the developer audience and matching PostgreSQL RLS policies. Migration `0139_platform_knowledge_attachment_objects` adds private object-storage references for platform attachments. Child tables enable and force RLS. Tenant attachment links are validated against `managed_files` using the current organisation ID. No production migration is run by this PR.
