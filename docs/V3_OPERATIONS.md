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
5. Check `docker compose ps`, `docker compose logs api worker`, and `GET /v3/health`.
6. Run authenticated workspace/document/answer smoke tests.

Downgrades are not a routine recovery method. Restore a verified backup when a migration must be rolled back.

## Worker recovery

The worker uses database-backed leases. On startup and during polling it recovers expired running-job leases. Jobs retry with bounded exponential backoff and become terminally failed after their configured attempt limit. Inspect `GET /v3/workspaces/{workspace_id}/jobs/{job_id}` and worker logs. Do not manually reset a running job until its lease expiry and worker state are understood.

## Security incidents

- Revoke affected sessions by logging them out; for broad compromise, disable affected users in the database and rotate deployment secrets.
- Rotate the PostgreSQL password using the database operator's credential procedure and update the secret manager/Compose environment in a coordinated change.
- Preserve logs and database snapshots before remediation.
- Do not include bearer tokens, passwords, provider keys, or document contents in tickets or logs.

## Current operational gaps

Automated scheduled backups, tested point-in-time recovery, signed external audit checkpoints, centralized metrics/alerts, and automated secret rotation are not included yet. Operators must supply these controls before production internet exposure.
