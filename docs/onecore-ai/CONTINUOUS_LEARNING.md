# Continuous learning and knowledge governance

## Learning sources allowed
- Human-approved corrections with reviewer identity and source reference.
- Verified support resolutions with reproduction and resolution evidence, sanitized of tenant/customer data.
- Merged code/documentation changes on the canonical repository branch.
- Automated test/evaluation results tied to a commit and environment.
- Approved operational runbooks and provider acceptance receipts.

## Sources not automatically trusted
Raw chat transcripts, public web pages, customer uploads, issue comments, unverified support tickets, model-generated answers, unreviewed code suggestions and third-party documents. These may be search inputs or proposed knowledge, never automatic global training material.

## Promotion lifecycle
`candidate → reviewed → approved → indexed → evaluated → published → superseded/withdrawn`

A candidate must include provenance, author, date, audience, tenant scope, evidence, proposed correction, reviewer and risk classification. A second authorized reviewer approves high-impact security, finance, payroll, clinical, payment or hosting guidance.

## Correction workflow
1. Capture the disputed answer and cited sources.
2. Identify whether the defect is stale source, retrieval failure, incorrect inference, missing permission filter or model error.
3. Create a sanitized correction candidate linked to the source commit/ticket/test.
4. Reviewer validates against code, tests or provider evidence.
5. Update canonical documentation or source where appropriate; do not patch only a hidden prompt.
6. Re-index a new immutable version.
7. Run targeted and full regression evaluation.
8. Publish only when critical safety/ACL checks pass; retain rollback path.

## No blind fine-tuning
Prefer retrieval updates and curated evaluation examples. Fine-tuning is a separate, opt-in governed process requiring dataset consent, privacy review, de-identification, license review, leakage testing, quality comparison and rollback. A user's conversation is not training consent.

## Retention and deletion
Honor source deletion and tenant data lifecycle policies. Remove or tombstone derived chunks and embeddings when source access is revoked or retention expires. Keep minimal audit evidence that a deletion occurred without retaining deleted content. Cache keys must include tenant, audience and index version.

## Metrics
Track freshness lag, indexing coverage, parser errors, secret-scan findings, retrieval precision/recall, citation correctness, abstention quality, tenant leakage, unsafe-action refusal, answer usefulness, correction turnaround and regression rate.


## Implemented approval path
Platform corrections use `POST /api/v1/knowledge-base/platform/corrections` to create an unpublished internal draft with a source reference and evidence summary. A different Root Superadmin must call `POST /api/v1/knowledge-base/platform/corrections/{id}/approve`; the author cannot approve their own candidate. Submission and approval are audited. Only published platform articles are eligible for AI retrieval. Raw chats and unverified tickets are never auto-promoted.
