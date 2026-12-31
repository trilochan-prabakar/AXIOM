# V3 operations and recovery

## Database backup

The PostgreSQL volume is persistent, but persistence is not a backup. Create regular logical backups and store them outside the host and outside the Docker volume:

```bash
scripts/backup_postgres.sh answerpatch-$(date -u +%Y%m%dT%H%M%SZ).dump
```

Encrypt the backup at rest and restrict access. Retain multiple recovery points. Do not place database dumps in the public repository.

## Restore drill

A restore must be tested on a separate database or isolated deployment before it is relied on. The guarded helper stops API and worker processes and requires explicit confirmation: `CONFIRM_RESTORE=YES scripts/restore_postgres.sh answerpatch.dump`.

```bash
createdb -h localhost -U answerpatch answerpatch_restore
pg_restore -h localhost -U answerpatch -d answerpatch_restore --clean --if-exists answerpatch.dump
```

Verify the migration version with `alembic current`, inspect users/workspaces/document counts, and run a read-only API smoke test against the restored instance. The exact restore target and credentials depend on the operator's PostgreSQL environment.

## Upgrade

1. Take and verify a backup.
2. Review the release notes and migration scripts.
3. Pull the reviewed release commit.
4. Run `docker compose up --build -d`; the API container applies Alembic migrations before serving requests.
5. Check `docker compose ps`, `docker compose logs api worker`, `GET /live` (process liveness) and `GET /ready` (database readiness).
6. Run authenticated workspace/document/answer smoke tests.

Downgrades are not a routine recovery method. Restore a verified backup when a migration must be rolled back.

## Request tracing and health

Every API response includes an `X-Request-ID`. Supply a safe caller-generated value (1–64 letters, digits, dots, underscores or hyphens) to correlate a request across the caller and API logs; otherwise the API generates one. API request logs are single-line JSON and include request ID, method, path, status code, elapsed milliseconds and peer IP. They intentionally omit query strings, request bodies, bearer tokens and document contents. Use `/live` for process liveness and `/ready` for database readiness; `/v3/health` remains a compatibility alias for readiness.

## Prometheus metrics

Set `ANSWERPATCH_METRICS_ENABLED=true` to enable the opt-in `/metrics` endpoint. It exports per-process request counters by HTTP method, normalized route template and status code, plus request-duration histograms and database-backed job counts by lifecycle status (`queued`, `running`, `completed`, `failed`). It deliberately omits request IDs, client IPs, workspace/user identifiers, query strings and payloads to avoid sensitive data and unbounded label cardinality. The endpoint is disabled by default; keep it on a private network or restrict scraping at the reverse proxy. Metrics are process-local and reset when the API process restarts. The job gauges are queried from PostgreSQL at scrape time, so they reflect the shared queue across API replicas.

## Worker recovery

Uploads are staged in the dedicated `answerpatch-uploads` volume and represented by durable PostgreSQL jobs. The worker extracts the file in a disposable parser process and commits the document version and audit event together. Staged bytes are deleted after the job becomes completed or terminally failed; queued/retrying jobs retain their input. Immutable extracted text and its SHA-256 content hash remain in the document version; raw uploaded binary bytes are not retained after ingestion. Monitor upload-volume capacity and include the volume in the deployment's storage lifecycle policy.\n\nThe worker uses database-backed leases. On startup and during polling it recovers expired running-job leases. Jobs retry with bounded exponential backoff and become terminally failed after their configured attempt limit. Inspect `GET /v3/workspaces/{workspace_id}/jobs/{job_id}` and worker logs. Do not manually reset a running job until its lease expiry and worker state are understood.

## Document parser boundary

The V3 upload path enforces the 25 MiB source-file limit, a 100-page PDF limit, a 2,000,000-character extracted-text limit, a 2,000-evidence-chunk per-version cap, and bounded DOCX ZIP metadata (member count, per-member/aggregate expanded size, compression ratio, duplicate names, unsafe paths and encrypted entries). PDF/DOCX parsing now runs in a disposable spawned child process, with a 30-second parent-enforced wall-clock deadline. On POSIX systems the child also receives a 15-second CPU limit, a 1 GiB address-space limit and a 32-descriptor limit; timed-out children are terminated and then killed if necessary. Non-POSIX systems retain process isolation and the wall-clock deadline but require operator-provided OS limits for CPU/memory. This is a process/resource boundary, not a complete security sandbox: the child runs under the same OS identity and can access the same filesystem/network namespace. For hostile multi-tenant deployments, run the API in a restricted container and consider a dedicated no-network parser service with a read-only input mount.

## Security incidents

- Revoke affected sessions by logging them out; for broad compromise, disable affected users in the database and rotate deployment secrets.
- Rotate the PostgreSQL password using the database operator's credential procedure and update the secret manager/Compose environment in a coordinated change.
- Preserve logs and database snapshots before remediation.
- Do not include bearer tokens, passwords, provider keys, or document contents in tickets or logs.

## Current operational gaps

Automated scheduled backups, tested point-in-time recovery, signed external audit checkpoints, job/queue metrics, centralized alerting, and automated secret rotation are not included yet. Operators must supply these controls before production internet exposure.
