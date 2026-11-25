# OneCore BOS category pricing — proposal for owner approval

**Status: PROPOSED — NOT APPROVED — NOT ACTIVE.**  
These values are commercial recommendations for review, not production prices. Do not write them into the catalogue, enable checkout or publish packages until the owner approves the exact amounts and commercial assumptions.

## Market reference points

Published Kenyan SaaS prices vary materially by user count, learner/patient volume, branch count, implementation, hosting, support and included integrations. Recent public examples include:
- Plentier ERP: KES 1,000–5,000/month, with annual equivalents at 10 months: https://www.plentiersystems.com/erp/pricing/
- Nimbus ERP: KES 1,500–7,500/month for POS/inventory through multi-branch ERP: https://www.nimbus.co.ke/
- School products: My Shule KES 1,000–3,000/month; Eduzaas KES 3,125–21,667/month depending on scale/features: https://myshule.co.ke/pricing and https://eduzaas.com/en-ke/pricing
- Hospital system example: KES 2,500/month per facility, with KES 10,000 one-time setup: https://hospital.or.ke/pricing/
- Steward accounting ERP: KES 1,000–2,000 per user/month: https://erp.steward-business.com/pricing

These are vendor-published asking prices, not independently verified transaction prices. Product scope and limits are not identical to OneCore BOS.

## Recommended category list prices

Proposed model: one organization-level subscription per integrated category; annual billing equals ten monthly instalments (two months' equivalent discount); external messaging, payment gateway fees, statutory filing fees, bespoke integrations, data migration and implementation are quoted or billed separately. This table does not set user, branch, transaction or storage limits.

| Integrated solution category | Proposed monthly (KES) | Proposed annual (KES) | Annual saving |
|---|---:|---:|---:|
| Finance & Accounting | 3,500 | 35,000 | 7,000 |
| People & Workforce | 2,500 | 25,000 | 5,000 |
| Inventory & Supply Chain | 4,000 | 40,000 | 8,000 |
| Sales & Customer Operations | 3,500 | 35,000 | 7,000 |
| Education Management | 3,000 | 30,000 | 6,000 |
| Healthcare Management | 8,000 | 80,000 | 16,000 |
| Hospitality & Property | 5,000 | 50,000 | 10,000 |
| Financial Institutions | 7,500 | 75,000 | 15,000 |
| Platform & Intelligence | 4,000 | 40,000 | 8,000 |

## Commercial rules to approve with the amounts

1. Are these base prices per legal organization, per facility, per branch, or per institution?
2. Included seats, branches, locations, storage, monthly transactions and support response targets.
3. VAT treatment and whether listed prices are VAT-inclusive or VAT-exclusive.
4. One-time onboarding, migration, training and custom integration fees.
5. Provider pass-through fees (M-Pesa, SMS, WhatsApp, email, AI/model usage, bank and KRA) and who pays them.
6. Enterprise discount authority, minimum contract term and renewal/price-change notice.
7. Trial duration, grace period, suspension and cancellation/refund policy.
8. Whether the Starter package's fixed category bundle and Enterprise bundle receive an additional bundle discount.

## Approval record

For the prices to become publishable, the authorized owner must confirm:
- the nine monthly and annual amounts above, or provide replacement amounts;
- the commercial rules above;
- the effective date;
- whether tax is included;
- the authorized approver identity and approval date.

**No values in this proposal are currently approved.** The current code should continue to block package publication until explicit, versioned prices are entered through a controlled Superadmin approval workflow. The existing category-price data model currently records creator and change reason, but does not yet provide a distinct maker/checker approval state; that is a required implementation gap before treating a saved price as approved.
