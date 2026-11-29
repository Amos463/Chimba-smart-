#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PYTHON="python"
if [ -x "$ROOT/.venv/bin/python" ]; then PYTHON="$ROOT/.venv/bin/python"; fi
echo '[1/9] Python syntax'
"$PYTHON" -m compileall -q backend/app backend/migrations backend/tests
echo '[2/9] Install backend dependencies'
"$PYTHON" -m pip install -r backend/requirements.txt -r backend/requirements-open-source-engines.txt
"$PYTHON" -m pip check
echo '[3/9] Backend tests'
(cd backend && "$PYTHON" -m pytest -q)
echo '[4/9] Alembic migration chain and metadata check on fresh SQLite'
MIGRATION_DB="$(mktemp "${TMPDIR:-/tmp}/chimbasmart-migration-check.XXXXXX.db")"
trap 'rm -f "$MIGRATION_DB"' EXIT
(cd backend && DATABASE_URL="sqlite:///$MIGRATION_DB" AUTO_CREATE_TABLES=0 "$PYTHON" -m alembic upgrade head && DATABASE_URL="sqlite:///$MIGRATION_DB" AUTO_CREATE_TABLES=0 "$PYTHON" -m alembic check)
echo '[5/9] Frontend JavaScript syntax'
node --check frontend/app.js
node --check frontend/field-workflows.js
node --check frontend/sw.js
node --check frontend/capacitor-bridge.js
echo '[6/9] Docker Compose config (no containers started)'
if command -v docker >/dev/null 2>&1; then POSTGRES_PASSWORD='temporary-check-password' JWT_SECRET='temporary-check-secret-at-least-32-characters' docker compose config --quiet; else echo 'Docker haipo; compose config imeachwa.'; fi
echo '[7/9] Engine availability and optional scientific tests'
(cd backend && "$PYTHON" - <<'PY'
from app.engines import ENGINES
for k,e in ENGINES.items(): print(f'{k}: adapter_ready={e.adapter_ready}, library_installed={e.library_installed}, version={e.version}')
PY
)
(cd backend && "$PYTHON" -m pytest -q tests/test_resource_estimation.py tests/test_optional_engines.py)
echo '[8/9] PWA UI smoke in real Chromium (flask + playwright)'
if "$PYTHON" -m pip install -q flask playwright && "$PYTHON" -m playwright install --with-deps chromium >/dev/null 2>&1; then "$PYTHON" frontend/tests/ui-smoke/test_ui.py; else echo 'Chromium/playwright haikusakinishwa; UI smoke imeachwa.'; fi
echo '[9/9] Real-library engine acceptance (GemPy drillhole path, kriging, LoopStructural, pyGIMLi)'
"$PYTHON" -m pip check
(cd backend && "$PYTHON" ../scripts/verify_engines.py --require-all)
echo 'VERIFY COMPLETE — soma matokeo yote; si production certification.'
