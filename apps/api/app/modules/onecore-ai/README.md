# OneCore AI integrated product

OneCore AI is a subscription-controlled product inside the existing OneCore tenant workspace. It uses shared identity, organisation membership, branch scopes, audit logs, PostgreSQL records and Render-hosted AI provider configuration.

## Product capabilities

- **OneCore AI Assistant:** authenticated chat, conversation history, language preferences and usage metering.
- **Business Intelligence:** organisation-scoped analysis of authorised CRM, inventory, POS, procurement, billing and report records. It does not execute arbitrary SQL.
- **AI Agents:** organisation-scoped agent definitions, structured proposals, maker-checker approval, a durable execution queue, allow-listed CRM/support/workflow actions and read-after-write verification.
- **Organisation Knowledge Base:** administrators publish, update and archive verified procedures, product facts, policies and FAQs. Tenant-isolated retrieval grounds assistant, agent and support responses in relevant approved entries. This is retrieval-augmented generation (RAG), not a fine-tune of the underlying foundation model.
- **Customer Support AI:** creates organisation support tickets, drafts replies from ticket conversations, publishes reviewed AI replies and updates/resolves tickets with organisation-admin authority.
- **Document Intelligence:** generates reviewable draft documents from user instructions and source text.
- **Superadmin AI:** aggregate provider/usage monitoring, usage-spike and worker-health anomaly detection, provider connectivity tests and an advisory operations assistant.
- **AI API and Integrations:** ordered primary, fallback and tertiary OpenAI-compatible providers. Provider credentials remain in Render environment secrets.

## Subscription and organisation controls

Migration 0091 creates the standalone `onecore-ai` product and seven capability modules. The existing `ai` module remains the subscription entry point for compatibility with existing plans. New plans may include product key `onecore-ai` or individual capability module keys. Existing tenant entitlement overrides remain the Superadmin control plane.

Organisation administrators can enable or disable subscribed capabilities, set a default language and monthly token budget, and require approval for agent proposals. APIs re-check active subscriptions and role permissions server-side.

## Knowledge and task quality model\n\nThe underlying foundation model is selected through the server-side provider configuration; OneCore does not claim to retrain that model. Organisation administrators can curate knowledge entries by module and tags. The API retrieves relevant tenant-local entries and injects them as untrusted reference material, explicitly separated from system instructions. Agent proposals are restricted to a typed allow-list and validated before review. Execution rechecks permissions and entitlements and performs read-after-write verification before reporting success.\n\nFor higher reliability, production acceptance should include a representative evaluation set per module, expected outputs, negative/unauthorised cases, and regression thresholds. Fine-tuning can be evaluated later only with consented, de-identified, high-quality training examples and a measurable improvement over the RAG baseline.\n\n## Agent execution model

1. The agent creates a structured JSON proposal using only the operations in the server allow-list.
2. The proposal creator cannot approve their own run; a different organisation administrator must approve.
3. Approval creates a durable `onecore_ai_agent_jobs` row. Approval is not execution.
4. The dedicated Render worker polls the API using a shared generated service token. It has no database credentials.
5. The API revalidates the approving user's active membership, organisation status, AI entitlement, feature toggle and module permissions immediately before execution.
6. Supported actions are currently `crm.create_activity`, `support.create_ticket`, `support.add_reply`, `support.update_ticket` and `workflow.start`. The workflow adapter starts an existing, active OneCore approval workflow and checks the target module entitlement/permission, definition scope, branch scope and assigned approvers. CRM records must belong to the same organisation and allowed branch. Agents may only target modules included in their own configured scope.
7. Each job is processed transactionally and audited. Jobs are idempotently claimed with row locks; failures are terminal and visible for administrator review. No arbitrary SQL, arbitrary HTTP calls, financial transfers, payroll actions, clinical actions or access-control changes are supported.

## Customer Support AI

The organisation support panel can create tickets, draft a reply from the existing ticket conversation, publish a selected draft and set ticket status/priority. Publishing AI text or resolving/closing a ticket requires an organisation administrator. The platform support queue remains separate; organisation members can only read and change tickets attached to their own organisation.

## Superadmin AI operations

- Aggregate usage per organisation, token counts and configured provider count.
- Usage-spike heuristics over recent daily token usage.
- Failed, queued and stale agent job counters.
- Provider connectivity test with model and status only (no credential output).
- Operations assistant uses aggregate metrics and produces recommendations only; it cannot perform platform mutations.

## Provider configuration

Configure these server-only Render variables on the API service:

- Primary: `INTEGRATION_AI_ENABLED`, `AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL`.
- Fallback: `INTEGRATION_AI_FALLBACK_ENABLED`, `AI_FALLBACK_BASE_URL`, `AI_FALLBACK_API_KEY`, `AI_FALLBACK_MODEL`.
- Tertiary: `INTEGRATION_AI_TERTIARY_ENABLED`, `AI_TERTIARY_BASE_URL`, `AI_TERTIARY_API_KEY`, `AI_TERTIARY_MODEL`.

The API and worker share `ONECORE_AI_WORKER_TOKEN`; the Render Blueprint generates it on the API and references it in the worker. The worker calls the existing API over authenticated HTTPS using `ONECORE_AI_WORKER_API_URL`. It receives no database credentials and no provider API keys. Never place provider keys or the worker token in frontend variables, organisation settings or source control. See `docs/ONECORE_AI_DEPLOYMENT.md` for the deployment contract and release gates.

## Knowledge API\n\n- `GET /api/v1/ai-platform/knowledge`\n- `POST /api/v1/ai-platform/knowledge`\n- `PATCH /api/v1/ai-platform/knowledge/{id}`\n- `DELETE /api/v1/ai-platform/knowledge/{id}` (archives the entry)\n\n## Operational API

- `GET /api/v1/ai-platform/features`
- `PUT /api/v1/ai-platform/organization-settings`
- `GET|POST /api/v1/ai-platform/agents`
- `POST /api/v1/ai-platform/agents/{id}/runs`
- `GET /api/v1/ai-platform/agent-runs`
- `POST /api/v1/ai-platform/agent-runs/{id}/approval`
- `POST /api/v1/ai-platform/bi/analyze`
- `GET|POST /api/v1/ai-platform/support/tickets`
- `POST /api/v1/ai-platform/support/tickets/{ticket_number}/draft-reply`
- `POST /api/v1/ai-platform/support/tickets/{ticket_number}/publish-reply`
- `PATCH /api/v1/ai-platform/support/tickets/{ticket_number}`
- `POST /api/v1/ai-platform/documents/generate`
- `GET /api/v1/ai-platform/providers`
- `GET /api/v1/ai-platform/admin/overview`
- `POST /api/v1/ai-platform/providers/test` (platform admin)
- `POST /api/v1/ai-platform/admin/assistant` (platform admin)

## Release checks

Migration 0092 creates the durable job queue and the narrowly scoped organisation-staff reply RLS policy. Release validation must include Alembic head/upgrade checks, backend tests, frontend TypeScript/build, worker configuration validation, support-ticket RLS tests, maker-checker tests, duplicate-claim tests and a preview end-to-end run before production promotion.
