# AnswerPatch V3 Acceptance Checklist

V3 is the production-oriented engineering release built on the completed V1 and V2 application. This checklist is a release gate, not a list of claimed capabilities. A checkbox is completed only when implementation, automated tests and CI evidence exist.

## Current V3 engineering state (2026-12-31)

- `main` remains at V2.0.0 commit `3efb0aaf742850097998bb83cf4ce3b13f7f74a1`; all V3 work is isolated on `v3-development`.
- V1/V2 source and their existing SQLite audit implementation are preserved; V2 regression tests are still part of CI.
- V3 has SQLAlchemy 2.x models, explicit transaction helpers, Alembic migrations, PostgreSQL 16 CI, and a tested SQLite V1/V2 migration path.
- The V3-only deployment uses PostgreSQL, bearer sessions, password rotation, one-time bootstrap, invitation tokens, workspace RBAC, configurable host/CORS policy, and configurable per-process authentication rate limiting.
- V3 supports bounded TXT/Markdown/PDF/DOCX ingestion, optional Tesseract OCR, source versioning, evidence chunking, atomic claim extraction, extractive answers, durable revalidation jobs, conservative source rechecks, explicit evidence-checked repair, immutable answer history, and per-workspace hash-chained audit events with optional HMAC-signed checkpoints.
- PostgreSQL CI exercises end-to-end document/answer/revalidation/repair flows, concurrent document version allocation and job idempotency, plus a real `pg_dump`/`pg_restore` round trip.
- Important gaps remain: the legacy V1/V2 domain engines and UI still use SQLite and are not exposed by the V3-only multi-user Compose profile; the separate V3 Streamlit UI uses the authenticated V3 API; V3 answers default to extractive mode with an optional citation-grounded OpenAI-compatible generator and conservative optional NLI validation/calibration; V3 does not yet expose V2 alternative/joint evidence-group management; OCR is optional; complete parser sandboxing, comprehensive file-signature validation, provider fault-injection, shared/distributed rate limiting, performance testing, and external WORM checkpoint anchoring remain incomplete. V3 parsing now uses a disposable child process with a 30-second wall-clock deadline and POSIX CPU/address-space/file-descriptor limits.
- A green CI run validates only the exact commit shown on that run. The checklist below remains the release gate; V3 is not yet declared complete or merged.

## Release gates

### 1. Persistence and migrations
- [x] SQLAlchemy 2.x persistence layer with explicit session/transaction boundaries.
- [x] PostgreSQL is a supported production backend for the V3-only application; SQLite remains supported for local/single-user compatibility.
- [x] Alembic migrations create and upgrade the V3 schema from an empty database.
- [x] Existing SQLite V1/V2 data can be upgraded without loss; migration tests preserve existing rows and document rollback limitations.
- [x] V3 tenant/workspace ownership is enforced by database queries and constraints, not UI filtering.
- [x] Concurrent V3 document version allocation and idempotent job creation are serialized under PostgreSQL transactions.
- [x] PostgreSQL backup and restore are exercised against the CI PostgreSQL service.

### 2. Identity, access and application security
- [x] Authentication has secure password/session handling, token-hash storage, guarded bootstrap, password rotation, and secret guidance.
- [x] RBAC is enforced server-side for workspace membership, invitations and administrative actions.
- [x] Cross-workspace access is denied for V3 document, answer, claim-evidence, audit, invitation, workspace and job endpoints.
- [x] Request schemas reject invalid/oversized/unexpected input; authentication rate limits are configurable.
- [x] CORS and trusted hosts are explicit/configurable; V3 uses bearer headers rather than cookies and does not trust forwarded proxy headers by default.
- [x] Uploads have byte and extracted-text limits; PDF page count is capped; DOCX package member paths, duplicate names, encryption, entry count, expanded size and compression ratio are checked before parsing.
- [x] Parsing is isolated in a disposable child process with a hard wall-clock timeout and POSIX CPU, address-space and file-descriptor limits; complete container/network/filesystem sandboxing and comprehensive file-signature validation remain incomplete.
- [ ] Prompt-injection boundaries treat document contents and retrieved evidence as untrusted data.
- [ ] Security tests cover authentication bypass, privilege escalation, IDOR/tenant escape, upload abuse and injection cases.

### 3. Document and evidence pipeline
- [ ] PDF/DOCX extraction is robust, bounded and deterministic; OCR is optional, explicit and observable.
- [ ] Normalization and source-version comparison preserve original bytes/text and record normalized-content hashes separately.
- [ ] Large documents are processed incrementally with limits on pages, characters, chunks and processing time.
- [x] Parser failures and timeouts are isolated from the API process; document persistence starts only after successful extraction.
- [x] V3 evidence provenance points to immutable source-version snapshots.

### 4. Claim/evidence reasoning
- [ ] Provider interfaces are explicit, configurable and timeout/retry bounded.
- [ ] NLI model and calibration metadata are recorded with decisions; lexical fallback never claims semantic entailment.
- [ ] Evidence group semantics remain conservative for alternatives, joint support, contradiction and contextual evidence.
- [x] V3 repairs require a current-source evidence recheck, editor authorization and an explicit repair request.
- [x] V3 revalidation leaves unsupported claims unresolved and repair refuses text not present in the latest selected source.
- [ ] V1/V2 behavior and history remain readable and preserved.

### 5. Jobs, reliability and operations
- [ ] Long-running ingestion, revalidation and repair-proposal work runs through durable background jobs.
- [x] Durable revalidation jobs have explicit states, idempotency keys, bounded retries, failure records and stale-lease recovery.
- [x] Structured request logs include a validated request ID, method, path, status, duration and peer IP without logging credentials, query strings or document contents; responses return `X-Request-ID`.
- [x] Liveness (`/live`) is separate from database readiness (`/ready`); Compose gates API-dependent services on readiness.
- [x] Opt-in Prometheus metrics expose request counts and latency by normalized route/method/status without sensitive or high-cardinality labels.
- [x] PostgreSQL-backed gauges expose background-job counts by lifecycle state without workspace or actor labels.
- [x] V3 audit-chain verification supports HMAC-signed checkpoints and operator-supplied external references; independent WORM anchoring remains operator-managed.
- [x] Backup/restore procedures are documented and the PostgreSQL dump/restore path is exercised in CI.

### 6. Validation and release evidence
- [x] Existing V1 and V2 tests remain intact and pass without weakened assertions.
- [x] V3 Streamlit surface is separate from V1/V2 and uses bearer-authenticated API calls for login, bootstrap, invitation acceptance, workspace selection/creation, document ingestion, Q&A, answer history, evidence inspection, revalidation jobs, approved repair and audit verification.
- [x] V3 HTTP client tests cover bearer headers, JSON requests, multipart uploads, API errors, bootstrap-token headers and invitation session creation.
- [ ] Full authenticated UI workflow smoke and multi-user browser tests remain pending.
- [x] Request-correlation and liveness/readiness behavior have focused automated API tests.
- [ ] Multi-user isolation, RBAC, concurrent writes, retry/restart and fault-injection tests pass.
- [ ] Security regression tests pass.
- [ ] Performance tests publish reproducible workload, environment and measured results.
- [ ] Evaluation includes labelled source-evolution cases, selective-vs-full baselines and transparent limitations.
- [x] CI starts PostgreSQL, runs migrations, executes tests, exercises PostgreSQL backup/restore and validates the V3 production Compose stack; the durable queue is PostgreSQL-backed, not a separate broker.
- [x] Docker images run as non-root, use Compose health checks, track dependencies and do not bake secrets into layers.

### 7. Documentation and release
- [x] V3 architecture and migration design are documented.
- [x] Deployment, configuration, secret management, operations, backup/restore and security guides are documented.
- [ ] V3 release notes distinguish implemented functionality from optional integrations and known limitations.
- [ ] V3 acceptance checklist is fully evidenced before merge.
- [ ] V3 is merged into `main` only after required CI checks pass; V1/V2 release artifacts and compatibility are preserved.

## Implementation policy

Prefer incremental, reversible changes. Do not replace the V1/V2 domain logic wholesale to introduce infrastructure. Keep SQLite as the low-friction default for existing local workflows, while making PostgreSQL the recommended multi-user deployment backend. Do not mark a gate complete based only on documentation, mocks, or a successful container build.
