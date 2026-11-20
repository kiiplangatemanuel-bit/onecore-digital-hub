# OneCore AI knowledge runtime operations

## Repository crawler
Run from repository root:

```bash
python apps/api/scripts/index_onecore_knowledge.py \
  --root . \
  --output apps/api/app/data/onecore_knowledge_index.json.gz \
  --dossiers-dir docs/onecore-ai/generated/modules
```

The crawler indexes Markdown, Python, TypeScript/JavaScript, SQL, YAML, TOML, JSON and deployment configuration. Python indexing uses AST top-level symbols and module statements so route registrations, model declarations and migration metadata are captured. It excludes dependency/build/cache/data/generated directories and environment/credential files, redacts common secret assignments and records content hashes, commit, path and line ranges.

To generate semantic vectors, configure an OpenAI-compatible embedding endpoint and model, then add `--embed`:

- `AI_BASE_URL`: provider API base URL (for example, the provider's versioned API origin).
- `AI_API_KEY`: secret supplied only to the indexing job.
- `ONECORE_AI_EMBEDDING_MODEL`: approved embedding model identifier.

The vector model must be identical between index generation and query-time retrieval. If embeddings are absent or the provider is unavailable, lexical search remains available.

## Automated index refresh
`.github/workflows/onecore-ai-knowledge-index.yml` runs on repository changes, generates the compressed index and module evidence dossiers, executes retrieval regression checks, and commits the generated artifacts to the same branch. The generated index is packaged with the API because it lives under `apps/api/app/data/`.

Embedding secrets are optional for lexical indexing. Configure all three embedding values to enable vector generation on automated refreshes, or dispatch the workflow with `build_vectors=true`.

## Runtime API
- `GET /api/v1/ai/repository/search?q=...`: searches indexed repository sources and returns path/line/commit citations.
- `GET /api/v1/ai/hosting/diagnose?hostname=...`: read-only DNS and HTTPS certificate checks; it does not modify DNS, hosting or domain settings.
- `POST /api/v1/ai/chat`: combines organisation knowledge, published platform knowledge and indexed repository evidence; response includes source metadata.

All endpoints require the existing authenticated organisation membership and AI feature access. Ordinary organisation users retrieve only `platform_public` repository chunks. Users with effective `developer:read` permission may retrieve `developer` chunks as well. Root Superadmin retrieval may include `platform_internal`, `developer` and public material. Published platform articles remain audience-scoped. Hosting diagnostics require the hostname to be registered to the active organisation; Root Superadmin may inspect any valid public hostname. The indexer must not place tenant-specific data or secrets in the global corpus.

## Knowledge correction approvals
- Root Superadmin submits a correction candidate at `POST /api/v1/knowledge-base/platform/corrections` with a source reference and evidence summary.
- The candidate is stored as an unpublished internal draft and is not eligible for retrieval.
- A different Root Superadmin approves it at `POST /api/v1/knowledge-base/platform/corrections/{id}/approve`.
- Only then is it published and made eligible for internal AI retrieval. Audit events are recorded for submission and approval.
- Support tickets and raw conversations are not automatically ingested. Sanitization and evidence are required.

## Evaluation
Run retrieval checks from `apps/api/` or set `PYTHONPATH=apps/api`:

```bash
PYTHONPATH=apps/api python apps/api/scripts/evaluate_onecore_knowledge.py
PYTHONPATH=apps/api pytest apps/api/tests/test_onecore_knowledge_index.py apps/api/tests/test_onecore_knowledge_indexer.py apps/api/tests/test_onecore_ai_hosting.py apps/api/tests/test_onecore_ai_knowledge_integration.py
```

A missing or stale index should result in no repository excerpts, not fabricated source answers. A zero-result search is a signal to rebuild the index and check ingestion health.


## Index availability and release gate
The API can load the compressed index only after `apps/api/app/data/onecore_knowledge_index.json.gz` has been generated and included in the deployed API image. If that artifact is absent, repository retrieval safely returns no excerpts and AI chat must answer from the remaining authorized sources or state that repository evidence is unavailable. Do not describe repository RAG as live until the index artifact is present in the release and its retrieval evaluation passes. CI failures must be diagnosed before merging; staging API tests must confirm returned citations reference the deployed commit.
