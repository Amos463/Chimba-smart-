#!/usr/bin/env bash
set -euo pipefail
: "${DATABASE_URL:?Set DATABASE_URL}"
: "${BACKUP_DIR:?Set BACKUP_DIR}"
umask 077
mkdir -p "$BACKUP_DIR"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
temporary_file="$(mktemp "$BACKUP_DIR/.chimbasmart-${stamp}.XXXXXX")"
suffix="${temporary_file##*.}"
file="$BACKUP_DIR/chimbasmart-${stamp}-${suffix}.dump"
case "$DATABASE_URL" in
  postgresql+psycopg://*) database_url="postgresql://${DATABASE_URL#postgresql+psycopg://}" ;;
  *) database_url="$DATABASE_URL" ;;
esac
trap 'rm -f -- "$temporary_file"' EXIT
pg_dump --format=custom --no-owner --dbname="$database_url" > "$temporary_file"
pg_restore --list "$temporary_file" >/dev/null
mv --no-clobber -- "$temporary_file" "$file"
if [ -e "$temporary_file" ]; then
  echo "Backup destination already exists; refusing to overwrite it" >&2
  exit 1
fi
trap - EXIT
printf '%s\n' "$file"
