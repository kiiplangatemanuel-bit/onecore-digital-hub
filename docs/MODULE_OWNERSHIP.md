# OneCore module ownership and readiness

A module is considered functional only when its frontend action calls a verified backend API, the API performs real authorized database operations, and tests cover success, validation, failure and tenant boundaries.

| Domain | Frontend area | Backend responsibility | Minimum verification |
|---|---|---|---|
| Identity and organizations | Login, registration, organization settings | Authentication, sessions, membership and roles | MFA, session expiry, role and tenant tests |
| Billing and subscriptions | Customer workspace | Plans, entitlements, subscription lifecycle | Real subscription records and authorization |
| Invoices and payments | Billing workspace | Invoice lifecycle, payment intents and reconciliation | Idempotency and payment-state tests |
| Finance and accounting | Finance workspace | Ledger, journals, currencies and reconciliation | Balanced postings and FX tests |
| HR and payroll | People workspace | Employee records, payroll and statutory workflows | Payroll calculations, approvals and remittances |
| CRM | CRM workspace | Contacts, accounts, activities and pipelines | CRUD and tenant-scoping tests |
| Inventory and POS | Operations workspace | Products, stock movements, sales and tills | Stock integrity and transaction tests |
| Procurement | Operations workspace | Suppliers, purchase orders and approvals | Approval and receiving tests |
| Files and documents | Files workspace | Metadata, storage authorization and retention | Private-file access tests |
| Reports and analytics | Reports workspace | Authorized aggregates and exports | Tenant-safe query and export tests |
| Developer credentials | Developers area | API-key issuance, hashing, rotation and revocation | Scope, expiry and secret-display tests |
| Customer administration | Organization settings | Users, memberships, roles and invitations | Permission and audit tests |
| Superadmin | Private route group | Platform-wide privileged operations | MFA, server-side authorization and immutable audit trail |

## Current readiness rule

The table defines ownership and acceptance tests; it does not claim that all these backend capabilities already exist. Track each endpoint as `verified`, `in progress`, or `not available` based on backend evidence. Never show sample values as live business data.
