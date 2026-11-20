# Independent OneCore AI product architecture

## Strategic boundary
OneCore AI begins as an embedded capability in OneCore Digital Hub but must not become permanently coupled to its identity, tenant schema, billing tables or deployment lifecycle. The future product should be independently operable and usable by developers, hosting customers and organisations outside OneCore Digital Hub.

## Target bounded contexts
1. **AI Product Identity:** independent user accounts, organisations/workspaces, SSO/OIDC, MFA, roles and service identities.
2. **Product Billing:** plans, metering, subscriptions, invoices, entitlements and payment-provider adapters owned by the AI product.
3. **Knowledge Platform:** source connectors, ingestion jobs, parsers, vector + lexical indexes, ACL-aware retrieval, citations, versioning and deletion propagation.
4. **Agent Runtime:** model/provider gateway, prompt registry, tool registry, durable jobs, human approvals, budgets, rate limits and audit.
5. **Developer Intelligence:** repository connectors, code search, API/schema understanding, PR review and test/debug assistants.
6. **Hosting Intelligence:** domain/DNS/SSL/deployment connectors, read-only diagnostics by default and approval-gated changes.
7. **Evaluation and Governance:** curated datasets, regression suites, safety tests, feedback review and model/index release gates.
8. **OneCore Connector:** optional integration adapter to OneCore Digital Hub APIs, using scoped OAuth/service credentials and documented contracts.

## Migration path
- Phase 0: keep current API, UI and worker; define stable internal interfaces and provider/model abstraction.
- Phase 1: isolate AI domain services, knowledge repositories and usage metering behind interfaces; no direct dependency on OneCore business tables from the worker.
- Phase 2: move knowledge ingestion/index/evaluation into independently deployable services using API-mediated contracts; preserve current user experience.
- Phase 3: introduce independent AI identity and billing; offer OneCore SSO/connector as an optional identity and data integration, not a requirement.
- Phase 4: separate product deployment, domains, support operations and provider credentials; migrate tenants/workspaces with explicit consent and audited data export/import.
- Phase 5: make OneCore connector optional and validate standalone customer onboarding, billing, support, security and recovery.

## Stable contracts
Use versioned APIs and event contracts for workspace identity, entitlement checks, knowledge source registration, index status, chat completion, tool execution, approvals, audit events and usage metering. Do not share database tables across products as an integration contract.

## Non-negotiable separation
- No AI worker database credentials for OneCore production DB.
- No hard dependency on OneCore organisation IDs as the only identity namespace; use product workspace IDs and explicit external mappings.
- No assumption that OneCore subscriptions authorize standalone AI product usage.
- No tenant content copied into global AI corpus without explicit authorization.
- No silent migration of private conversations, uploaded files, prompts or knowledge.
- OneCore Digital Hub remains an optional connector with least-privilege scopes and revocation.

## Current-state boundary
The current AI platform API explicitly identifies itself as not yet a standalone product. This document is a target architecture, not a claim that product separation has been completed.


## Code-level adapter seams
`apps/api/app/services/onecore_ai_contracts.py` defines typed ports for principal resolution/authorization, entitlement checks, knowledge search, integrations and usage billing. The current OneCore API remains the host adapter; these protocols are boundaries for later standalone identity and billing implementations, not a completed product extraction.
