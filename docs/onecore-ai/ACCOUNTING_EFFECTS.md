# Accounting effects and reconciliation knowledge

This pack describes expected event-to-ledger relationships, not a substitute for configured chart-of-accounts mappings or statutory advice. The AI must retrieve exact posting services, account mappings, journal tests and tenant configuration before stating exact debit/credit accounts.

## Common posting controls
- A source business event must be committed and auditable before journal posting.
- Validate organisation, branch, currency, accounting period, tax treatment, idempotency and approval.
- Debits must equal credits; preserve source-event identity and reversal linkage.
- Distinguish draft, approved, posted, settled, reconciled and reversed states.
- A submitted payment reference is not proof of payment. Require provider confirmation or verified bank evidence.
- Never mutate a posted journal in place; use controlled reversal and reposting.
- Reconciliation differences remain visible; do not force balances to zero.

## Event-to-ledger map
| Source event | Typical accounting dimensions | Required controls |
|---|---|---|
| Customer invoice | AR, revenue, output tax, cost centre/branch | Approved invoice, tax rules, open period |
| Customer receipt | Bank/cash/clearing, AR allocation, fees | Verified receipt, exact invoice allocation, idempotency |
| Supplier invoice | Inventory/expense/asset, input tax, AP | PO/receipt/invoice match, approval |
| Supplier payment | AP, bank/cash/clearing, fees | Verified provider/bank result, remittance reconciliation |
| POS sale | Cash/card/mobile clearing, sales, tax, COGS, inventory | Server-priced sale, tender verification, stock issue |
| Inventory adjustment | Inventory and variance/expense accounts | Stocktake approval, reason, valuation method |
| Payroll run | Payroll expense, net-pay liability, statutory liabilities | Approved run, statutory calculation version, employee snapshot |
| Payroll payment | Net-pay liability, bank/clearing | Payment batch and provider/bank confirmation |
| Rent invoice/receipt | Tenant AR, rental income, tax, cash/bank | Lease terms, deposit segregation, receipt evidence |
| SACCO savings | Bank/cash, member savings liability | Member ledger, maker/checker and reconciliation |
| SACCO loan disbursement | Loan receivable, bank/cash | Credit approval, disbursement verification |
| SACCO repayment | Bank/cash, principal receivable, interest income, penalties | Allocation waterfall, interest schedule, reversal tests |
| Hotel/restaurant/service sale | Cash/clearing, revenue, tax, inventory/COGS or WIP | Source completion, tender confirmation, stock/material usage |

## AI response constraints
When asked "what journal will this create?", the AI must:
1. Identify the exact source workflow and state.
2. Retrieve the current posting service and tenant account mappings.
3. Show debit/credit lines only when supported by current code/configuration.
4. Distinguish expected posting from an actual persisted journal.
5. Link the relevant tests and reconciliation report.
6. Warn if the period is closed, approval missing, provider status unverified or mapping unknown.

## Reconciliation acceptance
Test source total to journal total, subledger to control account, bank statement to cash ledger, payment provider settlement to clearing, inventory quantity/value to GL, payroll register to liabilities and SACCO member/loan balances to GL. Include reversals, partial allocations, duplicates, fees, FX rounding and late provider callbacks.
