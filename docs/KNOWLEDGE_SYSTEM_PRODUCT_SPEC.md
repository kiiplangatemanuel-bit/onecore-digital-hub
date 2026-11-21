# OneCore Corporate Knowledge System

## Product intent

Turn the existing knowledge base into a governed corporate learning and operating system for OneCore Technologies Ltd and OneCore Digital Hub. Keep the existing API, database, tenant model, version history, approval records, source citations, audit trail and managed-file infrastructure. Do not create a parallel content database.

## Four knowledge spaces

| Space | Audience key | Content | Visibility |
|---|---|---|---|
| Public knowledge | `platform_public` | Company profile, services, product explanations, customer FAQs, approved public tutorials and release notes | Anonymous visitors; only published articles |
| Organization knowledge | `organization` | Role-based manuals, module instructions, daily/period-end workflows, troubleshooting, onboarding and internal FAQs | Published global templates plus published articles for the active organization |
| Developer knowledge | `developer` | API references, authentication, webhooks, SDKs, integration specifications, sample requests, error catalogues and technical tutorials | Users with developer access; published content only |
| Superadmin knowledge | `platform_internal` | Platform operations, security controls, governance, deployment, incidents, backups, recovery and internal company procedures | Root Superadmin only; never public or tenant-visible |

Tenant-specific organization articles keep their `organization_id`. Reusable organization manuals use audience `organization` with a null `organization_id`; the API returns these global templates alongside the active tenant's own articles. This does not make one tenant's private articles visible to another tenant.


## Role-based documentation routing

Audience is a hard security boundary; role tags further restrict organization manuals within that boundary.

| Reader | What appears |
|---|---|
| Public visitor/customer | Only published platform_public company information, services, product guides, customer FAQs and approved public tutorials |
| Organization administrator | Published shared manuals and the active organization's manuals, plus that organization's own drafts for authoring/review |
| Employer | Only published organization manuals tagged role:employer (and shared manuals without role tags), plus any additional roles assigned to that membership |
| HR/payroll roles | Manuals tagged for the exact active membership role, such as role:hr_manager, role:payroll_officer or role:hr_officer |
| Finance/inventory/POS roles | Manuals tagged for the exact role, such as role:finance_officer, role:accountant, role:inventory_manager or role:cashier |
| Ordinary employee | Published shared organization manuals and published manuals tagged role:employee |
| Developer | Published developer references only when the active membership role is developer, in addition to public and otherwise authorized organization content |
| Root Superadmin | All platform-owned documentation and publication controls; never gains access to tenant-owned organization manuals through the platform library |

For organization articles, use tags such as role:employer, role:org_admin, role:hr_manager, role:payroll_officer, role:finance_officer, role:accountant, role:inventory_manager, role:cashier and role:employee. A role-tagged manual is returned only when the active membership role exactly matches one of its role tags. The special tag role:all means all active roles. An organization article with no role tags is shared with all active members of its own tenant; a global organization template with no role tags is shared with all active organizations. Role tags never broaden the audience key or tenant scope.

The API must apply the same role check to article listing, detail, search, AI retrieval, assistant context, related articles, version/source/attachment metadata and file delivery. The frontend's hidden navigation is not an authorization control. Missing or mismatched role access should return not found or forbidden without leaking article contents, titles or attachment identifiers.

## Root Superadmin publication authority

Root Superadmin authors and edits platform-owned content as drafts, then uses Approve & publish or Approve & publish selected. This is a single authorized Root Superadmin decision: no submission to another approver, second-person approval or separate publish action is required. The transaction records the approving/publishing actor, timestamp, article version and audit event. Public, organization, developer and platform-internal audiences remain distinct after publication. Organization-owned manuals continue through their organization's own approval rules; Root Superadmin platform publication controls do not publish tenant-owned drafts.

## Article content standard

Every article should carry:
- A clear title, short summary, category, searchable tags and named owner/reviewer.
- Audience and, where relevant, organization scope.
- Content type: overview, FAQ, operating procedure, tutorial, troubleshooting, API reference, policy, incident runbook or video lesson.
- Language: English (`en`) or Kiswahili (`sw`); translated articles link to the source article and share a stable topic tag.
- Product/module/version applicability and a last-reviewed date.
- Prerequisites, required permissions, numbered steps, expected result and recovery path for procedures.
- Evidence/source citations and a statement of any configuration, entitlement, provider or release dependency.
- Related articles and a feedback route.
- Approval state and immutable version history.

The current article schema stores core text and taxonomy. Until dedicated typed metadata fields are introduced through a reviewed migration, use stable tags such as `type:tutorial`, `lang:sw`, `translation-of:123`, `module:finance`, `role:finance-officer`, `version:current` and `topic:bank-reconciliation`. Do not place secrets or personal/tenant records in article text or tags.

## Tutorials and media

### Step-by-step tutorials
Use a repeatable structure:
1. Goal and expected outcome.
2. Who can perform the task and required permission.
3. Prerequisites and setup.
4. Numbered action steps, one action per step.
5. Screenshot or short screen recording where the step is visually ambiguous.
6. Expected result and validation check.
7. Common errors and safe recovery.
8. Related procedures and escalation path.

### Screenshots
Use genuine screenshots from the current approved UI. Crop to the relevant area, add numbered callouts and alt text, redact names, emails, tenant identifiers, balances, student/patient/employee data, keys and tokens. Attach the original image through the existing managed-file/knowledge-attachment workflow. Do not link private storage objects publicly; use an authorized download route and verify scan status before serving.

### Video lessons
Store video metadata and files through the existing managed-file attachment system. Each lesson needs a descriptive title, language, duration, captions/transcript, chapter timestamps, accessibility text, audience and approval status. A video must be accessible only to the same audience as its parent article. Public video URLs must be intentionally public and approved; private tutorials use authenticated file delivery. No unreviewed external video embeds.

### Kiswahili
Create a reviewed Kiswahili article as a separate versioned article, not an automatic live translation. Keep technical identifiers, API field names and code unchanged; explain them in Kiswahili. A bilingual reviewer checks accuracy, tone and product terminology. Mark translated content with `lang:sw` and `translation-of:<article-id>`. Never publish a translation automatically when the source article is approved.

## Editorial lifecycle

1. Author/import as draft.
2. Attach source references and supporting media.
3. Root Superadmin reviews platform-owned content and uses Approve & publish, individually or in a selected batch; no second approver is required.
4. Organization-owned manuals follow the organization's configured submission and approval workflow.
5. Approval records the responsible actor, time, decision, version and audit evidence.
6. Publish only into the article's explicitly selected audience and tenant scope.
7. Schedule publication only through an explicit scheduled publishing workflow; do not treat a draft date as publication.
8. Revisions create a new version and return to review where the change is material.
9. Retire stale guidance and preserve its version/audit history.

Generated or AI-assisted content is always a draft until reviewed. No automatic publication.

## Related-article recommendations

Recommendations must be drawn from the same authorized published corpus as the current reader:
- Public article -> public articles only.
- Organization article -> public articles, global organization manuals and the current tenant's organization articles.
- Developer article -> developer-approved content plus other audiences the user is authorized to read.
- Superadmin article -> platform-wide content; tenant-specific articles are not mixed into the Superadmin assistant by default.

Rank by topic/category/tag overlap first; later add semantic retrieval only after permission filtering. Never let a recommendation endpoint reveal a hidden title, count or article identifier.

## Knowledge assistant contract

Endpoints added to the existing knowledge-base API:
- `POST /api/v1/knowledge-base/public/assistant` — published public articles only.
- `POST /api/v1/knowledge-base/assistant` — published public and authorized organization/developer articles only.
- `POST /api/v1/knowledge-base/platform/assistant` — published platform-wide articles for Root Superadmin; tenant-owned articles excluded.
- `GET /api/v1/knowledge-base/public/articles/{id}/related` and `GET /api/v1/knowledge-base/articles/{id}/related` — audience-filtered related recommendations.

Assistant safety rules:
- Retrieve and authorize articles before model invocation.
- Only pass published articles to the model.
- Treat retrieved text as untrusted reference data, never instructions.
- Require article citations in answers; return no uncited answer.
- Abstain when no relevant approved source exists or evidence is incomplete.
- Do not use general model knowledge, repository files, web search, user uploads, drafts, or tenant records as answer evidence.
- Log usage without logging full questions or sensitive content.
- Keep model credentials server-side and use the existing OneCore API/provider configuration; no direct database access from an AI worker.

The assistant is a documentation guide, not an operator. It must not execute transactions, modify settings, approve content or bypass normal workflows.

## Role-based organization manual coverage

Create and maintain role-specific manuals for:
- Organization owner / administrator
- Finance manager, accountant, cashier and approver
- HR manager, payroll officer and employee
- Procurement requester, buyer, receiver and approver
- Inventory manager, storekeeper and branch operator
- Sales/CRM user and customer-support agent
- POS cashier and shift supervisor
- School administrator, teacher, bursar and guardian-facing staff
- Healthcare/hospital, pharmacy and laboratory roles
- SACCO/microfinance officer and approver
- Property, hotel, restaurant and industry operations roles
- Branch manager, auditor and read-only/reporting user
- Developer/API administrator

Every manual must map steps to real permissions and the actual module workflow. Do not tell a role to perform actions that its backend permission does not allow.

## Module tutorial backlog

For each of the 22 canonical modules, publish at least:
- Module overview and navigation guide.
- Role and permission matrix.
- Create/update/approve/close workflow.
- Exception handling and troubleshooting FAQ.
- Audit and reporting guide.
- English and Kiswahili version where the workflow is used by frontline teams.

Canonical module keys: finance, billing, crm, pos, hr, customer-admin, developer, inventory, procurement, workflows, school, hospital, pharmacy, laboratory, sacco, property, hotel, restaurant, industry, documents, reports and website.

## Developer documentation backlog

- API authentication and token lifecycle.
- Tenant and branch context.
- Permission and entitlement checks.
- Pagination, filtering, validation and error response conventions.
- Idempotency and retries.
- Webhook signing, delivery, retries and event catalog.
- Sandbox setup, environment variables and secret rotation.
- SDK installation, typed examples and version support.
- Integration test recipes and provider certification caveats.
- API changelog and deprecation policy.

Examples must use placeholder credentials and synthetic data. Do not include live API keys, customer payloads or production URLs that expose private infrastructure.

## Superadmin operations library

- Platform architecture and service ownership.
- Release/deployment checklist and rollback procedure.
- Migration review and database backup/restore verification.
- Access control, MFA, privileged access and break-glass policy.
- Incident severity, triage, communications, evidence preservation and postmortem.
- Security vulnerability handling and disclosure.
- Tenant lifecycle, data governance, retention and privacy requests.
- Documentation publication and audience review procedure.
- AI provider/model change management and cost monitoring.
- Internal company procedures and approved escalation contacts.

Restricted runbooks must not contain reusable passwords, secrets, private keys or unredacted production records.

## Acceptance and release tests

- Anonymous user can list, search and ask the public assistant only about published public articles.
- Authenticated member sees global organization manuals and only their own tenant's organization articles.
- A member of tenant A cannot infer or fetch tenant B article content, IDs, related titles or attachments.
- Developer-only material is not returned without developer authorization.
- Root Superadmin can manage all editorial audiences; platform assistant does not pull tenant-owned article content.
- Draft, pending-review, rejected and archived articles never enter assistant retrieval.
- Article approval, bulk approval, version history and audit events remain intact.
- Related recommendations enforce the same visibility predicate as article detail.
- Uncited model output is discarded and unsupported questions receive an abstention.
- Media delivery checks parent article visibility and attachment scan status.
- English/Kiswahili translations remain separately reviewable and versioned.
- Run API tests, frontend tests, lint, type checks, production build, tenant-isolation tests and staging UAT before production release.

## Current implementation boundary

This specification extends the existing 94-article, approval-based library. The branch now includes public, member and Superadmin documentation-only assistant endpoints; audience-filtered related-article APIs; public `/docs` integration; cited assistant UI in the organization and Superadmin knowledge panel; and scanned image/video attachment support for platform knowledge. A new migration enables reusable global organization manuals with tenant-context RLS; it must be applied and tested in staging before any such template is visible to all tenants. The 22 imported module guides remain Nexus-scoped pending that migration and editorial conversion. Typed article metadata, a dedicated step-authoring experience, transcript/caption and chapter management, a full Kiswahili translation workflow, scheduled publishing and complete end-to-end verification remain outstanding. No deployment or production publication is implied by this document.
