# OneCore AI integrated product

OneCore AI is a subscription-controlled product inside the existing OneCore tenant workspace. It uses shared identity, organisation membership, branch scopes, audit logs, PostgreSQL records and Render-hosted AI provider configuration.

## Product capabilities

- **OneCore AI Assistant:** existing authenticated chat, conversation history, multilingual prompts and usage metering.
- **Business Intelligence:** organisation-scoped analysis of report data explicitly supplied by an authorised caller.
- **AI Agents:** organisation-scoped agent definitions and proposed task plans. Runs enter an approval record; this release does not execute module writes or external side effects.
- **Customer Support AI:** drafts answers from approved support knowledge and supports human escalation.
- **Document Intelligence:** generates reviewable draft documents from user instructions and source text. Existing PDF/XLSX/CSV/TXT/Markdown extraction remains available in the assistant.
- **Superadmin AI:** platform-wide aggregate provider and usage overview, protected by the existing platform-admin guard.
- **AI API and Integrations:** reports configured provider/model names without exposing credentials. Provider secrets remain in Render environment variables.

## Subscription and organisation controls

Migration 0091 creates the standalone `onecore-ai` product and capability catalogue. The existing `ai` module becomes the subscription entry point for this product. Existing plans explicitly including module key `ai` remain compatible; new plans may include product key `onecore-ai` or individual capability module keys. Existing `tenant_entitlements` overrides remain the Superadmin control plane.

Organisation administrators can enable or disable subscribed capabilities, set a default language and token budget, and require approval for agent proposals. An organisation cannot enable a capability outside its active subscription. Each capability API re-checks the subscription and organisation settings server-side.

## API

- `GET /api/v1/ai-platform/features`
- `PUT /api/v1/ai-platform/organization-settings`
- `GET|POST /api/v1/ai-platform/agents`
- `POST /api/v1/ai-platform/agents/{id}/runs`
- `POST /api/v1/ai-platform/agent-runs/{id}/approval`
- `POST /api/v1/ai-platform/bi/analyze`
- `POST /api/v1/ai-platform/support/answer`
- `POST /api/v1/ai-platform/documents/generate`
- `GET /api/v1/ai-platform/providers`
- `GET /api/v1/ai-platform/admin/overview`

## Provider configuration

Reuse `INTEGRATION_AI_ENABLED`, `AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL` and optional fallback environment variables. Keep provider keys in Render environment secrets; never place them in frontend variables or organisation settings.

## Operational boundaries

Agent runs and approvals store auditable proposals only. Approval is not execution. Real cross-module automation still needs dedicated allow-listed action adapters, durable jobs, idempotency, permission revalidation at execution time, maker/checker separation and rollback/reconciliation. BI analyses data supplied by an authorised caller; it does not run arbitrary SQL or silently read every module. Superadmin metrics are aggregate usage only. These boundaries are intentional until execution and data-governance controls are implemented and tested.
