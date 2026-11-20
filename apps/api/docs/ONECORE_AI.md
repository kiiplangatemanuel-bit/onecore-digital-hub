# Shared OneCore AI integration API

All authenticated routes require a bearer token and an active organization context through `X-Organization-ID` (unless a verified custom request host resolves a tenant). On the shared OneCore host, the browser AI client must fail locally if no active organization is selected; it must never omit the header, guess an organization ID, or reuse an ID from another tenant. Select Nexus Digital in the workspace organization switcher before opening OneCore AI. The client sends the selected ID on JSON and file-upload requests. The API independently verifies active membership and binds the verified tenant context before accessing tenant records; the header is not trusted as authorization. Records are persisted in the configured application database and isolated by organization and owning user.

- GET /api/v1/ai/status — provider configuration and capability availability; no secrets are returned.
- GET /api/v1/ai/sessions — recent conversations owned by the signed-in user.
- GET /api/v1/ai/sessions/{id} — messages for an owned conversation.
- POST /api/v1/ai/chat — prompt, optional session_id, language, branch_id and task.
- POST /api/v1/ai/analyze-file — bounded PDF, XLSX, CSV, TXT and Markdown extraction, then AI analysis.
- GET /api/v1/ai/usage — token counters for the signed-in user.
- DELETE /api/v1/ai/sessions/{id} — owner-only conversation and message deletion.

The provider adapter expects an OpenAI-compatible chat-completions endpoint. Configure the primary provider using INTEGRATION_AI_ENABLED, AI_BASE_URL, AI_API_KEY and AI_MODEL. Optionally configure the fallback with INTEGRATION_AI_FALLBACK_ENABLED, AI_FALLBACK_BASE_URL, AI_FALLBACK_API_KEY and AI_FALLBACK_MODEL. Store API keys only in a managed secret store or protected deployment environment.

Chat history and token usage are stored in the shared SQL database. Prompt content is sent to the configured provider. Do not submit sensitive personal, clinical, payment-card or credential data unless the organization has approved the provider and lawful processing basis. The assistant is advisory; it cannot execute database queries, payments, messages or other business actions.

Voice interaction is available in the authenticated web workspace through browser-native speech recognition and speech synthesis where the browser supports those APIs. Voice input is converted to text in the browser and submitted through the existing authenticated POST /api/v1/ai/chat endpoint; spoken responses use the browser speech engine. No audio is uploaded or retained by the OneCore API in this browser-native mode. Microphone access requires explicit browser permission. Language and accent availability depend on the browser and operating system. The backend `voice` capability flag remains false because server-side audio transcription and generated audio are not enabled. This browser feature does not bypass tenant membership, module permissions, branch scope, budgets, audit logging or the existing approval requirements. Image generation/understanding, autonomous agents/tool calls beyond the existing separately governed agent workflows, private model hosting, approval-executed actions, cost-based billing, automated retention and provider cost reconciliation remain separate capabilities.
