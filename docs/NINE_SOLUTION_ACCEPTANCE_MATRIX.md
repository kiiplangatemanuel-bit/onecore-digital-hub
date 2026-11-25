# OneCore nine-solution readiness and acceptance matrix

**Status:** Implementation and source review in progress; none of the nine solutions is certified as perfect or accepted for production by this document.  
**Architecture:** One frontend, one FastAPI API, one production data authority, nine integrated solution categories and shared platform services.  
**Safety:** All migration, RLS, concurrency, destructive and provider acceptance tests must use isolated staging PostgreSQL and provider sandboxes.

## Company integration configuration rule

Company-owned provider integrations such as bank APIs, KRA eTIMS and SHA are configured by an authorized Organization Admin in the organization's Integrations workspace. Provider variables are encrypted by the API using AES-256-GCM and a dedicated `INTEGRATION_CREDENTIALS_ENCRYPTION_KEY`. Ciphertext is bound to the organization and provider. The API returns only whether credentials are saved; it never returns the values.

A company may use its solution's built-in workflows before configuring an external provider. An operation that truly requires a provider must remain explicitly `awaiting_configuration` or `not_available`; it must not fake success, mark a payment settled, submit a tax invoice, or claim a health claim was accepted. Missing credentials for one provider must not disable unrelated workflows or another solution category.

Credential capture is not provider integration acceptance. Provider-specific adapters must still consume the tenant's encrypted credentials, authenticate against official sandbox endpoints, validate callbacks, handle timeouts/retries/idempotency and reconcile confirmed results. Production activation requires independent provider certification and approval.

## Nine solution categories

| Solution | Connected business lifecycle | External dependencies and expected waiting behaviour | Minimum staging acceptance |
|---|---|---|---|
| Finance & Accounting | Invoices/receivables/payables → receipts/payments → journals/posting/reversals → bank reconciliation → budgets/FX/statements | Bank API credentials are optional for manual statement import and internal accounting. Bank feed/sync waits for that company's bank variables and bank-approved adapter. eTIMS transmission waits for company tax setup and KRA authorization. | Balanced journals; source-to-GL tie-outs; maker-checker; bank import/matching/duplicate handling; FX and close; tenant/branch isolation. |
| People & Workforce | Employee lifecycle → attendance/leave → payroll calculation/approval → payslips → payment batch → statutory remittance → finance | SHA/NSSF/PAYE/AHL remittance integrations wait for the applicable authority/provider credentials and rules. Payroll calculation and payslip access must remain available without remittance credentials. | Approved statutory rule versions; payroll calculations; maker-checker; PDF payslips; payment batch; remittance pending/confirmed states; payroll-to-GL reconciliation. |
| Inventory & Supply Chain | Supplier → requisition/RFQ → approval/PO → goods receipt → stock/warehouse → invoice matching → AP | Bank payment execution waits for bank credentials/provider acceptance. Manual supplier records, receiving, transfers, counts and valuation remain available. | Stock ledger and valuation; concurrent reservations/transfers; receiving/returns; PO-to-invoice matching; supplier AP and inventory-to-GL tie-out. |
| Sales & Customer Operations | CRM/customer → quote/order → price/stock validation → POS checkout → payment → returns/refunds → finance | M-Pesa/card/bank collection or refunds wait for each merchant's configured provider and confirmed callbacks. Cash/manual modes must remain correctly controlled. eTIMS fiscalization waits for KRA credentials and certified adapter. | Sale/stock/ledger atomicity; price version; shifts/cash controls; payment pending vs confirmed; duplicate callback and refund safety; receipt/tax state. |
| Education Management | Application/admission → student/class → attendance/assessment → fee invoice → collection → statements/reconciliation | Bank/M-Pesa payment collection and eTIMS invoice transmission wait for provider setup. Student, class, academic and fee-account workflows remain available. | Student lifecycle; class/assessment permissions; fee allocation; receipts; reversals; student statement and school fee-to-GL reconciliation. |
| Healthcare Management | Patient → encounter/admission → clinical workflow → pharmacy/lab → billing → payment or SHA claim → reconciliation | SHA claim submission/eligibility/remittance waits for facility onboarding, official SHA/DHA API specification and company credentials. Clinical and cash/private billing workflows remain separate and available under clinical controls. | Patient/clinical privacy; encounter and admission concurrency; pharmacy/lab result controls; billing; SHA pending/accepted/rejected states; claims-to-GL reconciliation. |
| Hospitality & Property | Booking/lease → allocation → guest/tenant services → folio/rent charges → invoice → payment → finance | Bank/M-Pesa collection and eTIMS fiscalization wait for company provider credentials. Reservations, housekeeping, tenancy, maintenance and invoicing remain available. | Hotel reservation/check-in/folio/checkout; restaurant order/kitchen/stock; property lease/rent/arrears/maintenance; settlement and accounting tie-outs. |
| Financial Institutions | Member/KYC → savings/shares → credit assessment → approval → disbursement → repayment → dividends → ledger | Bank/M-Pesa disbursement and collections wait for approved provider setup. Member, KYC, savings and loan workflows must not treat a manually entered reference as settled funds. | KYC privacy; concurrent savings/withdrawals; loan schedule/accrual; maker-checker; verified payment callbacks; member statement and subledger-to-GL reconciliation. |
| Platform & Intelligence | Identity/permissions → subscriptions/entitlements → integrations → workflows/approvals → documents/notifications → AI/developer APIs → audit/reporting | Shared AI/email/SMS/WhatsApp provider availability is governed centrally; organization templates and branding remain tenant-scoped. Company-owned bank/eTIMS/SHA credentials are isolated by tenant. | Two-tenant and branch isolation; permission/entitlement matrix; workflow quorum/replay; document access; notification receipts/retries; AI approval/recovery; webhook signature/replay; audit and reporting scope. |

## Integration readiness states

1. `not_assigned` — platform administrator has not assigned the provider to the organization.
2. `awaiting_configuration` — assigned, but the company has not supplied required variables.
3. `configured_unverified` — encrypted variables saved; no connectivity claim.
4. `sandbox_verified` — provider-specific sandbox authentication and workflow evidence passed.
5. `production_requested` — organization requested production enablement.
6. `production_approved` — provider certification and independent platform approval passed.
7. `active` — live calls enabled for the approved scope.
8. `suspended/failed` — disabled or unhealthy; dependent actions fail safely and expose a clear reason.

The existing integration registry already separates assignment, configuration, reviewed sandbox evidence and production approval. The current evidence-recording endpoint is a human-reviewed evidence record and explicitly does not perform a provider probe. Do not treat that endpoint alone as sandbox verification.

## Release gates for each solution

A solution is accepted only when all applicable evidence exists for:
- Complete user lifecycle through the UI and authenticated API.
- Organization and branch isolation, including guessed-ID and export/file/job negative tests.
- Role permissions, entitlements, maker-checker, audit and immutable financial evidence.
- PostgreSQL concurrency, idempotency, duplicate/replay protection and failure recovery.
- Cross-solution event integration and source-to-ledger reconciliation.
- Provider sandbox evidence for each external operation; no provider-dependent workflow is marked live without it.
- Automated backend, frontend, API integration and browser E2E tests on the exact commit.
- Backup/restore and migration verification in isolated PostgreSQL.
- Named business-owner UAT and a controlled release decision.

## Current limitations recorded during source review

- The nine-category catalogue and legacy capability grouping exist, but catalogue presence does not establish complete operational acceptance.
- The integration registry previously accepted only safe metadata and opaque secret references. Tenant-encrypted credential capture is being added in migration `0159_org_integration_credentials_ciphertext`; the API service key must be configured before companies can save credentials.
- Captured credentials are not yet proof that every provider adapter consumes them. eTIMS, SHA and bank provider-specific authentication, transaction/callback, reconciliation and production certification remain provider-dependent work.
- Existing release QA documentation records many industry foundations with named E2E/UAT gaps. SACCO and eTIMS acceptance documents explicitly remain open.
- No production migration, live provider call, production data mutation or deployment is authorized by this matrix.
