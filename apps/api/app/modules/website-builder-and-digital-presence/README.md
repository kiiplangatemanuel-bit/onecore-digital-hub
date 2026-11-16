# Website Builder and Digital Presence

Master specification category: **22**

## Source scope
Drag/drop builder; templates; business/industry sites; pages/blog/CMS; custom domains/SSL; SEO/analytics; forms/bookings/payments; multilingual sites; backups/versioning/restore and branding.

## Implementation status
Core white-label website MVP is implemented in the OneCore API and authenticated organization workspace. It includes tenant-scoped branding/SEO settings, public published pages, page management, custom-domain registration, DNS TXT ownership verification, audit events and module/role enforcement.

A domain becomes usable publicly only after its DNS records are configured, ownership is verified, the hostname is attached to the OneCore Vercel project and TLS provisioning completes. The customer retains ownership and control of the domain registration.

The current builder is content-and-branding based. Drag/drop layout editing, blog publishing workflows, booking/payment widgets, multilingual content, analytics, backups/version restore and fully automated Vercel domain/certificate provisioning remain future work; they are not represented as complete.

## Required implementation
- Extend the existing tenant-scoped CustomDomain model and Record storage with website services and versioned API routes.
- Enforce tenant, subscription-module and role authorization at the service layer.
- Validate branding, page slugs, publication state and domain ownership; audit administrative changes.
- Provide a responsive organization workspace and public white-label rendering.
- Add unit, integration, security and end-to-end tests.
- Add monitoring, retention, backup/restore and operational documentation.
- Complete sandbox/UAT and release approval for external dependencies.
