#!/bin/sh
set -eu
backup=${1:-}
if [ -z "$backup" ] || [ ! -s "$backup" ]; then
  echo "Usage: CONFIRM_RESTORE=YES $0 <existing-backup-file.dump>" >&2
  exit 2
fi
if [ "${CONFIRM_RESTORE:-}" != "YES" ]; then
  echo "Refusing destructive restore. Set CONFIRM_RESTORE=YES after verifying the backup." >&2
  exit 2
fi
echo "Stopping API and worker before restore..."
docker compose stop api worker
if ! docker compose exec -T db pg_restore -U answerpatch -d answerpatch --clean --if-exists --no-owner < "$backup"; then
  echo "Restore failed. API and worker remain stopped; inspect database state and restore logs." >&2
  exit 1
fi
docker compose start api worker
echo "Restore completed. Verify API readiness and application data."
