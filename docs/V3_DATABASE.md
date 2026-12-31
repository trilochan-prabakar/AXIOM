# V3 persistence foundation

## Current implementation boundary

V3 introduces SQLAlchemy 2.x declarative mappings and Alembic migrations while retaining the V1/V2 SQLite data-access path for compatibility. The ORM schema maps V1 entities and V2 claim/evidence/audit entities, plus V3 users, sessions, workspaces, memberships, durable jobs and audit checkpoints.

This is an incremental foundation. The legacy V1/V2 engines still use their existing SQLite connection layer; PostgreSQL ORM mappings do not mean every legacy application operation has been migrated to PostgreSQL yet.

## Configuration

- `ANSWERPATCH_DATABASE_URL`: preferred SQLAlchemy URL.
- `ANSWERPATCH_DB`: legacy SQLite path fallback when no SQLAlchemy URL is supplied.
- Supported SQLAlchemy dialects: SQLite and PostgreSQL via psycopg 3.
- SQLite connections enable foreign keys and a 30-second busy timeout.
- PostgreSQL connections use pool pre-ping.

Examples:

```bash
export ANSWERPATCH_DATABASE_URL='sqlite:////var/lib/answerpatch/answerpatch.db'
export ANSWERPATCH_DATABASE_URL='postgresql+psycopg://answerpatch:change-me@db:5432/answerpatch'
```

Do not commit real credentials. Use a secret manager or deployment environment injection.

## Migrations

```bash
alembic upgrade head
alembic current
```

The initial migration creates the V3 schema on a new database. When applied to an existing V1/V2 SQLite database, it creates missing V3 tables and adds nullable workspace ownership columns to existing documents and answers. Existing rows remain unassigned; explicitly assign them to a workspace as part of a controlled deployment migration before multi-user access is enabled.

Back up the database before migration. Downgrade is destructive for V3-only tables and is not a substitute for restoring a verified backup.

## Transaction contract

Use `make_engine`, `make_session_factory` and `session_scope` for V3 ORM services. A session scope commits one complete unit of work and rolls it back on any exception. Do not share SQLAlchemy sessions across threads or background workers.

## Current limitations

- The legacy SQLite V1/V2 engines have not yet been replaced by the ORM repository.
- Workspace ownership columns are nullable to preserve historical records; tenant access must remain disabled for unassigned records until the explicit migration/assignment workflow is implemented.
- PostgreSQL migration is exercised in CI; full application-level PostgreSQL parity remains a later V3 acceptance gate.