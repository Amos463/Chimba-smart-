#!/usr/bin/env bash
set -euo pipefail
if [ "$#" -ne 2 ]; then
  echo "Usage: $0 BACKUP.dump DESTINATION_DATABASE_URL" >&2
  exit 2
fi
backup="$1"
destination="$2"
if { [[ -n "${HOSTNAME:-}" ]] && [[ "$destination" == *"$HOSTNAME"* ]]; } \
  || [[ "$destination" == *"prod"* ]]; then
  echo "Refusing destination that appears to reference a live host" >&2
  exit 2
fi
case "$destination" in
  postgresql+psycopg://*) destination_url="postgresql://${destination#postgresql+psycopg://}" ;;
  *) destination_url="$destination" ;;
esac
if ! psql --dbname="$destination_url" -v ON_ERROR_STOP=1 -c "SELECT 1" >/dev/null 2>&1; then
  mapfile -t create_database_args < <(python - "$destination_url" <<'PY'
from urllib.parse import unquote, urlsplit, urlunsplit
import sys

url = urlsplit(sys.argv[1])
if url.scheme not in ("postgres", "postgresql") or not url.netloc:
    raise SystemExit("Destination must be a PostgreSQL URL with a network host")
database = unquote(url.path.lstrip("/"))
if not database:
    raise SystemExit("Destination PostgreSQL URL must include a database name")
maintenance_url = urlunsplit((url.scheme, url.netloc, "/postgres", url.query, ""))
print(maintenance_url)
print(database)
PY
)
  if [ "${#create_database_args[@]}" -ne 2 ]; then
    echo "Could not derive a safe maintenance connection and database name" >&2
    exit 2
  fi
  createdb --maintenance-db="${create_database_args[0]}" "${create_database_args[1]}"
fi
pg_restore --clean --if-exists --no-owner --dbname="$destination_url" "$backup"
psql --dbname="$destination_url" -v ON_ERROR_STOP=1 -c "SELECT 1"
