# Workspace access and navigation

## Purpose

OneCore is a modular monolith. The 75 master-specification categories describe
functional capabilities; they are not separately deployed applications or
microservices. The workspace is one application and the module navigation is a
view of the current user's effective access.

## Effective-access API

`GET /api/v1/workspace/access` requires an authenticated user and a verified
active organization membership (`X-Organization-ID`). It returns:

- organization and membership identity;
- membership role and platform role;
- active subscription status and plan code;
- the effective module-key allow-list;
- allowed branch scope and the active branches visible to that membership;
- the generic actions granted by the existing role permission matrix.

The effective module list is the intersection of the active plan's explicit
`entitlements.modules` (or `entitlements.module_keys`) allow-list and the
membership role's module grants. A list of module keys, a boolean map, or
`"*"` is accepted. Missing or malformed module entitlements fail closed.
Organization/branch administrators retain access to customer administration;
support remains available as a platform-wide support route. Platform
administrators additionally receive the platform administration navigation
entry.

A subscription must be active or trialing, have a non-expired end date, and
reference an active plan. Pending-payment and past-due subscriptions do not
grant business modules.

## Frontend behavior

The workspace module cards are built from the backend effective-access result,
not the old static allow-all filter. Direct navigation to `/app/:module` also
checks the same endpoint and displays an access-denied state when the module is
not granted or access cannot be verified.

The browser is not an authorization boundary. Every business API must enforce
the same module entitlement and action policy server-side. The current
increment establishes the shared resolver and UI guard; it does **not** claim
that all existing business endpoints have been converted to module-level
entitlement dependencies, nor does it yet provide an administrator UI for
per-user permission overrides.

## Next implementation gates

1. Apply the reusable entitlement check to every tenant business API route,
   including direct API calls, background jobs and cross-module operations.
2. Replace static role-to-module defaults with administrator-managed role
   permissions and scoped user overrides, preserving least privilege.
3. Add a branch context selector only after the selected branch is enforced by
   every relevant API query and write path. Merely storing a selected branch
   in the browser is not sufficient.
4. Provide guided subscription-plan entitlement editing and validation.
5. Test two organizations, multiple branches, admin/manager/approver/ordinary
   users, denied direct API calls, subscription expiry and plan changes.
6. Verify the complete 75-category register against working frontend/backend
   workflows and UAT evidence before describing the platform as complete.

## Architecture constraints

- Keep the modular-monolith deployment model.
- Keep one shared identity, tenant and authorization foundation.
- Keep tenant isolation and PostgreSQL RLS as defense in depth.
- Do not treat hidden navigation as a substitute for backend authorization.
- Do not expose a module as production-ready from catalogue metadata alone.
