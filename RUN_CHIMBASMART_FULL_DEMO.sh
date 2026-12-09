#!/usr/bin/env bash
# ChimbaSmart deterministic demo + all-nine-engine verification + browser video.
# Run from anywhere: bash RUN_CHIMBASMART_FULL_DEMO.sh
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$ROOT/ChimbaSmart_v0.5.0-rc3"
BACKEND="$APP/backend"
FRONTEND="$APP/frontend"
ART="$ROOT/artifacts/demo"
RUNNER="$ROOT/.chimbasmart-demo-runner"
VENV="$ROOT/.venv-demo"
PORT="${CHIMBASMART_DEMO_PORT:-8000}"
BASE_URL="http://127.0.0.1:${PORT}"
USER_NAME="chimbasmart-demo"
USER_PASSWORD="Demo-Only-Change-This-123!"
DB_FILE="$ART/demo.sqlite3"

mkdir -p "$ART" "$RUNNER"
LOG="$ART/full-demo.log"
exec > >(tee -a "$LOG") 2>&1

API_PID=""
cleanup() {
  if [[ -n "$API_PID" ]] && kill -0 "$API_PID" 2>/dev/null; then
    kill "$API_PID" 2>/dev/null || true
    wait "$API_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

echo "=============================================================="
echo " CHIMBASMART — FULL SYNTHETIC DEMO / 9 ENGINE WALKTHROUGH"
echo "=============================================================="
echo "Repository: $ROOT"
echo "App:        $APP"
echo "Artifacts:  $ART"
echo "Started:    $(date -Is)"

[[ -d "$BACKEND/app" && -f "$BACKEND/app/main.py" ]] || {
  echo "ERROR: backend/app/main.py haipo. Hakikisha script iko repository root."
  exit 2
}
[[ -f "$FRONTEND/e2e/engine-ui.spec.cjs" ]] || {
  echo "ERROR: Existing engine-ui.spec.cjs haipo; script haitabuni test nyingine."
  exit 2
}
command -v python3 >/dev/null || { echo "ERROR: python3 haipo"; exit 2; }
command -v node >/dev/null || { echo "ERROR: node haipo"; exit 2; }
command -v npm >/dev/null || { echo "ERROR: npm haipo"; exit 2; }
command -v curl >/dev/null || { echo "ERROR: curl haipo"; exit 2; }

FREE_GB="$(df -BG "$ROOT" | awk 'NR==2 {gsub(/G/,"",$4); print $4}')"
echo "Free disk: ${FREE_GB} GB"
if (( FREE_GB < 4 )); then
  echo "ERROR: Angalau 4 GB free disk inahitajika kwa scientific libraries + Chromium."
  exit 2
fi

# Isolated Python environment: does not alter the Codespaces system Python.
if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV"
fi
PY="$VENV/bin/python"
PIP="$VENV/bin/pip"

echo
echo "[1/8] Installing ChimbaSmart backend + scientific engine dependencies"
"$PY" -m pip install --upgrade pip wheel
"$PIP" install -r "$BACKEND/requirements.txt" \
  -r "$BACKEND/requirements-open-source-engines.txt"

echo
echo "[2/8] Checking engine registry (must not fake unavailable adapters)"
(
  cd "$BACKEND"
  "$PY" - <<'PY'
from app.engines import ENGINES
required = (
    "trend2d", "orientation", "idw", "downhole_composite",
    "resource_block_model", "pykrige", "gempy", "loopstructural", "pygimli",
)
missing = [name for name in required if name not in ENGINES]
not_ready = [name for name in required if name in ENGINES and not ENGINES[name].adapter_ready]
not_installed = [name for name in required if name in ENGINES and not ENGINES[name].library_installed]
for name in required:
    engine = ENGINES.get(name)
    if engine is None:
        print(f"{name}: MISSING")
    else:
        print(f"{name}: adapter_ready={engine.adapter_ready}, "
              f"library_installed={engine.library_installed}, version={engine.version}")
if missing or not_ready or not_installed:
    raise SystemExit(f"ENGINE GATE FAILED: missing={missing}, not_ready={not_ready}, not_installed={not_installed}")
print("NINE-ENGINE REGISTRY GATE: PASS")
PY
)

echo
echo "[3/8] Running repository known-behaviour scientific acceptance cases"
(
  cd "$BACKEND"
  "$PY" ../scripts/verify_engines.py --require-all
  "$PY" -m pytest -q tests/test_optional_engines.py tests/test_resource_estimation.py
)
cp "$BACKEND/engine-verification-report.json" "$ART/engine-verification-report.json"

echo
echo "[4/8] Installing Playwright + Chromium for screen recording"
(
  cd "$RUNNER"
  if [[ ! -f package.json ]]; then npm init -y >/dev/null; fi
  npm install --no-audit --no-fund --save-exact @playwright/test@1.56.1
  npx playwright install chromium
)

# Playwright config turns on actual browser video and screenshots.
cat > "$RUNNER/playwright.config.cjs" <<EOF
const { defineConfig } = require('@playwright/test');
const path = require('path');
module.exports = defineConfig({
  testDir: ${FRONTEND@Q} + '/e2e',
  testMatch: 'engine-ui.spec.cjs',
  timeout: 900000,
  workers: 1,
  reporter: [['list']],
  outputDir: ${ART@Q} + '/playwright-results',
  use: {
    baseURL: ${BASE_URL@Q},
    browserName: 'chromium',
    headless: true,
    video: 'on',
    screenshot: 'on',
    trace: 'retain-on-failure'
  }
});
EOF

echo
echo "[5/8] Preparing isolated demo database and temporary admin account"
rm -f "$DB_FILE" "$DB_FILE-shm" "$DB_FILE-wal"
export ENV=dev
export DATABASE_URL="sqlite:///$DB_FILE"
export AUTO_CREATE_TABLES=1
export ATTACHMENTS_DIR="$ART/attachments"
export JWT_SECRET="chimbasmart-demo-only-signing-key-not-for-production-2026"
export E2E_USER="$USER_NAME"
export E2E_PASSWORD="$USER_PASSWORD"
export PWA_BASE_URL="$BASE_URL"
mkdir -p "$ATTACHMENTS_DIR"

(
  cd "$BACKEND"
  "$PY" -m app.cli create-user "$E2E_USER" "$E2E_PASSWORD" --role admin
)

echo
echo "[6/8] Starting API + PWA"
(
  cd "$BACKEND"
  "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
) > "$ART/api.log" 2>&1 &
API_PID=$!

READY=0
for attempt in $(seq 1 90); do
  if curl -fsS "$BASE_URL/ready" > "$ART/ready.json"; then
    READY=1
    break
  fi
  if ! kill -0 "$API_PID" 2>/dev/null; then
    echo "ERROR: API imekufa wakati wa kuanza."
    cat "$ART/api.log"
    exit 3
  fi
  sleep 2
done
if [[ "$READY" != "1" ]]; then
  echo "ERROR: API haijawa ready. Angalia $ART/api.log"
  tail -100 "$ART/api.log"
  exit 3
fi
echo "API READY: $(cat "$ART/ready.json")"

echo
echo "[7/8] Running full PWA workflow and recording browser video"
export NODE_PATH="$RUNNER/node_modules${NODE_PATH:+:$NODE_PATH}"
"$RUNNER/node_modules/.bin/playwright" test \
  "$FRONTEND/e2e/engine-ui.spec.cjs" \
  --config="$RUNNER/playwright.config.cjs" \
  --workers=1

echo
echo "[8/8] Collecting recording and evidence"
find "$ART/playwright-results" -type f \( -name "*.webm" -o -name "*.png" -o -name "*.zip" \) -print \
  | tee "$ART/evidence-files.txt"
cp "$ART/api.log" "$ART/api-final.log" 2>/dev/null || true

cat > "$ART/DEMO-CREDENTIALS.txt" <<EOF
DEMO ONLY — LOCAL TEMPORARY DATABASE
Username: $USER_NAME
Password: $USER_PASSWORD
URL: $BASE_URL
Database: $DB_FILE
This account/database is synthetic and must not be reused in production.
EOF

echo
echo "=============================================================="
echo " DEMO FINISHED"
echo "=============================================================="
echo "Video (.webm): search inside $ART/playwright-results/"
echo "Engine report: $ART/engine-verification-report.json"
echo "API log:       $ART/api.log"
echo "Full log:      $LOG"
echo "Credentials:   $ART/DEMO-CREDENTIALS.txt"
echo
echo "NOTE: This validates nine implemented workflows on synthetic data."
echo "It does NOT certify a mineral resource/reserve or replace field validation."
