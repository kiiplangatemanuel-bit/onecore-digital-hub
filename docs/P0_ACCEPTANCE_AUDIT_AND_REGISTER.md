# OneCore P0 Acceptance Audit and Central Completion Register

**Audit date:** 2026-12-16  
**Target branch:** `integration/p0-reconciliation-2026-12-16`  
**Baseline integration HEAD:** `0ccc41ccbc5b5c6b5022e335ead05eca45c62e5b`  
**Main HEAD at audit:** `3a3174028242d950055e9045904efe9a943f7b4b`  
**Overall P0 status:** **BLOCKED — implementation corrections are not acceptance evidence.**

## 1. Repository and branch integrity

| Item | Verified state | Evidence |
|---|---|---|
| Repository | `kiiplangatemanuel-bit/onecore-digital-hub` | Connected GitHub repository lookup |
| Default branch | `main` | GitHub repository metadata |
| `main` HEAD | `3a3174028242d950055e9045904efe9a943f7b4b` | GitHub branch API |
| PR #529 | Merged into `main` | Merge commit `3a3174028242d950055e9045904efe9a943f7b4b` |
| Integration branch | Exists | GitHub branch API |
| Integration baseline HEAD | `0ccc41ccbc5b5c6b5022e335ead05eca45c62e5b` | GitHub branch API |
| PR #530 | Merged into integration branch | Merge commit `47f75c0a4b4f71a75f24ac35cd6a0e4f1178dc7` |
| Integration branch protection | Not enabled in GitHub branch metadata | Branch API reports `protected: false`; no settings changed |

The correction commit is limited to the existing integration branch. No merge into `main` is authorized by this register.

## 2. Confirmed migration findings

1. `apps/api/migrations/versions/0172_transcript_integrity.py` contains an unmatched closing brace after the `downgrade()` function. This is a Python syntax defect and prevents normal module compilation/import.
2. The existing `apps/api/tests/test_alembic_revision_heads.py` asserted that `0171_education_student_lifecycle` was the sole head. The branch contains subsequent graduation/transcript merge and lifecycle migrations through `0176_transcript_composite_index`; the old expected-head assertion was stale.
3. The graduation and transcript migration branches are intended to merge through `0172_merge_graduation_transcript_integrity`, followed by `0173` through `0176`.
4. The existing test suite had source-text assertions but did not comprehensively compile and import every migration module.

The syntax correction is deliberately one character only. No schema operation, migration revision identifier, dependency, or downgrade behavior is changed.

## 3. Correction and regression coverage

| Requirement | Implementation | Acceptance evidence required | Status |
|---|---|---|---|
| Remove stray brace from 0172 transcript migration | Minimal syntax-only edit | Python compile and module import | **Changed; execution not yet verified** |
| Compile every migration | New migration-integrity regression test | Test suite passes for all migration files | **Added; not run here** |
| Import every migration | New migration-integrity regression test | Every module imports with required API dependencies | **Added; not run here** |
| Detect duplicate revision IDs | AST metadata test | No duplicate revision identifiers | **Added; not run here** |
| Validate down_revision and depends_on references | AST literal parsing, including multiline tuples | All referenced revisions exist | **Added; not run here** |
| Detect multiple heads | Graph test and Alembic ScriptDirectory assertion | Exactly one head: `0176_transcript_composite_index` | **Updated; not run here** |
| Detect dependency cycles | Directed graph traversal | No cycles | **Added; not run here** |
| Validate upgrade/downgrade definitions | AST and import checks | Every migration exposes callable upgrade and downgrade functions | **Added; not run here** |
| Verify graduation/transcript merge chain | Explicit Alembic revision assertions | Both 0172 branches merge and chain through 0176 | **Added; not run here** |

## 4. P0 acceptance register

| P0 domain | Required acceptance criteria | Current status |
|---|---|---|
| Migration syntax and imports | All migration files compile and import | **BLOCKED — correction committed; execution pending** |
| Migration graph | Unique IDs, valid dependencies, no cycles, one Alembic head | **NOT RUN** |
| PostgreSQL migration | Clean PostgreSQL 17 upgrade to head | **NOT RUN** |
| PostgreSQL rollback | Full downgrade and re-upgrade on disposable database; data-preserving downgrade guards verified | **NOT RUN** |
| Backend tests | Full pytest suite passes | **NOT RUN** |
| Frontend tests | Canonical root and deployed frontend tests pass | **NOT RUN** |
| TypeScript and ESLint | Both canonical root and `apps/web` checks pass | **NOT RUN** |
| Frontend builds | Both canonical root and `apps/web` production builds pass | **NOT RUN** |
| Tenant and branch isolation | PostgreSQL RLS, negative cross-tenant and cross-branch tests pass | **NOT RUN** |
| Privileged access and MFA | Superadmin/platform authorization, MFA, and ordinary-user denial tests pass | **NOT RUN** |
| Audit integrity | Append-only audit and least-privilege database controls pass | **NOT RUN** |
| Backup and restore | Disposable PostgreSQL backup, checksum verification, and isolated restore pass | **NOT RUN** |
| API readiness and live integration | API starts on migrated disposable database; readiness and live frontend-to-API smoke tests pass | **NOT RUN** |
| CI evidence | Backend and frontend hosted jobs execute all steps and pass with retained logs | **BLOCKED — latest observed jobs failed before steps were created** |
| Production safety | No production database changes, destructive data operations, or deployment | **PRESERVED — no such action taken in this correction** |

## 5. CI and free execution environment

The repository already contains a no-purchase CI path:

- `.github/workflows/backend-ci.yml` provisions an ephemeral PostgreSQL 17 service and defines dependency installation, clean migration, downgrade/re-upgrade, backend pytest, backup/restore rehearsal, API smoke checks, and live API integration tests.
- `.github/workflows/ci.yml` defines Bun installation, lint, TypeScript checks, builds, route smoke checks, and frontend tests for both `apps/web` and the canonical root frontend.

Observed Actions runs for baseline integration HEAD `0ccc41ccbc5b5c6b5022e335ead05eca45c62e5b`:

| Workflow | Run ID | Result | Job evidence |
|---|---:|---|---|
| OneCore Backend CI | `49850323634` | Failure | Job had no steps |
| OneCore Digital Hub Frontend CI | `49850323679` | Failure | Job had no steps |
| OneCore Runner Allocation Probe | `49850323855` | Failure | Job had no steps |

The GitHub Actions Jobs API returned empty `steps` arrays for these runs. Therefore these results are runner/job-allocation failures, not test failures and not test passes. Recheck the new commit's workflow runs and retain downloadable logs when jobs are actually created.

No local PostgreSQL, dependency installation, pytest, Alembic upgrade, frontend test, lint, or TypeScript execution is claimed by this audit.

## 6. Required evidence before P0 acceptance

P0 remains blocked until all of the following are attached to this register:

1. Successful Python compilation and import of every migration.
2. Passing migration graph regression tests and `alembic heads` showing exactly one head.
3. Successful `alembic upgrade head` against a disposable PostgreSQL 17 database.
4. Successful full downgrade and re-upgrade against that disposable database, including downgrade data guards.
5. Full backend pytest success.
6. Frontend lint, TypeScript, build, and test success for canonical and deployed frontend sources.
7. Passing PostgreSQL tenant/branch RLS and privileged-access security tests.
8. Passing backup/restore and API readiness/live integration checks.
9. Successful GitHub Actions runs with executable steps and retained logs.
10. Formal owner review and approval of this register.

## 7. Safety and release controls

- Keep `main`, PR #529, PR #530, and all pre-existing branches/commits intact.
- Do not merge integration into `main` before formal P0 acceptance.
- Keep Vercel production deployment paused.
- Do not run migrations, resets, truncations, or cleanup against production.
- Preserve the Superadmin account, authentication credentials, platform role, permissions, and essential tenant configuration.
- Do not purchase Render PostgreSQL, staging, compute, or subscriptions under this authorization.
- Use only disposable PostgreSQL environments for destructive migration round-trip tests.
- Do not begin P1 until P0 is formally accepted.

**Decision:** The limited P0 correction work is authorized. P0 acceptance is not granted by this commit; every unexecuted check remains NOT RUN or BLOCKED.


## 8. Execution update — 2026-12-16

**Correction commit:** `e3258a869459b489aa796cde9fb8affc629ea094`

### Verified CI results

| Check | Run / job | Result | Evidence |
|---|---|---|---|
| Hosted runner allocation | Run `49879723193` | **PASS** | Runner probe completed successfully with steps |
| Backend dependencies and isolated PostgreSQL provisioning | Run `49879722748` | **PASS** | Dependency installation and disposable PostgreSQL 17 setup completed |
| Alembic single-head check and clean upgrade | Run `49879722748` | **PASS** | CI step “Require one Alembic head and upgrade clean PostgreSQL to it” succeeded |
| Full PostgreSQL downgrade and re-upgrade | Run `49879722748` | **PASS** | CI step “Verify complete PostgreSQL downgrade and re-upgrade on disposable CI database” succeeded |
| Backend pytest collection and suite | Run `49879722748` | **FAIL** | Collection stopped with `IndentationError: unexpected indent` in existing `apps/api/tests/test_education_student_lifecycle.py:15` |
| Frontend lint | Run `49879722851` | **FAIL** | ESLint reported 4,359 problems: 4,336 errors and 23 warnings; many errors are Prettier formatting violations |
| Frontend type-check, builds and tests | Run `49879722851` | **NOT RUN** | Skipped after lint failed |

### Newly confirmed blockers

1. The backend suite cannot complete collection because `apps/api/tests/test_education_student_lifecycle.py` contains malformed, indented statements at module scope. Inspection also found an incomplete cross-branch assertion block. This file was not modified by correction commit `e3258a8`; repair requires a separately approved test-file change.
2. Frontend lint is a broad existing baseline issue. The workflow stopped at lint, so TypeScript, production builds, route smoke checks and frontend tests did not execute. No frontend files were changed.
3. The new migration-integrity tests were not reached by pytest because collection stopped on the malformed existing test module. Their runtime result remains NOT RUN.
4. PostgreSQL clean upgrade and full downgrade/re-upgrade are now verified on the disposable PostgreSQL 17 CI service. This does not replace backend pytest, backup/restore, API smoke or tenant-isolation acceptance.

### Updated release decision

P0 remains **BLOCKED**. The migration syntax correction is present, and the PostgreSQL migration round-trip passed. Backend pytest, frontend lint/type/build/tests, backup/restore, API smoke and tenant/security acceptance remain incomplete or failed.

No production database, Superadmin account, production deployment, or paid infrastructure was changed as part of these checks. Do not merge into `main` or begin P1.


## 9. Execution update — 2026-12-17 (integration HEAD ee3d74619c22df3fa6fa42d0790b86901f297274)

This update supersedes earlier statements that backend pytest had not executed or stopped at collection. The lifecycle collection repair merged in PR #532; the full backend suite now executes, but it does not pass.

| Gate | Run / job | Observed result | Interpretation |
|---|---|---|---|
| Runner allocation | Run 49973217835 | PASS | Hosted runner completed its probe steps. |
| PostgreSQL 17 service and dependencies | Run 49973217826 / job 154036272412 | PASS | Disposable PostgreSQL service and backend dependencies provisioned. |
| Alembic one-head check and clean upgrade | Run 49973217826 / job 154036272412 | PASS | Migration step succeeded on disposable PostgreSQL 17. |
| Full PostgreSQL downgrade/re-upgrade | Run 49973217826 / job 154036272412 | PASS | Disposable database round-trip succeeded. |
| Full backend pytest | Run 49973217826 / job 154036272412 | FAIL | 206 failed, 1,874 passed, 17 warnings in 105.64s. This is a completed test run, not a collection failure. |
| Education lifecycle tests | Same backend job | FAIL | Four failures remain in `test_education_student_lifecycle.py`: stale/mismatched transcript digest helper reference, self-service permission source assertion, graduation eligibility fixture/contract mismatch, and finance approval assertion. |
| Frontend lint | Run 49973217766 / job 154036401537 | FAIL | 4,359 problems: 4,336 errors and 23 warnings. The visible output is dominated by Prettier formatting violations. |
| Frontend TypeScript/build/route smoke/unit tests | Same frontend job | NOT RUN | Skipped because lint failed. Canonical root frontend checks were also skipped. |
| AI knowledge focused tests | Run 49973217993 / job 154036302458 | PASS | 22 focused tests passed. |
| AI retrieval regression | Same AI job | PASS | 6 of 6 retrieval cases passed. |
| AI knowledge-index artifact commit | Same AI job | FAIL | The workflow tried to stage `apps/api/app/data/onecore_knowledge_index.json.gz`, but `apps/api/.gitignore` intentionally ignores `data/`; `git add` exited 1. The runtime operations guide confirms the compressed index must be packaged with the API image. |
| Backup/restore, API smoke, live frontend/API integration | Backend job | SKIPPED | Backend pytest failure stopped subsequent steps. |
| Production DB, Superadmin, Vercel | Not touched | PRESERVED | No production mutation or deployment was performed. |

### New corrective action

On branch `fix/p0-ci-evidence-reconciliation-2026-12-17`, commit `c0857025dc0b1d612336f6526fa06e05a846182c` changes only `.github/workflows/onecore-ai-knowledge-index.yml`: it stages generated module dossiers normally and force-adds only the exact generated, redacted knowledge-index artifact. It does not unignore or force-add the rest of `apps/api/app/data/`. The crawler excludes data/private directories and common credential files and redacts common secret patterns. This workflow correction is **pending a new successful Actions run** and is not yet accepted.

### Updated decision

P0 remains **BLOCKED**. Migration round-trip and the focused AI knowledge checks passed, but the full backend suite has 206 failures, frontend lint fails, later frontend gates did not run, backup/restore and API smoke did not run, and the index-artifact workflow correction is awaiting verification. No P1 work is authorized by this evidence update.


## 10. Follow-up verification — 2026-12-17

The knowledge-index workflow correction is no longer pending:

- Workflow run `49976285033`: **SUCCESS**.
- Focused knowledge tests: **22/22 PASS**.
- Retrieval regression: **6/6 PASS**.
- Generated compressed index and 21 module dossiers were committed by the workflow as commit `678419033fa98344bbc4dfcddbead978396bf128`.
- The committed compressed index is 3,454,171 bytes at `apps/api/app/data/onecore_knowledge_index.json.gz`.
- The workflow's previously failing artifact-commit step completed successfully. Only the exact generated index is force-added; other ignored `apps/api/app/data/` content remains excluded.

This verifies the repository indexing workflow on the PR branch. It does **not** prove the artifact is present in a deployed API image or that the live API returns citations for that deployed commit; staging/runtime acceptance remains open. P0 remains **BLOCKED** by the full backend suite, frontend lint and unrun downstream acceptance checks.
