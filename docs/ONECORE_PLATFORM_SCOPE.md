# OneCore Digital Hub — Platform Scope

## Purpose
OneCore Digital Hub is the central company operations, governance and marketing platform for OneCore Solutions Ltd. It is not a customer organization portal and does not host customer-facing operational workspaces for OneCore products.

## What this platform manages
- Public company website, public pages, service and product marketing, SEO, announcements and website media.
- Recruitment: vacancies, applicant intake, candidate review, interviews, hiring decisions and applicant communications.
- Internal staff identity, roles, permissions, MFA, audit logs, security and platform administration.
- Manual client register: OneCore staff record a client after receiving the client's quotation, request or other written engagement information. The record belongs to OneCore's internal CRM and is not an organization login or tenant workspace.
- Quotation and engagement intake, client correspondence, follow-up, approval and status tracking.
- Official OneCore document generation, templates, controlled approvals, authorized CEO/Superadmin signatures and document audit history.
- Product/service catalogue, service descriptions, public links and operational references to independently deployed service repositories.

## What this platform does not host
- No customer organization portal, organization dashboard, customer staff portal, tenant workspace or customer self-service administration in this application.
- No customer operational modules such as school, hospital, SACCO, finance, HR, inventory or ERP workspaces in this application.
- No customer-facing service runtime, product database or independent product deployment is provisioned by the public OneCore marketing website.

Each marketed service is delivered from its own independently deployed repository/application, with its own release lifecycle and service-specific runtime. OneCore's public pages describe and link to those services. Integration contracts may be used where explicitly required, but OneCore's website must not silently become the runtime for those services.

## Client intake workflow
1. A prospective client sends OneCore a quotation request, scope document or written quotation by an approved channel.
2. Authorized OneCore staff manually create or update the client record in the internal client register.
3. Staff attach the received quotation/request and record its source, date, contact, requested service, scope, owner and follow-up status.
4. OneCore prepares and approves its response, quotation, proposal, agreement or other official document using controlled templates.
5. When the engagement is approved, staff record the service repository/application reference and delivery status. This does not create an organization portal account.

Do not invent a quotation, client, contact, approval or signature. Preserve source documents and audit every create, edit, approval, issue and status change.

## Architecture and migration guardrails
- Keep /admin and /superadmin as the private OneCore administration surfaces. Continue enforcing backend permissions and MFA.
- Retire the legacy /app organization workspace route family from OneCore navigation and access. Legacy deep links should return to the public OneCore site rather than render a customer workspace.
- Remove organization-portal navigation and customer-tenant administration from the OneCore UI. Do not delete shared identity, organization, membership, tenant, RLS, billing or API foundations solely because the OneCore portal is retired; independently deployed service repositories may still depend on those contracts.
- Do not redirect customer service applications to OneCore or merge their repositories/deployments into this website.
- Client records for OneCore's sales and engagement process must be represented as internal CRM/client records, not as customer organizations provisioned for portal access.
- Keep public pages discoverable; keep all staff/admin/client records and recruitment administration private and noindex.

## Current implementation boundary
This scope is the product direction. Existing tenant provisioning and organization-backed client records are legacy service infrastructure and must not be presented as the new manual client-register workflow. A dedicated internal CRM client/quotation record model and staff screens must be implemented before claiming the manual quotation workflow is complete.
