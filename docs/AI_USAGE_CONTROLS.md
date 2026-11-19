# OneCore AI Usage & Subscription Controls

## Superadmin controls

The manually accessed Superadmin workspace links to **AI Usage Management** at
`/superadmin-ai-usage`. The page is protected by the root-Superadmin-only API,
which independently verifies the privileged account and existing MFA-backed session.

Superadmin can:
- enable or disable AI platform-wide (emergency kill switch);
- set the default monthly token allowance per organisation;
- inspect organisation subscription status, plan, requests and tokens used;
- enable or suspend AI for an individual organisation;
- set a per-organisation monthly token allowance override;
- review why AI is unavailable.

All changes create immutable platform audit events. The UI is not an authorization
boundary; every change and every AI request is checked by the API.

## Enforcement

The shared policy is enforced by the existing OneCore API service. It checks:
1. platform-wide AI availability;
2. active, in-window organisation subscription and active plan;
3. explicit `onecore_ai` or legacy `ai` plan entitlement when present;
4. Superadmin's `onecore_ai_access` tenant override;
5. effective monthly token allowance and recorded monthly usage;
6. existing module entitlement, membership, role, permission and branch checks.

Plan entitlement example:

```json
{
  "onecore_ai": {
    "enabled": true,
    "monthly_tokens": 250000
  }
}
```

If a plan omits the AI key, existing OneCore module entitlements continue to
determine which AI capabilities are eligible. An explicit `enabled: false`
blocks AI. A Superadmin organisation allowance override replaces the plan/default
token allowance, but does not reactivate an expired subscription or override an
explicit plan-level AI exclusion.

The platform configuration read policy exposes only the `onecore_ai_controls`
configuration row. The tenant entitlement read policy exposes only the
`onecore_ai_access` row belonging to the authenticated user's active
organisation membership. Writes remain root-Superadmin-only.

Public visitor AI continues to use its separate two-message visitor quota and
cannot access tenant records. The platform-wide emergency switch applies to
public and authenticated AI requests.

## API

- `GET /api/v1/ai-usage-admin/overview`
- `PUT /api/v1/ai-usage-admin/platform`
- `PUT /api/v1/ai-usage-admin/organizations/{organization_id}`

Provider credentials are not returned or managed by this page; they remain in
the existing Render environment secret configuration.
