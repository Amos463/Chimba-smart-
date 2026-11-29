#!/usr/bin/env bash
# Lightweight Codespaces gate. Heavy engine libraries, Docker, Chromium and Android
# are deliberately delegated to GitHub Actions to protect the Codespace disk quota.
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT="$ROOT/ChimbaSmart_v0.5.0-rc3"
cd "$PROJECT"
fail(){ printf '\n[STOP] %s\n' "$*" >&2; exit 1; }
command -v python3 >/dev/null || fail 'Python 3 haipo.'
command -v git >/dev/null || fail 'Git haipo.'

FREE_KB="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
FREE_GB="$(( FREE_KB / 1024 / 1024 ))"
if (( FREE_KB < 3 * 1024 * 1024 )); then
  fail "Nafasi huru ni ${FREE_GB} GB; inahitajika angalau 3 GB. Futa build/cache zisizohitajika kabla ya kuendelea."
fi
echo "Disk free: ${FREE_GB} GB (kizingiti >=3 GB)."

BASE_PY=''
if command -v python3.12 >/dev/null 2>&1; then BASE_PY="$(command -v python3.12)";
elif [[ "$(python3 -c 'import sys; print(sys.version_info.minor)' 2>/dev/null || true)" == '12' ]]; then BASE_PY="$(command -v python3)";
else fail 'Python 3.12 inahitajika kwa environment inayolingana na CI; Android/engine builds hazifanywi hapa.'; fi
if [[ ! -x "$PROJECT/.venv-release/bin/python" ]] || [[ "$("$PROJECT/.venv-release/bin/python" -c 'import sys; print(sys.version_info.minor)' 2>/dev/null || true)" != '12' ]]; then
  rm -rf "$PROJECT/.venv-release"
  "$BASE_PY" -m venv "$PROJECT/.venv-release"
fi
PY="$PROJECT/.venv-release/bin/python"
export PYTHONUNBUFFERED=1 ENV=dev AUTO_CREATE_TABLES=1
export DATABASE_URL="sqlite:///$PROJECT/.codespaces-check.sqlite"
trap 'rm -f "$PROJECT/.codespaces-check.sqlite"' EXIT

echo '[1/6] Install core backend requirements only (no GemPy/LoopStructural/pyGIMLi). '
"$PY" -m pip install --upgrade pip
"$PY" -m pip install -r backend/requirements.txt

echo '[2/6] Python compile check'
"$PY" -m compileall -q backend/app backend/migrations backend/tests

echo '[3/6] Backend + built-in geospatial/resource tests'
(cd backend && "$PY" -m pytest -q)

echo '[4/6] Fresh SQLite migrations and metadata consistency'
MIGRATION_DB="$(mktemp "${TMPDIR:-/tmp}/chimbasmart-migration.XXXXXX.db")"
trap 'rm -f "$MIGRATION_DB" "$PROJECT/.codespaces-check.sqlite"' EXIT
(cd backend && DATABASE_URL="sqlite:///$MIGRATION_DB" AUTO_CREATE_TABLES=0 "$PY" -m alembic upgrade head && DATABASE_URL="sqlite:///$MIGRATION_DB" AUTO_CREATE_TABLES=0 "$PY" -m alembic check)

echo '[5/6] Shell syntax'
for f in "$ROOT"/RUN_CHIMBASMART_CODESPACES.sh "$PROJECT"/scripts/*.sh; do bash -n "$f"; done

echo '[6/6] Resource usage after tests'
df -h "$ROOT"
echo 'CODESPACES PYTHON GATE PASSED. Engine real-library CI, Docker, PWA Chromium e2e and Android APK/AAB are intentionally delegated to GitHub Actions.'
echo 'Usisukume bado ikiwa tests zimefeli. Push ya branch yako itawasha workflows za GitHub Actions.'
