# Industry and platform operational workflows

## Specialist workspaces

The authenticated customer workspace exposes school, hospital, pharmacy, laboratory and SACCO workflows through the existing organization-aware API client. Requests include the active bearer token and selected `X-Organization-ID`; the API enforces membership, role and branch permissions.

- **School:** admissions and learner records, classes, attendance, assessments, exam timetables, report-card submission/approval, fee charges/payments/allocation, guardian links, staff profiles, curriculum and competency records.
- **Hospital:** patient registration, triage, encounters, clinical orders, ward/bed management, admissions/transfers/discharge, nursing and doctor orders, billing and insurance claims.
- **Pharmacy:** medicine catalogue, batches, quarantine/recall, prescription validation/dispensing, returns, replenishment and stock reports.
- **Laboratory:** test catalogue, orders, sample collection/custody, result entry/validation/delivery, instrument QC/calibration and critical-result operations.
- **SACCO:** member onboarding and KYC, member balances and transaction ledger, loan products, loan applications, guarantors, collateral, assessment/decisions, disbursement and repayment verification.

The UI forms are guided examples, not pre-filled production records. Replace sample IDs, dates, amounts and references with real tenant records before submitting. Clinical decisions, dispensing, report release, credit approvals and financial postings remain subject to the configured role permissions and approval rules.

## Property, hotel, restaurant and field operations

The `/api/v1/industry/{domain}/{resource_type}` API provides tenant-scoped operational registers for:
- Property: properties, units, tenants, leases, rent invoices, maintenance and inspections.
- Hotel: rooms, guests, reservations, housekeeping and guest folios.
- Restaurant: menu, tables, orders, kitchen tickets, reservations, shifts and waste.
- Other industries: work orders, assets, maintenance, quality inspections, field activities and sites.

Records are stored in the shared tenant-scoped `records` table with a domain-specific record type. Create and update operations require organization management permission. Read operations require organization read permission. Branch-bound records are filtered by the member's branch scope; branch ownership cannot be reassigned after creation. State changes use the `/{id}/transition` endpoint and require an allowed transition plus an audit reason. Every create, update and transition writes an audit event.

These industry registers provide operational recordkeeping and lifecycle controls. They do not independently execute bank/M-Pesa payments, post accounting journals, calculate statutory tax, issue lodging or food-safety certificates, or replace dedicated inventory and procurement transactions. Those integrations must use their approved domain APIs and provider credentials.

## Developer and platform administration

- **Developer workspace:** organization-scoped API key creation/list/revocation/usage and webhook endpoint registration, HTTPS destination validation, signing-secret activation/rotation, delivery history, test events and retries.
- **Customer administration:** tenant member role/branch scope management, invitations, branch configuration, organization domains and organization audit history.
- **Platform administration:** restricted overview, organization/user search and suspension/reactivation, subscriptions, subscription plans and platform audit log. The navigation is only shown to `platform_admin` and `root_superadmin`; backend routes independently enforce platform-admin authorization.

Webhook signing secrets and API key secrets are returned only at creation/rotation and must be stored in a secure secret manager. The sample webhook destination is illustrative; configure a real HTTPS receiver before activation.

## API and deployment

The new industry router is registered in `apps/api/app/main.py`. No new database tables or migrations are required; it reuses the existing `Record` and `AuditEvent` tables. Render's Docker deployment includes the router automatically when the updated branch is deployed.

Run API tests from `apps/api`:

```bash
pytest -q
```

Run frontend checks from the repository root using the scripts declared in `package.json`.

The workspace route test includes `/app/platform-admin`; platform-admin navigation visibility is additionally filtered by the authenticated user's platform role.
