# Education Finance Management

## Architecture

Education fee management is implemented inside OneCore Education Management and reuses the shared Finance & Accounting ledger. It does not create a second database, authentication system, invoice ledger, payment ledger, or chart of accounts.

The FastAPI router is registered in `app/main.py` as `education_finance_router`. Its API prefix is `/api/v1/education/finance`. Staff finance routes use the Finance entitlement; student self-service statement and payment routes use the Education entitlement and the signed-in student's linked EducationStudent record.

## Fee structures and billing

Fee structures are scoped by organisation and branch, programme, academic year, and optional semester. Each structure contains line items mapped to existing OneCore revenue accounts. A finance officer creates and submits the structure; a separate authorised approver approves or rejects it. Only active structures can be used to bill students.

Student invoices are created in the existing `AccountingInvoice` ledger with education student and fee-structure references. Invoice approval uses the existing `AccountingInvoiceApproval` workflow; invoice posting uses the shared accounting journal service and receivables control account. One invoice per student and fee structure is enforced.

## Student statements and self-service

The student portal exposes:
- `GET /students/me/statement` for billed, received, outstanding, pending-receipt, and overdue totals.
- `GET /students/me/payments` for the student's own payment history.
- `GET /students/me/payments/{payment_id}/receipt` for a posted official receipt.
- `POST /students/me/payments` to create an idempotent M-Pesa STK payment instruction for the student's own posted invoice.
- `POST /students/me/payments/{payment_id}/mpesa-stk-push` to request the STK push.

Student routes use the existing OneCore user, membership, and linked student profile. They never accept a client-supplied student identity as authority.

## Payment reconciliation and receipts

- M-Pesa STK collections use the existing Daraja runtime configuration and organisation collection-clearing account mapping. Callback tokens are verified, callbacks are idempotent, and superseded STK attempts cannot overwrite a newer attempt.
- Safaricom settlement lines must match the provider receipt, amount, transaction type, and successful STK intent before a payment can be verified.
- Bank, card, and other transfer payments must match an imported OneCore bank statement line by account, branch, amount, date, and reference.
- Cash receipts require an authorised verifier and evidence note.
- A verified payment is posted by a separate finance approver. Posting debits the configured cash/bank/M-Pesa clearing asset and credits the invoice receivables control account through a shared OneCore accounting journal.
- The posted payment links to `AccountingInvoicePayment`, `AccountingJournal`, and its bank statement or M-Pesa settlement evidence. Official receipt data is available only after posting.

## Roles and maker-checker controls

- `education_finance`: create fee structures, bill students, create payment instructions, and verify receipts.
- `education_finance_approver`: approve fee structures, approve/post student invoices, and post verified receipts.
- Existing `accountant`, `finance_controller`, `finance_approver`, `university_admin`, `branch_admin`, and `org_admin` roles retain their existing permission and entitlement rules.
- Creators cannot verify or approve their own records; verifiers cannot post their own verification.

## Reporting and tenant security

Finance reports summarise billed, received, outstanding, overdue, and pending receipts by programme and academic year. Fee structures, fee lines, and fee payments use PostgreSQL tenant and branch RLS policies. The Alembic migration `0168_education_finance_management` is reversible and follows academic migration `0167_education_academic_management`. The follow-on migration `0169_education_curriculum_unit_author` adds author attribution to curriculum-unit assignments; the complete chain remains reversible.
