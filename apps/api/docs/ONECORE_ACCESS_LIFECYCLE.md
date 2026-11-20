# OneCore authorization lifecycle: Superadmin → Organization Admin → Employee

## Authority boundaries

### Superadmin / platform operations
- The platform module catalogue is managed through the platform administration API.
- Creating a module starts it in draft. Publication follows the existing publication request and separate approver workflow; the requester cannot approve their own request. Direct publication is reserved for Root Superadmin.
- Tenant module/product entitlements are assigned through the platform tenant-entitlements API by a user with `tenant_entitlements.manage`. Reads require `tenant_entitlements.read`.
- Disabled/unpublished platform modules and parent products cannot be granted as active tenant entitlements. Entitlement changes are audited.
- Platform roles and platform permissions are separate from organization membership roles. Existing MFA requirements for privileged platform roles remain in force.

### Organization Admin
- The organization admin may activate only modules included in the organization's active entitlement.
- Activation sets are validated against declared shared-module dependencies. Dependencies are not silently enabled.
- The organization admin can invite employees, assign supported non-admin roles, assign active branches, deactivate/reactivate employee memberships, replace organization role permission matrices and set/remove individual permission overrides with reasons.
- The role matrix and overrides are organization-scoped. Explicit member deny overrides a role grant; explicit role matrix values override least-privilege role defaults.
- Organization Admin cannot appoint another Organization Admin or modify a peer administrator's membership. Organization Admin appointment remains a platform-controlled provisioning operation.
- The final active organization administrator cannot be removed by an organization admin. An administrator cannot remove their own administrator access.

### Employee
- Effective access is the intersection of platform availability, organization entitlement, organization activation, membership active state, role permissions, member overrides and verified branch scope.
- An explicit deny wins over a role grant. A user permission cannot bypass an inactive module, missing entitlement, inactive membership or branch restriction.
- Backend API authorization is authoritative. Hiding a module in the frontend is not a security boundary.
- AI read-only module tools inherit the same tenant, branch, entitlement and effective read-permission checks. Sensitive actions remain subject to separate approval workflows.

## Lifecycle endpoints

| Layer | Existing API surface |
|---|---|
| Superadmin catalogue | `/api/v1/admin/platform/modules` and module publication workflow |
| Superadmin tenant entitlements | `/api/v1/admin/platform/organizations/{organization_id}/entitlements` |
| Organization module activation | `/api/v1/workspace/modules` |
| Organization grouped catalogue | `/api/v1/workspace/modules/catalog` |
| Organization role matrix | `/api/v1/workspace/permissions/roles` |
| Individual member overrides | `/api/v1/workspace/permissions/memberships/{membership_id}/overrides` |
| Staff invitations and acceptance | `/api/v1/invitations` and `/api/v1/invitations/accept` |
| Membership list and changes | `/api/v1/members` and `/api/v1/members/{membership_id}` |

## Verification and release gates

Automated regression tests cover:
- Platform role and publication authorization, including separate publication approval.
- Organization role-matrix and member-override precedence.
- Denial of employee-to-organization-admin promotion by an organization admin.
- Protection of peer and self administrator memberships.
- Membership dependency requirements on organization permission endpoints.
- Tenant-scoped route registration and platform entitlement route surfaces.
- Existing PostgreSQL forced-RLS policies for organization role permissions and member overrides.

Before production:
1. Obtain green backend and frontend CI with PostgreSQL RLS tests.
2. Exercise the platform module publication and tenant entitlement flows in staging using separate requester/approver identities.
3. Exercise organization activation, dependency rejection and entitlement revocation.
4. Invite an employee, accept the invitation, assign role and branch scope, verify allowed and denied API calls, apply an explicit deny and allow override, then remove an override.
5. Verify employee deactivation and reactivation invalidate effective access immediately.
6. Run two-organization and two-branch cross-access tests under the production-equivalent non-owner, non-BYPASSRLS runtime role.
7. Verify audit events, MFA, session revocation and branch isolation.
8. Complete staging acceptance and recovery rehearsal before controlled production promotion.

This document describes the existing implementation plus the security regression fix in this increment. It does not assert that the current CI run passed or that the workflow has been deployed to production.
