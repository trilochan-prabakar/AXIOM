# AnswerPatch V3 Acceptance Checklist

V3 is the production-oriented engineering release built on the completed V1 and V2 application. This checklist is a release gate, not a list of claimed capabilities. A checkbox is completed only when implementation, automated tests and CI evidence exist.

## Baseline audited on 2026-12-30

- `main` is at V2.0.0 commit `3efb0aaf742850097998bb83cf4ce3b13f7f74a1`.
- V1 and V2 are retained as compatibility requirements.
- Persistence is implemented directly with `sqlite3`; there is no SQLAlchemy engine/session abstraction or Alembic migration history.
- The HTTP API creates process-global engines and has no authentication, authorization, tenant/workspace scoping, or rate limiting.
- Document ingestion accepts TXT, Markdown, PDF and DOCX with a 25 MiB limit; OCR, content normalization policy, parser isolation and robust large-file streaming are absent.
- Maintenance and repair run synchronously in request handlers; no durable background-job lifecycle or retry/recovery mechanism exists.
- The existing CI runs pytest, a demo, two evaluations, Compose validation and a Docker image build. It does not exercise PostgreSQL, migrations, multi-tenant isolation, concurrency, security abuse cases, backup/restore, or a production Compose deployment.
- The V2 audit chain is stored in the same database; independent external checkpoints are not implemented.

## Release gates

### 1. Persistence and migrations
- [ ] SQLAlchemy 2.x persistence layer with explicit session/transaction boundaries.
- [ ] PostgreSQL is a supported production backend; SQLite remains supported for local/single-user compatibility.
- [ ] Alembic migrations create and upgrade the complete schema from an empty database.
- [ ] Existing SQLite V1/V2 data can be upgraded without loss; migration is repeatable and rollback limitations are documented.
- [ ] Tenant/workspace ownership is enforced by database queries and constraints, not UI filtering.
- [ ] Concurrent writes and version-number allocation are safe under PostgreSQL transactions.
- [ ] Backup and restore commands are tested against a real database instance.

### 2. Identity, access and application security
- [ ] Authentication has secure password/session or token handling, configurable bootstrap administration, and secret rotation guidance.
- [ ] RBAC is enforced server-side for workspace membership and administrative actions.
- [ ] Cross-workspace access is denied for every source, answer, claim, evidence, audit and job endpoint.
- [ ] Request schemas reject invalid, oversized and unexpected input; API rate limits are configurable.
- [ ] CORS, trusted hosts, proxy headers, cookie flags and production debug settings are explicit and safe by default.
- [ ] Uploaded files are bounded, normalized, type-checked by content, stored outside executable paths and processed defensively.
- [ ] Prompt-injection boundaries treat document contents and retrieved evidence as untrusted data.
- [ ] Security tests cover authentication bypass, privilege escalation, IDOR/tenant escape, upload abuse and injection cases.

### 3. Document and evidence pipeline
- [ ] PDF/DOCX extraction is robust, bounded and deterministic; OCR is optional, explicit and observable.
- [ ] Normalization and source-version comparison preserve original bytes/text and record normalized-content hashes separately.
- [ ] Large documents are processed incrementally with limits on pages, characters, chunks and processing time.
- [ ] Parser failures are isolated and recorded without partial source-version commits.
- [ ] Evidence provenance always points to immutable source-version snapshots.

### 4. Claim/evidence reasoning
- [ ] Provider interfaces are explicit, configurable and timeout/retry bounded.
- [ ] NLI model and calibration metadata are recorded with decisions; lexical fallback never claims semantic entailment.
- [ ] Evidence group semantics remain conservative for alternatives, joint support, contradiction and contextual evidence.
- [ ] Repairs cannot commit without current-source rechecks, sufficient evidence, authorization and explicit approval.
- [ ] Uncertain, conflicting or unsupported claims remain unresolved; no unsupported repair is generated or committed.
- [ ] V1/V2 behavior and history remain readable and preserved.

### 5. Jobs, reliability and operations
- [ ] Long-running ingestion, revalidation and repair-proposal work runs through durable background jobs.
- [ ] Jobs have explicit states, idempotency keys, bounded retries, failure records and safe restart recovery.
- [ ] Structured logs carry request, workspace, actor and job correlation identifiers without logging secrets or document contents by default.
- [ ] Liveness/readiness checks distinguish process health from database/provider/job-queue readiness.
- [ ] Metrics expose request latency, job outcomes, queue depth and processing failures without sensitive labels.
- [ ] Audit-chain verification supports externally stored signed/checkpointed digests.
- [ ] Backup, restore, upgrade and disaster-recovery procedures are documented and exercised.

### 6. Validation and release evidence
- [ ] Existing V1 and V2 tests remain intact and pass without weakened assertions.
- [ ] Unit, API, integration, UI smoke and end-to-end coverage includes PostgreSQL and SQLite.
- [ ] Multi-user isolation, RBAC, concurrent writes, retry/restart and fault-injection tests pass.
- [ ] Security regression tests pass.
- [ ] Performance tests publish reproducible workload, environment and measured results.
- [ ] Evaluation includes labelled source-evolution cases, selective-vs-full baselines and transparent limitations.
- [ ] CI starts PostgreSQL and the job broker, runs migrations, executes tests and validates the production Compose stack.
- [ ] Docker images build as non-root, use health checks, pin/track dependencies and do not bake secrets into layers.

### 7. Documentation and release
- [ ] V3 architecture and migration design are documented.
- [ ] Deployment, configuration, secret management, operations, backup/restore and security guides are complete.
- [ ] V3 release notes distinguish implemented functionality from optional integrations and known limitations.
- [ ] V3 acceptance checklist is fully evidenced before merge.
- [ ] V3 is merged into `main` only after required CI checks pass; V1/V2 release artifacts and compatibility are preserved.

## Implementation policy

Prefer incremental, reversible changes. Do not replace the V1/V2 domain logic wholesale to introduce infrastructure. Keep SQLite as the low-friction default for existing local workflows, while making PostgreSQL the recommended multi-user deployment backend. Do not mark a gate complete based only on documentation, mocks, or a successful container build.
