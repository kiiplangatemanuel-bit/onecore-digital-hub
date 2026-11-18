# Shared AI assistant workspace

OneCore AI is a shared platform capability embedded in eligible OneCore modules and OneCore Technologies Ltd operations. `/app/ai` is a convenience assistant surface, not a product, subscription or assignable module. Contextual AI entry points must inherit the active module, organisation, branch and member permissions. All requests use the existing tenant-scoped FastAPI gateway; the browser never calls a provider directly.

## Verified API contract

All endpoints are under `/api/v1/ai` and require an authenticated organization membership:
- `GET /status`: provider configuration and capability flags.
- `GET /sessions`: current user's saved conversations for the active organization.
- `GET /sessions/{session_id}`: conversation messages, owner- and tenant-scoped.
- `GET /usage`: current user's token/request totals.
- `POST /chat`: chat, summarize, explain, analyze, draft or code task.
- `POST /analyze-file`: multipart PDF, XLSX, CSV, TXT or Markdown analysis.
- `DELETE /sessions/{session_id}`: delete the current user's conversation.

The frontend forwards the bearer token and active organization context. The backend enforces membership, branch access, permissions, ownership, provider failover, usage records and audit events. The browser never receives provider credentials.

## UX and safety

- Provider availability and individual capabilities are read from `GET /status`; unavailable capabilities are shown as disabled.
- Chat and file analysis are disabled until the backend confirms an AI provider is configured.
- File uploads are limited in the UI to the backend's 5 MB maximum; the backend enforces extraction and file validation limits.
- Conversation history and usage are fetched from the live API; no sample conversations or token totals are used.
- Changing the active organization scopes subsequent requests; the API remains the security boundary.
- AI responses are advisory and do not execute business transactions or send external messages.

## Remaining AI roadmap

The verified backend currently exposes text chat and bounded document analysis. Voice, image generation, image understanding, autonomous agents/tool execution, human-approved transactional actions and private deployment are reported unavailable by the capability endpoint. Implement those only after corresponding backend endpoints, policy controls, permissions, audit trails and provider configuration are delivered.
