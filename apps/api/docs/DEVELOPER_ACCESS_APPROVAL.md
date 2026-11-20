# Developer API access approval

Developer identity verification and API authorization are separate controls. A successful developer sign-in establishes an authenticated session only; it does not grant the Developer module or API credentials.

## Organization workflow
1. An active organization owner, organization administrator or developer signs in and selects the organization context.
2. The requester submits a business justification, requested least-privilege scopes and target environment. New requests are sandbox-only by default.
3. The request is visible to the organization in Customer Administration and on Developer sign-in. Organization membership and the authenticated session are preserved while approval is pending.
4. One pending request per organization is enforced by a partial unique database index. Request creation is tenant-bound and audited.

## Platform review
- Root Superadmin or a platform user with the Developer/API administration role and `developers.manage` can approve, reject, suspend or revoke.
- Every decision requires a reason and is audited.
- Approval creates or updates the organization's `developer` tenant entitlement with a bounded expiry and source `manual`.
- Rejection does not disable an independently granted entitlement. Suspension and revocation disable the developer entitlement.
- The migration adds an RLS policy limited to the `developer` entitlement key and the Root Superadmin / Developer API Admin roles; it does not disable or bypass RLS.

## Enforcement
- Existing developer routes continue to require an active organization membership and the active `developer` module entitlement.
- Existing API-key issuance and scoped resource handlers continue to enforce their own organization, branch, module and permission checks.
- Approval does not issue API keys, elevate membership roles, grant write scopes, or bypass existing subscription/product lifecycle gates.
- Expiry is evaluated by the existing tenant entitlement resolver. The request history remains available for audit and later re-application.

## Migration and verification
Migration `0100_developer_access_approval` descends from the consolidated `0099_merge_current_feature_heads` revision. It creates the request history table, pending-request uniqueness, tenant RLS policies and the narrowly scoped developer-entitlement administration policy.

Automated tests cover approval, rejection preserving an existing contract entitlement, invalid state transitions and route registration. Apply and verify the migration in staging first; do not manually edit production rows or apply this migration directly to production without the normal release and backup checks.
