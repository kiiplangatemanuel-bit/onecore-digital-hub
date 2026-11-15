# Healthcare Accounting and Inpatient Lifecycle Acceptance Evidence

Status: automated CI passed on feature commit `8d54b327191260348ef1ca4352201143b342acce`; customer UAT and production-like acceptance remain outstanding.
Branch: `feat/onecore-workflow-security-delivery`
Pull request: #25

## Implemented controls

| Area | Implementation | Evidence / verification |
|---|---|---|
| Hospital invoices | Posts receivables debit and clinical revenue credit to the shared general ledger | `post_healthcare_general_ledger`; automated accounting test |
| Patient payments | Posts cash-clearing debit and receivables credit for supported manually recorded tenders; M-Pesa is blocked unless linked to provider-confirmed settlement evidence | Healthcare invoice payment route, fail-closed M-Pesa guard and regression test |
| Insurance settlements | Posts settlement cash clearing against receivables | Hospital claim settlement flow |
| Pharmacy dispensing | Posts patient receivable, pharmacy revenue, COGS and inventory relief from the actual dispensed batch costs | Pharmacy dispense route and accounting service |
| Laboratory billing | Only validated laboratory orders can be billed; catalogue prices are checked and revenue is posted | Pharmacy/lab billing route and lab reconciliation report |
| Ledger mapping | Tenant-specific mapping; validates organization, currency, account activity and account type | Healthcare accounting mapping API |
| Posting integrity | Unique source-resource and journal links prevent duplicate source postings | `healthcare_accounting_postings` unique constraints |
| Reconciliation | Reports journal balance, tenant, branch and source posting status | `/api/v1/healthcare/accounting/reconciliation/{resource_id}` |
| Pharmacy stock | Compares pharmacy batch remaining quantities with append-only inventory stock movements by branch and product | `/api/v1/pharmacy/reports/stock-reconciliation` |
| Laboratory clinical/billing | Compares validated test lines and catalogue prices with linked invoices and GL posting links | `/api/v1/lab/reports/billing-reconciliation` |
| Inpatient lifecycle | API-level admission, transfer, discharge and duplicate/invalid transition regression | `test_hospital_admission_transfer_and_discharge_end_to_end` |

## Migration chain

- `0077_sacco_loan_accounting_mapping` follows `0076_branch_scope_rls`.
- `0078_sacco_repayment_general_ledger_link` follows `0077_sacco_loan_accounting_mapping`.
- `0079_healthcare_accounting_bridge` follows `0078_sacco_repayment_general_ledger_link`.
- Both healthcare accounting tables have forced tenant row-level security and grants limited to the runtime role.

Verified in CI on `8d54b327191260348ef1ca4352201143b342acce`: all Alembic migration heads applied to a clean PostgreSQL database; restricted runtime role and isolated NOBYPASSRLS test role provisioned; backend API, migration and tenant-isolation tests passed; backup checksum/isolated restore rehearsal passed; frontend API client verification passed.

## M-Pesa invoice settlement safety

- The hospital invoice payment endpoint rejects `method=mpesa` when a user supplies only a receipt/reference string. That value is not proof of provider settlement.
- The rejection occurs before invoice balances, payment resources or general-ledger journals are changed. A provider-confirmed hospital payment integration remains outstanding; no manual M-Pesa entry is represented as cash received.

## Outstanding acceptance gates

- Customer UAT for hospital invoice, payment, insurer settlement, pharmacy dispense and laboratory billing.
- Production-like integration verification with a least-privilege runtime role.
- Independent review of chart-of-account mapping by each customer; account IDs are never guessed or auto-created.
- Production-like integration verification and operational monitoring evidence for the target environment.
- External insurer, payment and analyzer provider integrations remain subject to real credentials, contracts and provider-side test evidence.

## Scope limitation

This document records implementation and test evidence for the healthcare and SACCO increments only. It does not certify all 75 industry categories, production readiness, customer acceptance or a live deployment.
