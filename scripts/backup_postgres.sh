#!/bin/sh
set -eu
out=${1:-}
if [ -z "$out" ]; then
  echo "Usage: $0 <backup-file.dump>" >&2
  exit 2
fi
mkdir -p "$(dirname "$out")"
umask 077
tmp="${out}.tmp"
trap 'rm -f "$tmp"' EXIT HUP INT TERM
docker compose exec -T db pg_dump -U answerpatch -d answerpatch -Fc > "$tmp"
test -s "$tmp"
mv "$tmp" "$out"
trap - EXIT HUP INT TERM
echo "PostgreSQL backup written to $out"
