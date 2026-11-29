# ChimbaSmart v0.5.0-rc3 — Audit, fixes and verification matrix

Date: 2026-11-28. Base: rc2 (`ChimbaSmart-Engineering-Source-2026-11-27`), which is itself rc1 plus drillhole/3-D work.
Scope: every backend module, all scientific engines, the PWA, service worker, Docker/CI and scripts.
Licensing was deliberately excluded (decided to be handled before market release).

## 1. How each claim was verified (read this first)

| Level | Meaning |
|---|---|
| **EXECUTED** | Run in the authoring sandbox with real output. |
| **STATIC** | Read/compiled/parsed only (syntax, undefined names, YAML). Needs CI/Codespaces to run. |
| **NOT RUN** | Needs a server, Codespaces, a real device or real users. Listed in section 5. |

The sandbox had no network, so FastAPI, SQLAlchemy, pytest, GemPy, LoopStructural, pyGIMLi, PyKrige, Docker and
Android tooling could not be installed. NumPy/SciPy, Node 22 and Chromium were available.

## 2. Defects found and fixed

### Field-technician (fundi) impact — highest priority
| # | Defect (found in rc2) | Fix in rc3 | Verification |
|---|---|---|---|
| F1 | **Random logout.** Parallel requests that all got 401 each refreshed; refresh tokens rotate, so all but one failed and the user was logged out (reproduced: 3 of 4 requests failed, session lost, 4 refresh calls). | Single-flight token refresh. | **EXECUTED** in Chromium: rc2 = logged out; rc3 = 1 refresh, all 4 succeed |
| F2 | Negative dip silently accepted: a hole logged as `-60` (down, in many field books) was sent **upward** (+86 m above collar). | Explicit `dip_convention` (`down_positive` / `down_negative`), undeclared negative dips refused; UI selector and a confirm dialog on negative dip entry. | **EXECUTED** (engine + UI) |
| F3 | Holes with only a collar survey (very common) were rejected. | Survey extrapolation (collar → TD) with per-hole warnings in the result and PDF-visible warnings; can be turned off. | **EXECUTED** |
| F4 | GPS: a single quick fix was stored whatever its accuracy. | Best-fix over up to 15–25 s, early stop at ≤8 m (≤5 m collars), accuracy shown with a quality word, confirmation if worse than 30 m. | **EXECUTED** (mock geolocation) |
| F5 | PWA hung on a weak signal (network-first with no timeout). | 3 s network timeout then cached app shell; `capacitor-bridge.js` and icons added to the cache. | **EXECUTED** (offline reload, offline save, reconnect sync) |
| F6 | App icon was SVG only (Android Chrome install prompt needs PNG). | 192/512/maskable PNG icons + complete manifest. | **EXECUTED** |
| F7 | No way to see which holes exist or whether they are 3-D ready; typos found only when a job failed. | "Hali ya mashimo" screen; client checks for depth beyond hole, duplicate survey depth, overlapping intervals; "From" auto-advances after each interval; next sample number suggestion; lithology suggestions. | **EXECUTED** |
| F8 | Analysis result lost when the screen was closed (180 s polling only). | "Kazi za karibuni" list; `GET /projects/{id}/jobs`. | UI **EXECUTED**; endpoint **STATIC** |
| F9 | Concurrent sync runs (online event + retry + save). | Sync lock with one follow-up run. | **EXECUTED** (indirectly) |

### Backend / security
| # | Defect | Fix | Verification |
|---|---|---|---|
| B1 | **Project takeover:** any `project_manager` could grant `owner`/`admin` or overwrite the owner's role (`db.merge`). | Only owner/admin roles may grant management roles; managers cannot change privileged members; last owner protected. | **STATIC** + new tests |
| B2 | **Stale analysis:** `/jobs` returned the *first ever* job with identical params forever, even after new data was synced. | De-duplicate only jobs still queued/running; params canonicalised. | **STATIC** + new tests |
| B3 | Jobs hung in `running` forever when a worker died. | Stale jobs expire (default 40 min) when read/listed. | **STATIC** + new tests |
| B4 | `replace_server` conflict resolution changed the raw record but not the typed row used by analysis, and other devices never pulled it (cursor = immutable id). | Re-projection into typed tables (identity fields immutable) and re-issued row with a higher id. | **STATIC** + new tests |
| B5 | `HTTPException` raised inside middleware returned **500**, not 413. | JSON 413/400 responses. | **STATIC** + new test |
| B6 | Login: user-existence timing leak; no per-account limit across IPs; behind a proxy all users shared one IP limit. | Dummy bcrypt verify; per-account limit (20/15 min); `--proxy-headers` + `FORWARDED_ALLOW_IPS`. | **STATIC** |
| B7 | `JWT_SECRET` placeholder from `.env.example` was accepted in prod. | Prod refuses <32 chars or placeholder values. | **STATIC** |
| B8 | No CSP/Permissions-Policy/HSTS; Swagger exposed in prod; every static asset `no-store`. | Added; docs disabled in prod; static shell `no-cache`. | headers **EXECUTED** in Chromium (CSP, no violations); server code **STATIC** |
| B9 | Password policy 8 (create) vs 12 (reset); arbitrary global role string. | 12 everywhere; global role must be `admin`/`field_user`. | **STATIC** |
| B10 | pyproj `Transformer` created per sample (slow); unsafe to share between threads. | Per-thread cache. | **EXECUTED** with a fake pyproj (cache + error path) |
| B11 | `/ready` ignored Redis and attachment storage in prod. | Checks both in prod. | **STATIC** |
| B12 | Report: meaningless scale bar; no drillhole info. | Round scale bar; per-hole completeness table. | **EXECUTED** |

### Scientific engines
| # | Defect | Fix | Verification |
|---|---|---|---|
| S1 | GemPy from drillholes produced **no orientations** (GemPy cannot solve a group without them). | Best-fit-plane orientation per surface (pole up), flagged as interpretation. | math **EXECUTED**; GemPy call **NOT RUN** |
| S2 | GemPy surface order was **alphabetical**, not stratigraphic. | Ordered by mean elevation (youngest/top first), override with `surface_order`. | **EXECUTED** (order logic) |
| S3 | `TOP_`/`BASE_` "contacts" were collar and end-of-hole, not geology. | Only boundaries between different logged units; old behaviour via `include_hole_ends`. | **EXECUTED** |
| S4 | Kriging produced negative grades → whole job aborted. | Clipped to 0, counted, warned. | **STATIC** (needs PyKrige) |
| S5 | 10,000-cell grid limit rejected realistic sparse deposits. | Chunked vectorised search; 200k cells / 20k estimated blocks. Results identical to rc2 on 6 random multi-hole datasets. | **EXECUTED** (regression vs rc2) |
| S6 | Tiny residual composite got equal weight. | Final bin < ½ length merged into the previous bin. | **EXECUTED** |
| S7 | Collar GPS/elevation error invisible in results. | `quality.collars_without_precise_gps` + warning; average grade above cut-off reported. | **EXECUTED** |
| S8 | 2-D IDW was a pure-Python double loop. | Vectorised; equals the old output to 1e-6. | **EXECUTED** |

### Infrastructure
Docker images run as non-root, include fonts (PDF text), health checks; Compose passes `SMTP_*` (password reset
could never send before), restart policies, Redis health dependency, correct Android `CORS_ORIGINS`, optional
HTTPS via Caddy (`--profile https`). CI gained a Chromium UI smoke job, Compose validation and a real-library
engine acceptance run with report upload.

## 3. Test evidence produced in this session (EXECUTED)
* Engine tests: **22 passed, 1 skipped** (PyKrige absent); geo tests 5 passed.
* Old-vs-new regression: composites and blocks identical (6 datasets × 3 composite lengths).
* PWA UI smoke in real Chromium: **25/25** (login, GPS, sample, validation, hole overview, 3-D options/result,
  recent jobs, refresh race, service worker, offline open/save/sync, manifest icons, CSP, console errors).
* `compileall` backend OK; `node --check` on all JS OK; all workflow YAML and Compose YAML parse; shell syntax OK.

## 4. Third-party engine API risk (unchanged, honest)
GemPy 2026.0.3, LoopStructural 1.12.0, pyGIMLi 1.6.1 and PyKrige 1.7.3 are called through adapter code whose
API usage could not be exercised here. `scripts/verify_engines.py --require-all` (also in Engine CI) runs each
against a known synthetic problem and writes `engine-verification-report.json`. Treat any FAIL there as the
authoritative list of adapter fixes still needed.

## 4b. Engine ↔ app ↔ data coverage (all 10 registered engines)

| # | Engine | Who wrote it | Reachable from the app? | Data the app collects vs what it needs | Verified |
|---|---|---|---|---|---|
| 1 | trend2d | ChimbaSmart (NumPy) | Yes | Samples + g/t assay (≥4, one sample type): sufficient | EXECUTED (tests) |
| 2 | OrientationMean | ChimbaSmart | Indirect (report plane) | Strike/dip entered with samples: sufficient | EXECUTED |
| 3 | IDW 2-D | ChimbaSmart | Yes | Samples + assay (≥3). rc3: cells >2.5× median spacing from any sample are left blank | EXECUTED |
| 4 | DownholeComposite | ChimbaSmart | Internal | Collar+survey+assay intervals | EXECUTED |
| 5 | Resource block model (IDW/3-D kriging) | ChimbaSmart + PyKrige | Yes | Collar, survey, assay + lithology intervals: sufficient; quality limited by GPS/survey | IDW EXECUTED; kriging NOT RUN |
| 6 | PyKrige 2-D | Open source | Yes | Samples + assay (≥5; ≥15 advised, warned) | NOT RUN |
| 7 | GemPy | Open source + our preprocessing | Yes | Lithology contacts from logs + **field strike/dip (now used, rc3)**; best-fit plane only where no measurement | preprocessing EXECUTED; GemPy NOT RUN |
| 8 | LoopStructural | Open source + our preprocessing | **Yes (new in rc3)** | Same contacts + strike/dip, derived automatically | preprocessing EXECUTED; library NOT RUN |
| 9 | pyGIMLi ERT | Open source | **Yes (new in rc3, paste electrodes/measurements)** | Geophysics is not field-collected here; it is a forward simulation of a user-given array, not an inversion of real data | UI EXECUTED; library NOT RUN |
| 10 | pygslib | Open source (unusable) | No | Python 3.12 incompatible; shown as unavailable in the readiness screen | — |

Counting: 5 engines are ours (1–5), 4 wrap open-source libraries (6–9), 1 is unavailable (10). The in-app **"Angalia utayari wa data"** button
(`GET /projects/{id}/engine-readiness`) tells the user, per engine, what is missing or which library is not installed on the server.

## 5. Remaining gates (cannot be done in a sandbox)
1. **Codespaces / CI**: run `./RUN_CHIMBASMART_CODESPACES.sh`; all of pytest (including `test_rc3_hardening.py`),
   `alembic check`, Playwright e2e, Engine CI + `engine-verification-report.json` must be green.
2. **Server**: Compose on the pilot VM with a real domain (`--profile https`), SMTP test, `/ready` = 200, backup and
   restore *including attachments* (see PILOT_RUNBOOK).
3. **Devices**: Android APK on at least two phones: GPS accuracy, camera, airplane-mode capture, restart, sync.
4. **Pilot data**: one real project, one geologist reviewing every 3-D result against the logs.
5. **Known limits (not defects):** no variogram modelling workflow, anisotropy, cross-validation or JORC/NI 43-101
   classification; density is a constant; assay QA/QC is not wired into the estimator; refresh-token reuse detection
   is not implemented (offline retries would log people out); account lock-out can be triggered by an attacker
   (20 failures/15 min); Flutter app remains a prototype; no per-record edit/delete in the PWA.
