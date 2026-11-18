# OneCore platform administration and privileged roles

All OneCore experiences are served from the canonical domain `https://onecore.co.ke`.
The administrator sign-in is `/admin/login`; the restricted, noindex platform
control workspace is `/admin`. The legacy `/superadmin` route remains available
for compatibility. Neither administrator path is linked from public navigation
or public search. Public services such as `/support`, `/status`, and
`/developers` remain internal paths on the same domain.

## Authentication and authorization

- Administrator sign-in reuses the existing password and MFA challenge flow.
- Privileged API access continues to require the existing verified MFA session.
- The administrator sign-in checks the authenticated platform role before
  offering the Superadmin workspace. The frontend role checks only shape
  navigation; every privileged operation is independently authorized by the backend.
- Root Superadmin is the only role that can assign platform roles.
- Role assignment requires a reason, writes a platform audit event, and
  increments the target account's `auth_version`, invalidating previously
  issued access tokens.
- Root accounts cannot be promoted, demoted, or modified through the general
  role-assignment endpoint; bootstrap remains the controlled root-account path.
- Tenant membership roles remain separate from platform roles.

## Role registry

| Role | Current access status |
|---|---|
| Root Superadmin | Bootstrap-managed; full platform governance |
| Platform Admin | Assignable; existing platform administration APIs |
| Security Admin | Assignable; existing trust/security portal workflows |
| CMS Admin | Assignable; platform notice drafts and two-person publication |
| Recruitment Admin | Assignable; existing careers/recruitment portal workflows |
| Support Admin | Not assignable through this UI; current support RLS policy does not authorize this role |
| Developer/API Admin | Reserved; dedicated global administration APIs are not enabled |
| Maintenance Admin | Reserved; dedicated maintenance APIs are not enabled |
| Incident Commander | Reserved; dedicated incident APIs are not enabled |
| Release Manager | Reserved; dedicated release APIs are not enabled |
| Analytics Admin | Reserved; current database policies do not authorize global analytics access |

Reserved roles remain recognized by the existing MFA policy, but are not
assignable until their backend permission checks and, where applicable,
database row-level security policies support their intended scope. Do not
broaden tenant or platform access to make a dashboard appear functional.

## Database and MFA preservation

This implementation does not add or modify Alembic migrations, database
schemas, production records, MFA challenge logic, recovery-code logic, or
session verification rules. Role changes use the existing account
authentication-version invalidation mechanism.

A notice creator cannot approve their own draft. The workspace hides the publish action for the creator; a different authorized administrator must approve it.

## Role-specific operational workspaces

The same authenticated `/superadmin` workspace presents only the sections allowed to the signed-in platform role:

- Root Superadmin: platform governance, users and role assignments, subscriptions, payment review, plans, notices, audit, security reports and recruitment applications.
- Platform Admin: general platform operations, customer lifecycle, subscriptions, payment review, plans, notices and audit. Confidential security and recruitment case queues are excluded.
- Security Admin: confidential trust/security reports only. The existing workflow enforces the security-specific role when listing and updating cases.
- Recruitment Admin: candidate applications only. The existing workflow enforces the recruitment-specific role and its permitted application status transitions.
- CMS Admin: platform notice drafts and publication. A different authorized CMS administrator must approve a draft; creators cannot publish their own notices.

Support Admin remains reserved because the existing support-ticket row-level security policies grant global ticket access only to Root Superadmin and Platform Admin. Developer/API, maintenance, incident, release and global analytics roles remain reserved until their own backend authorization and database policies exist. No role is granted merely to make a navigation tab visible.
