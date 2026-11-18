# Website Builder and Digital Presence

Master specification category: **22**

## Source scope
Drag/drop builder; templates; business/industry sites; pages/blog/CMS; custom domains/SSL; SEO/analytics; forms/bookings/payments; multilingual sites; backups/versioning/restore and branding.

## Implementation status
Core white-label website capabilities are implemented inside the existing OneCore API and authenticated organization workspace. They use the existing organization, staff, membership, branch, role, permission, subscription and production-database records. Custom hostnames are aliases to the same frontend deployment and are resolved to a tenant only after domain verification, activation and TLS readiness. A staff hostname such as staff.example.com therefore opens the same OneCore application and authenticates the existing staff account; it does not create a second portal or identity store. Public website data is limited to published pages and approved branding fields. The public response includes the mandatory footer attribution `Powered by OneCore Technologies Ltd`.

A domain becomes usable only after DNS is configured, TXT ownership is verified, the hostname is attached to the existing OneCore Vercel project and TLS provisioning completes. The customer retains ownership and control of domain registration. Add the organisation's public website hostname and staff hostname as separate custom-domain records when both are needed; both resolve through the same frontend and existing API.

The current builder is content-and-branding based. Drag/drop layout editing, blog publishing workflows, booking/payment widgets, multilingual content, analytics, backups/version restore and fully automated Vercel domain/certificate provisioning remain future work; they are not represented as complete.

## Required implementation
- Extend the existing tenant-scoped CustomDomain model and Record storage with website services and versioned API routes.
- Enforce tenant, subscription-module and role authorization at the service layer.
- Validate branding, page slugs, publication state and domain ownership; audit administrative changes.
- Provide a responsive organization workspace and public white-label rendering.
- Add unit, integration, security and end-to-end tests.
- Add monitoring, retention, backup/restore and operational documentation.
- Complete sandbox/UAT and release approval for external dependencies.
