# OneCore AI knowledge foundation implementation plan

## Increment 1 — curated knowledge baseline
- Publish this knowledge pack and source manifest.
- Add module dossiers by extracting routes, schemas, models, migrations, permission dependencies and tests.
- Validate YAML and Markdown links in CI.
- Review every status label against current code and QA evidence.

## Increment 2 — repository indexer
- Build a deterministic repository crawler and parsers.
- Add secret scanning, ACL metadata, semantic chunking, lexical index and embedding provider abstraction.
- Store immutable index versions, source hashes and ingestion runs.
- Add webhook-triggered incremental indexing and scheduled reconciliation.
- Keep tenant and platform corpora physically/logically separated.

## Increment 3 — API/RAG integration
- Connect retrieval to the existing AI gateway through server-side API services.
- Apply authorization filters before retrieval and validate citations.
- Return source path, commit, section/symbol and confidence.
- Keep provider keys server-side and worker API-only.
- Preserve existing conversation, usage and tenant authorization behavior.

## Increment 4 — developer and hosting tools
- Read-only repository search, API contract lookup, test suggestions and code review.
- Hosting diagnostics for DNS, TLS, Vercel and Render.
- Any write action requires a separately authorized API tool, explicit user confirmation and audit.

## Increment 5 — learning and evaluation
- Add reviewed correction and verified resolution workflows.
- Add synthetic evaluation bank, ACL adversarial tests and regression gates.
- Publish only immutable reviewed knowledge/index versions.

## Increment 6 — independent product seams
- Extract product identity, billing, knowledge, runtime, evaluation and connector interfaces.
- Keep OneCore integration optional and API-mediated.
- Do not split deployment or migrate production data until separate acceptance plan is approved.

## Release gates
No production database migration, production deployment, autonomous execution enablement or production DNS mutation is authorized by this documentation increment. Each requires reviewed implementation, tests, isolated staging evidence, backup/restore and explicit release approval.
