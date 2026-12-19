# OneCore Digital Hub — Platform Scope

## Purpose
OneCore Digital Hub is the central internal company-management, governance and public-marketing platform for OneCore Solutions Ltd. It is not a customer organization portal and does not host customer-facing operational workspaces for OneCore products.

## Governance and authority separation
- Root Superadmin retains platform-wide control: identity and role governance, security policy, infrastructure/integration controls and emergency platform authority.
- The assignable CEO role manages executive operations: company profile and public content, recruitment, internal clients and quotations, product delivery oversight, audit visibility and authorized official documents/signatures.
- CEO access does not include platform security administration or role-governance privileges. Root Superadmin assigns the CEO role and retains the ability to review/revoke it. CEO sessions require MFA.
- Other staff receive only the responsibilities and permissions assigned to their platform role; all privileged actions remain auditable.

## What this platform manages
- Public company website and pages, service/product marketing, SEO, announcements, media and public content publishing.
- Recruitment: create and publish vacancies, receive applications, review candidates, manage interviews and hiring decisions, and communicate with applicants.
- OneCore staff administration: staff records, invitations, account lifecycle, role assignment, responsibilities, permissions, MFA, audit logs and internal security.
- Manual client and quotation-request register: authorized OneCore staff record clients after receiving their quotation request, scope or other written engagement information. These are internal company records, not customer logins or tenant workspaces.
- Quotation and engagement intake, client correspondence, follow-up, approval and status tracking.
- Official OneCore document generation, templates, controlled approvals, authorized CEO/Superadmin signatures and document audit history.
- Product/service catalogue, reusable product starter-code/repository references, service descriptions, public links, deployment records and delivery status for independently deployed client solutions.

## What this platform does not host
- No customer organization portal, organization dashboard, customer staff portal, tenant workspace or customer self-service administration in this application.
- No customer operational modules such as school, hospital, SACCO, finance, HR, inventory or ERP workspaces in this application.
- No customer-facing service runtime or customer-specific product database is hosted by the OneCore public marketing website.
- No client deployment is silently created inside the OneCore website's own runtime.

## Product delivery and deployment model
OneCore maintains ready-made, reusable frontend and backend codebases for each product/service in separate repositories. A client quotation is the source of the requested scope; it is not an instruction to create a customer portal inside OneCore.

1. A prospective client sends a quotation request, requirements, scope document or other written request through an approved channel.
2. Authorized OneCore staff manually register the client and attach/reference the original request and quotation. They record the requested product, agreed scope, constraints, timeline, commercial status and responsible staff.
3. OneCore prepares, reviews and approves the quotation/proposal/agreement and any other required official documents.
4. Once the engagement is approved, developers select the relevant product's ready-made frontend and backend repositories as the starting point.
5. Developers configure and customize those codebases to match the approved client quotation: features, branding, workflows, integrations, data model, access controls and deployment settings as applicable.
6. Developers test the customized frontend and backend, validate security and acceptance criteria, and deploy the solution to the agreed client environment using its own independent deployment lifecycle.
7. OneCore records repository references, release/deployment URLs, environment ownership, version, delivery milestones, handover and support status in its internal records. Secrets and credentials must remain in approved secret stores, not ordinary client notes.

Each product/service therefore remains independently buildable and deployable. Client-specific deployments are derived from the appropriate product codebase and are not hosted as customer workspaces in OneCore Digital Hub. OneCore's public pages describe and link to those products/services.

Do not invent a client, quotation, scope, approval, deployment, signature or delivery status. Preserve source documents and audit every create, edit, approval, issue, deployment and status change.

## Architecture and migration guardrails
- Keep /admin and /superadmin as the private OneCore administration surfaces. They manage internal company operations, website content, recruitment, staff access, client/quotation records, documents and product delivery tracking.
- Retire the legacy /app organization workspace route family from OneCore navigation and access. Legacy deep links should return to the public OneCore site rather than render a customer workspace.
- Remove organization-portal navigation and customer-tenant administration from the OneCore UI. Do not delete shared identity, organization, membership, tenant, RLS, billing or API foundations solely because the OneCore portal is retired; independently deployed product repositories may still depend on those contracts.
- Do not redirect customer service applications to OneCore or merge their repositories/deployments into this website.
- Client records for OneCore's sales and delivery process must be internal CRM/engagement records, not customer organizations provisioned for portal access.
- Keep public pages discoverable; keep staff, applicants' private data, client records, quotations, deployment metadata and recruitment administration private and noindex.
- Keep deployment credentials and environment secrets out of the OneCore client register and audit payloads.

## Implementation boundary and release checks
The OneCore administration surface includes a company-owned client register, product catalogue with separate frontend/backend repository references, quotation intake and delivery tracking. Workflow records are private, use dedicated internal-client permissions, and are audited. Client correspondence and follow-up are recorded as append-only activity entries. A delivery must reference an active client, an accepted quotation and an active catalogue product; its approved scope, client, quotation, product and frontend/backend repository snapshots cannot be edited after creation. Scope changes require a revised quotation and a new delivery record. Release transitions require a named OneCore developer, version, environment and test/acceptance evidence, and deployed records require the independent deployment URL. Secrets are rejected from workflow payloads.

Root Superadmin can assign a dedicated MFA-protected Client Delivery Manager role to staff who manage the internal client register, quotations, product catalogue and developer assignments. This role has no access to platform security, role governance, recruitment or legal-document administration.

Assigned product developers have a dedicated MFA-protected staff workspace that lists only deliveries assigned to their account. They may update implementation progress and release evidence, but cannot browse the client register or quotations, change approved scope or assignments, or approve deployment/handover.

The public website CMS remains the publishing surface for company pages and vacancy content. Recruitment administration is a separate restricted staff surface for private vacancy drafts, editing, publishing, closing/reopening and private application review. Database row-level security explicitly authorizes Root Superadmin, CEO and recruitment staff to create and manage the appropriate draft and published records. Recruitment staff may update interview metadata and outcomes but must not alter applicant-submitted information. Staff account invitations, role assignment, MFA and audit remain in platform identity/security administration. CEO and Root Superadmin can author, approve and publish official documents; only Root Superadmin can upload or replace the authorised CEO signature. Legal documents cannot be published before approval. CI and production deployment must be verified independently before the overall workflow is declared production-ready.
