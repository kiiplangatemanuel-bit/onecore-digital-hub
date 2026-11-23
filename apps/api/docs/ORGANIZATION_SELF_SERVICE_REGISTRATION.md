# OneCore self-service organization registration

## Superadmin module pricing

1. Open Superadmin → Product & Module Management → Modules.
2. Open an existing module or create one.
3. Set the module status to **active**.
4. Enable **Available for self-service registration**.
5. Enter positive whole-KES monthly and annual prices.
6. Save the module.

Only active modules with enabled, valid registration pricing are returned by the public registration catalogue. Pricing is stored in the module's database metadata under `registration_pricing`; the browser never determines the authoritative amount.

## Customer registration flow

- The public registration page fetches available products/modules and their monthly/annual prices from `GET /api/v1/catalog/registration-options`.
- Customers can select several modules or select all.
- The registration form captures the owner's Kenyan mobile number and stores it on the account. The checkout does not allow a different payer number.
- The backend independently checks module status, product status, module dependencies, configured prices, KES currency and the whole-shilling STK requirement.
- Submission creates an inactive organization, inactive owner identity, organization-admin membership, pending subscription, immutable pricing snapshot and 48-hour payment-link record.
- Resend sends a business-request acknowledgement with the secure payment link, followed by the existing email verification message.
- After registration, the browser opens the secure checkout directly; the acknowledgement email also retains the secure recovery link. The payment page displays a masked version of the registered phone and requests the M-Pesa STK Push to that number without asking the customer to re-enter it. It polls payment status and never activates an account from the STK initiation response.
- A token-bound Daraja callback must match the checkout ID, merchant ID, exact amount, payer phone and a unique receipt. The subscription is activated only after that callback is validated.
- The owner must also verify their email. Whichever completes second activates the user and organization. Selected modules are then granted by the active subscription plan and existing backend entitlement enforcement.

## Render configuration

The existing OneCore API settings are reused. Add the real Safaricom credentials in the Render API service when ready:

| Variable | Purpose |
|---|---|
| `INTEGRATION_MPESA_ENABLED=true` | Enable Daraja integration |
| `MPESA_BASE_URL=https://sandbox.safaricom.co.ke` | Start with Daraja sandbox |
| `MPESA_CONSUMER_KEY` | Daraja consumer key |
| `MPESA_CONSUMER_SECRET` | Daraja consumer secret |
| `MPESA_SHORTCODE` | Daraja shortcode used for BusinessShortCode and STK password generation |
| `MPESA_TILL_NUMBER` | Actual Buy Goods Till used as PartyB when transaction type is CustomerBuyGoodsOnline |
| `MPESA_PASSKEY` | STK passkey |
| `MPESA_TRANSACTION_TYPE` | `CustomerPayBillOnline` for Paybill or `CustomerBuyGoodsOnline` for Till, as enabled for the shortcode |
| `MPESA_CALLBACK_URL` | `https://<render-api-host>/api/v1/integrations/mpesa/callbacks` |
| `MPESA_ALLOW_LIVE_TRANSACTIONS=false` | Keep live transactions blocked during sandbox/UAT |

The callback is formed by appending `/registration/{one-time-token}` to `MPESA_CALLBACK_URL`. Safaricom must be able to reach the Render API host over public HTTPS.

The payment link in the acknowledgement email uses the existing `PUBLIC_SITE_URL` setting and should point to the deployed Vercel frontend. Email delivery also requires the existing Resend settings: `INTEGRATION_EMAIL_ENABLED`, `RESEND_API_KEY`, `EMAIL_FROM`, `IDENTITY_EMAIL_ENCRYPTION_KEY`, and the dedicated `IDENTITY_EMAIL_WORKER_DATABASE_URL` worker configuration.

## Database rollout

Apply the new Alembic migration with the normal Render release migration command (`alembic upgrade head`). It adds `organization_registration_orders`, extends the encrypted identity email purpose constraint and forces RLS on the new payment-order table. The migration also adds a narrow insert policy for server-generated signup subscription plans.

## Go-live safeguards

- Do not set `MPESA_ALLOW_LIVE_TRANSACTIONS=true` until sandbox/UAT is complete and live Daraja onboarding is approved.
- Never mark a registration paid from the STK initiation response; only the validated callback settles it.
- A payment link is a bearer secret and expires after 48 hours. Do not put its raw token in logs.
- M-Pesa STK collection currently requires a whole-KES total. Configure module prices accordingly.
- No M-Pesa environment variables are committed to source control.
