# ChimbaSmart RC4 final-completion status

## Decision

**Controlled pilot deployment is not yet approved by this report.** Phase 9 is
preserved. The primary interface is the PWA; the Flutter application remains
intact as an alternative. This branch adds UI architecture and deployment
evidence, fixes a stale PWA smoke assertion, and strengthens production
configuration, PostgreSQL migration and backup/restore verification.

This report distinguishes checks run on the final-completion branch from the
rerun required after the latest CI changes. No CI success is inferred from a
local file or planned workflow.

## UI selection

The PWA is more complete than the Flutter navigation: it integrates project
access, field capture, offline queue/conflicts, geological records, engine
readiness and jobs, 2D/3D results and PDF outputs. Capacitor stages the PWA for
Android. Flutter's source/assets/build paths are preserved, but its UI is an
alternative and not the default. See
[PRIMARY_UI_ARCHITECTURE.md](./PRIMARY_UI_ARCHITECTURE.md).

## Implemented on final-completion branch

- Updated the PWA smoke check to match the explicit “synthetic forward
  simulation only” warning shown by the UI. The PR #7 failure was an assertion
  text mismatch; test behavior/output did not justify weakening the warning.
- Added production startup checks for PostgreSQL/PostGIS URL, Redis, strong
  JWT secret and non-wildcard CORS, with regression tests.
- Extended the PostgreSQL migration test to exercise migration `0013` downgrade
  and re-upgrade in the disposable integration database.
- Hardened backup helper completion semantics/permissions and normalized the
  SQLAlchemy PostgreSQL URL for libpq. Restore helper now fails clearly if
  destination connectivity/creation fails.
- Added UI architecture, deployment, environment, migration, backup/restore,
  engine readiness, limitations and this completion report.
- Added CI integration checks for actual Docker Compose startup/job execution,
  PostgreSQL restore rehearsal and engine-worker heartbeat.
- Fixed LoopStructural surface extraction to use the stratigraphic value levels
  supplied by drillhole contacts instead of assuming a zero-valued surface.
  The PWA now labels GemPy and LoopStructural mesh views separately from
  estimated block-model cells.

## Existing evidence before this branch

On PR #7 head `4e087170a678aa4fe7795d5fb80d9609db18eafc`, the latest observed
checks included passing `pwa-e2e`, backend `test`, engine synthetic acceptance,
Flutter Web build and Android build. `pwa-ui-smoke` failed because the test
expected an obsolete ERT label. This branch corrects that assertion and adds
new tests, so earlier statuses do not validate this branch.

Prior local Phase 9 backend results are documented in
[RC4_PHASE9_DATAFLOW_AUDIT.md](./RC4_PHASE9_DATAFLOW_AUDIT.md), not repeated as
new final-completion evidence.

## Local verification on this branch

- `cd backend && python -m pytest -q -rs`: **131 passed, 2 skipped**. The skips
  require `REDIS_URL` and `TEST_POSTGRES_URL`; 53 dependency deprecation
  warnings were reported.
- `python frontend/tests/ui-smoke/test_ui.py`: **33/33 browser checks passed**
  in Chromium, including mobile layout, offline queue/sync, service worker,
  drillhole validation and UI errors.
- Playwright actual-backend test
  `frontend/e2e/engine-ui.spec.cjs`: **1 passed**. It executed persisted jobs
  for Trend 2D, orientation, IDW, 2D PyKrige, compositing, 3D IDW and ordinary
  kriging, GemPy, LoopStructural and pyGIMLi measured-data inversion. Its
  fixture records are deterministic synthetic software-test data, not field
  observations.
- SQLite migration cycle `upgrade head → check → downgrade 0013 → upgrade head
  → check`: passed.
- Production config tests: **5 passed**. JavaScript syntax, shell syntax,
  workflow/Compose YAML parsing and `git diff --check`: passed.
- During E2E development, a real LoopStructural result first exposed a
  zero-level isosurface bug, and the UTM-shaped ERT fixture exposed unshifted
  electrode coordinates in the 2D inversion mesh. Both were fixed and covered
  by regression tests. The final browser run passed.

## GitHub Actions evidence

- [Backend CI run 46842690289](https://github.com/Amos463/Chimba-smart-/actions/runs/46842690289)
  on `5cd46abc4ee8302305870abfd3edb5fa7677a60f`: **success**. All four jobs
  passed, including backend/Redis/PostGIS integration, SQLite migration cycle,
  PostgreSQL backup/isolated restore rehearsal, Compose validation, dependency
  audit, PWA browser checks and production-like Compose API/PostgreSQL/Redis
  worker execution.
- [Engine CI run 46842690303](https://github.com/Amos463/Chimba-smart-/actions/runs/46842690303)
  on the same commit: synthetic engine tests, real-library acceptance and
  engine-worker image build passed. The Redis heartbeat check failed before the
  primary-PWA engine test could run. The workflow now uses a dedicated Docker
  network and prints worker logs on failure; that correction is awaiting a new
  run.
- [Flutter Web/PWA run 46841946572](https://github.com/Amos463/Chimba-smart-/actions/runs/46841946572)
  and [Capacitor Android run 46841946500](https://github.com/Amos463/Chimba-smart-/actions/runs/46841946500)
  passed at `77b1b5c`. The Android workflow is being extended to build the
  preserved Flutter Android app as well; this new Flutter APK step has not yet
  run. Capacitor Android is the PWA shell, not Flutter Android.

No local Docker daemon, Flutter/Dart SDK, or PostgreSQL server was available.
PostgreSQL client tools are installed, and PostgreSQL backup/restore is
verified by the successful CI rehearsal above. No Flutter Android build result
is claimed until its new CI step passes.

## Remaining release gates

1. Push the worker-network diagnostics and Flutter Android CI changes; verify
   the rerun and all final-completion PR checks pass.
2. Review/approve changes and the stacked PR relationship; do not merge without
   owner approval.
3. Run an owner-approved controlled pilot with real field data, security
   configuration, attachment backup, monitoring and independent domain review.

Scientific field validation, competent-person assessment and commercial
certification are explicitly outside automated CI.
