# OneCore AI integration layer

OneCore AI is a shared intelligence capability embedded throughout OneCore Technologies Ltd and eligible OneCore business modules. It is **not** a standalone product, separately purchasable subscription, or assignable business module.

## Integration model

- AI assistance is available inside eligible module workflows, using the caller's existing organisation, branch, role, permissions and module entitlements.
- AI does not grant access to a module or its data. The same backend authorization and tenant/branch isolation rules apply before data is supplied to a model or an agent action is executed.
- Platform-wide AI services support OneCore Technologies Ltd operations, Superadmin oversight, security/operational analysis, customer support, documentation and engineering workflows.
- Organisation administrators configure allowed AI capabilities, language, usage budgets and approval requirements as controls over the shared integration—not as a separate AI subscription.
- Superadmin centrally configures providers, models, routing, budgets, platform policies and emergency disable controls.
- Provider credentials remain server-side in Render environment secrets.

## Shared capabilities

- **Assistant and knowledge:** contextual assistance grounded in approved organisation and platform knowledge.
- **Business intelligence:** analysis and forecasting based on data the caller is already authorised to access.
- **Agents and automation:** typed, allow-listed proposals with maker-checker approval and execution-time authorization checks.
- **Customer support:** ticket classification, draft replies, knowledge retrieval and approved ticket updates.
- **Document intelligence:** extraction, summarisation and draft generation with human review.
- **Platform intelligence:** Superadmin operational insights, anomaly detection and provider/worker health monitoring.
- **Provider gateway:** centrally managed primary/fallback/tertiary provider routing and usage metering.

## Entitlements and authorization

There is no `onecore-ai` product, `ai` subscription module, or AI-only tenant entitlement. Access is derived from the organisation's active OneCore subscription/module entitlements and the member's permissions in the relevant module. Organisation AI settings may further restrict capabilities and budgets, but cannot grant module access. Platform-wide operations use existing Superadmin permissions.

Legacy AI product/module catalogue rows and standalone AI entitlement keys are retired by migration 0098. Existing AI conversation, knowledge, usage, agent, support and audit records are retained.

## Worker and deployment

The AI execution worker remains part of the existing OneCore Render project and calls the existing OneCore API. It is not a separate API service and receives no database credentials. The API revalidates the approving user's active membership, module entitlement, permissions, organisation and branch scope immediately before execution.

Configure provider settings only as server-side Render variables:

- Primary: `INTEGRATION_AI_ENABLED`, `AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL`.
- Fallback: `INTEGRATION_AI_FALLBACK_ENABLED`, `AI_FALLBACK_BASE_URL`, `AI_FALLBACK_API_KEY`, `AI_FALLBACK_MODEL`.
- Tertiary: `INTEGRATION_AI_TERTIARY_ENABLED`, `AI_TERTIARY_BASE_URL`, `AI_TERTIARY_API_KEY`, `AI_TERTIARY_MODEL`.
- API/worker authentication: `ONECORE_AI_WORKER_TOKEN` and `ONECORE_AI_WORKER_API_URL`.

Never expose provider keys or worker tokens in frontend variables, organisation settings or source control.

## Operational APIs

The existing `/api/v1/ai` and `/api/v1/ai-platform` APIs remain shared integration endpoints. They must apply the caller's existing module and platform authorization; they are not a new product portal.

## Safety boundaries

AI suggestions are advisory unless an explicitly approved, allow-listed action is executed. Financial postings, payments, payroll, clinical decisions, access-control changes and other high-impact actions remain subject to existing workflow permissions and human approval. No arbitrary SQL or unrestricted tool execution is permitted.
