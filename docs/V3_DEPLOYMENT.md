# V3 deployment guide

AnswerPatch V3 is the production-oriented multi-user engineering release built on the preserved V1 and V2 application. The `v3-development` branch has passed its in-scope acceptance suite; see [V3 acceptance](V3_ACCEPTANCE.md) and [V3 release notes](V3_RELEASE_NOTES.md) for verified scope and remaining deployment responsibilities. The Compose profile below runs the authenticated V3 API against PostgreSQL, a durable worker, and a separate authenticated multi-workspace Streamlit UI. It deliberately disables the unauthenticated V1/V2 HTTP routes and does not expose the legacy V1/V2 interface.

## Requirements

- Docker Engine and Docker Compose v2.
- A dedicated deployment host and persistent storage for PostgreSQL.
- A strong random PostgreSQL password and one-time bootstrap token.
- TLS termination and network access controls before exposing the API outside localhost.

## Configure secrets

Copy `.env.example` to a private `.env` file in the repository root (do not commit it). Replace placeholders. Use hexadecimal secrets so the PostgreSQL URL remains unambiguous:

```bash
ANSWERPATCH_POSTGRES_PASSWORD=$(openssl rand -hex 32)
ANSWERPATCH_BOOTSTRAP_TOKEN=$(openssl rand -hex 32)
```

Store both values in your deployment secret manager. Restrict file permissions if using `.env`:

```bash
chmod 600 .env
```

Optional NLI validation is available by setting `ANSWERPATCH_DOCKER_NLI=true`, installing the optional NLI dependencies, and explicitly configuring `ANSWERPATCH_NLI_MODEL`; conservative entailment/contradiction thresholds and calibration settings are configurable. NLI scores, method, temperature and calibration status are recorded with claim decisions. Without a configured model, V3 only marks exact normalized evidence matches as supported. Optional scanned-PDF OCR is available by building with `ANSWERPATCH_DOCKER_OCR=true` and setting `ANSWERPATCH_OCR_ENABLED=true`; the image then installs Tesseract and the optional PyMuPDF/Pillow/pytesseract dependencies. OCR is disabled by default. PDF parsing is capped at 100 pages and 25 MiB per file; extracted text is capped at 2,000,000 characters and each source version at 2,000 evidence chunks. Provider calls use a configurable 1–120 second timeout (default 30 seconds), up to three retries for transient failures (default two), a 1 MiB response cap (configurable up to 10 MiB), and a 100,000-character retrieved-evidence context cap. Configure `ANSWERPATCH_LLM_TIMEOUT_SECONDS`, `ANSWERPATCH_LLM_MAX_RETRIES` and `ANSWERPATCH_LLM_MAX_RESPONSE_BYTES` deliberately for the provider and workload. Optional settings include `ANSWERPATCH_API_PORT`, `ANSWERPATCH_WORKER_POLL_SECONDS`, `ANSWERPATCH_ALLOWED_HOSTS`, `ANSWERPATCH_CORS_ORIGINS`, `ANSWERPATCH_AUDIT_SIGNING_KEY`, `ANSWERPATCH_AUDIT_KEY_ID`, `ANSWERPATCH_AUTH_RATE_LIMIT`, `ANSWERPATCH_AUTH_RATE_WINDOW_SECONDS`, `ANSWERPATCH_METRICS_ENABLED` (opt-in; disabled by default), and the OpenAI-compatible provider variables. Authentication, password-change and bootstrap endpoints are rate-limited per source IP in the API process. This in-process limiter is suitable for the single API process in the supplied Compose profile; deployments with multiple API replicas must enforce a shared rate limit at their gateway/reverse proxy. The API binds to loopback by default; place a TLS reverse proxy in front of it and configure firewall rules before remote access. API responses include `X-Request-ID`; structured JSON request logs include request ID, method, normalized route, status, duration and peer IP without request bodies or credentials. Opt-in Prometheus request metrics are available at `/metrics` when `ANSWERPATCH_METRICS_ENABLED=true`; keep this endpoint private. Use `/live` for process liveness and `/ready` for database readiness.

## Start the stack

```bash
docker compose up --build -d
docker compose ps
docker compose logs -f api worker
```

The API container runs `alembic upgrade head` before starting. PostgreSQL health is checked before API startup, and the worker and V3 UI wait for the API readiness check. Containers run as an unprivileged user, drop all Linux capabilities, prohibit privilege escalation, use read-only root filesystems with bounded temporary storage, and have explicit PID, memory and CPU limits. PostgreSQL data is persisted in the `answerpatch-postgres` volume. The V3 UI is available at `http://127.0.0.1:8501` by default; set `ANSWERPATCH_UI_PORT` to change its local port. The UI connects to the internal API service and never receives database credentials.

## One-time bootstrap

The bootstrap endpoint is enabled only when `ANSWERPATCH_BOOTSTRAP_TOKEN` contains at least 32 characters. It permanently closes after the first user is created. The V3 Streamlit UI at `http://127.0.0.1:8501` has a **First-time setup** tab that sends this value in the required `X-Bootstrap-Token` header; alternatively, run it from the deployment host:

```bash
curl --fail-with-body -X POST http://127.0.0.1:8000/v3/bootstrap \
  -H "Content-Type: application/json" \
  -H "X-Bootstrap-Token: $ANSWERPATCH_BOOTSTRAP_TOKEN" \
  -d '{"email":"owner@example.com","password":"replace-with-a-unique-password","workspace_name":"Default"}'
```

The response contains an opaque bearer token. Store it securely; the database stores only its SHA-256 digest. The bootstrap secret is not the user's login password. After initialization, remove `ANSWERPATCH_BOOTSTRAP_TOKEN` from the deployment environment and restart the API; Compose treats the variable as optional, and bootstrap remains permanently closed once an account exists. The UI also provides **Sign in** and **Accept invitation** flows. Workspace owners/admins can create invitation tokens in the Workspace tab; invitees accept them in the UI using their invited email, one-time token and account password.

## API workflow

- `POST /v3/auth/login` — exchange email/password for a bearer token.
- `POST /v3/auth/logout` — revoke the current session.
- `POST /v3/auth/change-password` — change the password and revoke all active sessions; authenticate again afterward.
- `GET /v3/me` — inspect the authenticated user.
- `GET /v3/workspaces` — list workspaces the user belongs to.
- `GET /v3/workspaces/{workspace_id}/members` — list members (admin/owner).
- `POST /v3/workspaces/{workspace_id}/members` — add an existing account with a role.
- `POST /v3/workspaces/{workspace_id}/invitations` — create a one-time, seven-day invitation token for a new or existing account.
- `POST /v3/auth/accept-invitation` — accept an invitation and create/sign in the account; deliver tokens out-of-band.
- `PUT /v3/workspaces/{workspace_id}/members/{user_id}` — change a member role.
- `DELETE /v3/workspaces/{workspace_id}/members/{user_id}` — remove a member; the last owner cannot be removed.
- `POST /v3/workspaces/{workspace_id}/documents` — create a document version from text.
- `POST /v3/workspaces/{workspace_id}/documents/upload` — accept a bounded TXT, Markdown, PDF or DOCX upload and return `202 Accepted` with a durable ingestion job ID; poll `GET /v3/workspaces/{workspace_id}/jobs/{job_id}` for status.
- `GET /v3/workspaces/{workspace_id}/documents` — list documents.
- `GET /v3/workspaces/{workspace_id}/documents/{document_id}/evidence` — inspect versioned evidence chunks.
- `GET /v3/workspaces/{workspace_id}/answers/{answer_id}/claims/{ordinal}/evidence` — inspect claim evidence snapshots.
- `GET /v3/workspaces/{workspace_id}/documents/{document_id}/versions` — list immutable versions.
- `POST /v3/workspaces/{workspace_id}/answers` — create an extractive answer from workspace evidence.
- `GET /v3/workspaces/{workspace_id}/answers/{answer_id}` — read an answer and claim statuses.
- `GET /v3/workspaces/{workspace_id}/answers/{answer_id}/versions` — inspect immutable answer history.
- `GET /v3/workspaces/{workspace_id}/answers/{answer_id}/events` — inspect maintenance events.
- `POST /v3/workspaces/{workspace_id}/answers/{answer_id}/repair` — explicitly approve an evidence-checked repair against the selected document's latest version (editor/owner).
- `POST /v3/workspaces/{workspace_id}/answers/{answer_id}/revalidate` — enqueue revalidation with an idempotency key.
- `GET /v3/workspaces/{workspace_id}/jobs/{job_id}` — inspect job status.
- `GET /v3/workspaces/{workspace_id}/audit/verify` — verify the workspace hash chain.
- `GET /v3/workspaces/{workspace_id}/audit/events` — list audit events (admin/owner).
- `POST /v3/workspaces/{workspace_id}/audit/checkpoints` — create an HMAC-signed chain checkpoint (requires a signing key).
- `GET /v3/workspaces/{workspace_id}/audit/checkpoints/verify` — verify signed checkpoints against the current chain.

All endpoints except health, login and one-time bootstrap require a bearer token. Workspace data endpoints enforce membership server-side. Viewer membership is read-only; member membership is required for document and answer creation or revalidation.

## Operations

```bash
docker compose logs --tail=200 api worker
docker compose restart worker
docker compose down
```

Do not use `docker compose down -v` unless intentionally deleting the database volume. Back up PostgreSQL before upgrades. See [V3 operations](V3_OPERATIONS.md) for backup/restore and incident procedures.

## Current scope and limitations

- The V3 API currently supports workspace invitations, TXT/Markdown/PDF/DOCX document ingestion, immutable source versions, evidence chunking, atomic claim extraction, extractive answers, queued conservative revalidation, explicitly approved evidence-checked repair, immutable answer history and append-only hash-chained workspace audit events. OCR is optional and disabled by default.
- Full V2 claim/evidence-group management is not exposed in the V3-only application surface. Opt-in request/job metrics are implemented. Document parsing uses a disposable resource-limited child process, but this is not a complete filesystem/network sandbox. External WORM audit anchoring remains operator-managed.
- The V1/V2 CLI, UI and domain engines still use their legacy SQLite storage path. The V3 Compose profile blocks legacy HTTP routes; it does not claim PostgreSQL parity for those legacy interfaces.
- Revalidation is conservative: it preserves a claim as supported only when its normalized text is found verbatim in current source evidence. Otherwise it marks the new answer version unresolved. It never invents replacement text.
- Before public exposure, deploy TLS termination and gateway-level/shared rate limiting for multi-replica deployments, configure request-size controls and monitoring, rotate secrets, and establish managed backups, restore drills, alerting and incident response.

Set `ANSWERPATCH_AUDIT_SIGNING_KEY` to a secret of at least 32 characters and preserve previous keys for verification during key rotation. Export checkpoint signatures/hashes to an independent immutable store; the application records an optional external reference but does not itself provide WORM storage.

Use the V3 acceptance checklist as the authoritative release gate.
