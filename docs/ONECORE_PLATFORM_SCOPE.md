# OneCore Digital Hub — Platform Scope

## Purpose
OneCore Digital Hub is the central internal company-management, governance and public-marketing platform for OneCore Solutions Ltd. It is not a customer organization portal and does not host customer-facing operational workspaces for OneCore products.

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

## Current implementation boundary
This document defines the intended product and delivery model. The legacy organization-backed provisioning APIs and Product & Client Centre are not, by themselves, a completed internal client/quotation workflow. The OneCore application still needs a dedicated internal CRM/quotation record model and staff screens, plus product-repository/deployment tracking that does not create customer portal accounts. Do not claim the manual quotation-to-custom-deployment workflow is complete until those features and their permission/audit tests are implemented.
