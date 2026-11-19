# OneCore Knowledge Base implementation

## Surfaces
- Root Superadmin manages the platform knowledge library from the Superadmin **Knowledge base** tab.
- Platform articles have an explicit audience: `platform_internal` or `platform_public`. Internal articles are only visible to Root Superadmin; public articles are published reference material available to authenticated organisation users.
- Organisation users have a dedicated `/app/knowledge-base` workspace and navigation link. Articles are tenant-scoped and never shared across organisations.
- Organisation administrators and HR administrators can create organisation articles; organisation administrators can edit and archive them. Drafts are excluded from search and only visible to authorised article administrators.

## Search
- Keyword search scores title, tags, summary and article content; supports category filtering and bounded result counts.
- AI-assisted search sends only the already-authorized candidate article IDs, titles, summaries, categories and tags to the configured AI provider. The model may rank those IDs and explain relevance; unknown IDs are discarded and omitted IDs are appended in the existing server ranking.
- AI does not write, publish, modify or execute article instructions. Users select a result before its full article content is opened.
- If no provider is configured or the provider fails, the search falls back to keyword ranking.

## Security and release gates
- Platform article authoring/search endpoints require Root Superadmin, whose existing privileged MFA remains enforced by `current_user`.
- Organisation endpoints require an active membership. Article reads are filtered to published public-platform articles and published articles in the active organisation.
- PostgreSQL RLS is enabled and forced on `knowledge_base_articles`; policies constrain platform and tenant audiences. The additive Alembic migration is `0135_onecore_knowledge_base`.
- Verify migration upgrade/downgrade/re-upgrade on disposable PostgreSQL and SQLite test DBs; confirm onecore_api grants; test root/non-root access, inactive membership, tenant A/B isolation, draft visibility, public publication, and provider ranking with fabricated IDs.
- Do not apply this migration to production until staging migration, RLS, backup/restore, API, frontend build, and authenticated end-to-end tests pass.
