# AnswerPatch V3 release notes

V3 is the production-oriented engineering release built on the preserved V1 and V2 application. The in-scope V3 acceptance gates have CI evidence on the `v3-development` branch. The remaining items below are explicit deployment hardening responsibilities or deliberate scope boundaries, not unverified claims of implemented functionality.

## Implemented in V3

- SQLAlchemy persistence and Alembic migrations, with PostgreSQL as the multi-user deployment backend.
- Bearer-session authentication, one-time bootstrap, password rotation, invitations, workspace membership and server-enforced role checks.
- Durable, idempotent PostgreSQL-backed jobs with leases, bounded retries and stale-lease recovery.
- TXT, Markdown, PDF and DOCX uploads staged on a shared persistent volume and extracted by the durable worker in a disposable parser process.
- File-size, page-count, extracted-text and DOCX archive limits; parser wall-clock deadline and POSIX child-process CPU/address-space/file-descriptor limits.
- Immutable document/answer versions, evidence snapshots, conservative claim revalidation, and explicitly editor-approved evidence-checked repairs.
- Per-workspace hash-chained audit events and optional HMAC-signed checkpoints.
- Request IDs, structured request logs, liveness/readiness endpoints and opt-in Prometheus request/job metrics.
- Bounded OpenAI-compatible provider calls with configurable timeout, transient retries, context and response-size limits.
- Hardened Compose API/UI/worker services: non-root execution, dropped Linux capabilities, no-new-privileges, read-only root filesystems, bounded temporary storage and CPU/memory/PID limits.
- A labelled eight-case source-evolution regression fixture compares selective versus full revalidation and publishes a transparent JSON evaluation artifact in CI.
- A reproducible retrieval microbenchmark publishes workload/environment and p50/p95 latency results as a separate CI artifact.
- Separate authenticated V3 Streamlit UI; legacy V1/V2 UI and engines remain outside the V3-only multi-user deployment.

## Optional integrations

- OpenAI-compatible generation is disabled unless explicitly configured; extractive generation remains the default.
- NLI is optional and must be explicitly configured with a reviewed model; lexical fallback does not claim semantic entailment.
- OCR is optional, disabled by default, and requires the OCR build option plus Tesseract.
- HMAC audit checkpoints require an operator-managed signing key. External WORM storage is not provided by the application.

## Known limitations and deployment responsibilities

- The parser child shares the API container's identity, filesystem and network namespace; this is not a complete parser sandbox.
- Uploaded binary bytes are staged only while an ingestion job is queued/running and are deleted after terminal completion; immutable extracted text and its SHA-256 content hash are retained. Separate normalized-content hashes are not persisted.
- Comprehensive file-signature validation and concurrent production-load/performance tests are not part of this release gate. CI includes a focused real-browser Playwright owner/viewer smoke test; broader browser journeys remain future test coverage.
- The V3 reasoning surface does not expose all V2 alternative/joint evidence-group management features.
- Authentication throttling is per API process; multi-replica deployments require a shared gateway-level limiter.
- External immutable audit anchoring, automated backup scheduling, point-in-time recovery and centralized alerting remain operator responsibilities.
- V1/V2 legacy engines and UI continue to use SQLite and are not part of the V3-only multi-user deployment.

See [V3 acceptance](V3_ACCEPTANCE.md), [deployment](V3_DEPLOYMENT.md), and [operations](V3_OPERATIONS.md) for release gates and operational detail.
