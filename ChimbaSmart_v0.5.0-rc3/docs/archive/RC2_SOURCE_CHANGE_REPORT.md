# ChimbaSmart v0.5.0-rc2 — source engineering report

## Changes made in this source workspace

- Added `resource_block_model`: minimum-curvature drillhole desurvey, length-weighted downhole assay composites, midpoint lithology-domain filter, 3-D IDW or optional 3-D ordinary kriging through PyKrige, density/tonnage/contained-gold arithmetic, input hash and explicit scientific limitations.
- Added PWA offline forms for drillhole collars, survey stations, downhole assays and lithology intervals.
- Added a rotatable canvas-based 3-D block preview and GemPy mesh preview.
- Added automatic GemPy contact derivation from downhole lithology logs, with a minimum of three drillhole contact points per derived surface.
- GemPy adapter now supports multiple named surfaces in one structural group and returns real dual-contouring mesh vertices/triangles when the installed GemPy runtime provides them.
- LoopStructural adapter attempts isosurface mesh extraction through the documented feature surface API and records when no mesh was extracted.
- Resource modelling jobs are routed to the isolated engine worker.
- Production login throttling now requires Redis and fails closed when Redis is unavailable; development retains process-local throttling.
- Added resource-engine, password-reset and Redis limiter tests; expanded Playwright coverage for offline drillhole capture and block modelling; updated CI path filters and Codespaces verification script.

## Tests run in this ChatGPT working container

- ZIP archive integrity before extraction: PASS.
- Python compileall for backend source/tests: PASS.
- Node syntax checks for `app.js`, `field-workflows.js`, and `sw.js`: PASS.
- Isolated `test_resource_estimation.py`: **6 passed, 1 skipped** (optional PyKrige 3-D kriging test skipped because PyKrige is not installed in this container).
- Backend API tests: **36 passed, 1 skipped**, using a temporary test-only bcrypt shim because the real `bcrypt==4.3.0` package is unavailable. This validates API behavior but does NOT validate password-hashing cryptography.
- Backend suite excluding `test_security.py`: **47 passed, 7 skipped**, with the same test-only shim. The two new Redis limiter tests: **2 passed, 3 deselected**, also using the shim.
- Fresh SQLite Alembic upgrade through `0010_user_email` and `alembic check`: PASS. Upgrade from `0008_auth_version` to head preserved an existing user and left the new email field nullable: PASS.
- Full backend pytest with real bcrypt: NOT RUN; `bcrypt==4.3.0` is missing and package network access is unavailable here.
- GemPy, LoopStructural, pyGIMLi and PyKrige runtime: NOT RUN in this container; optional libraries are not installed here.
- PostgreSQL/PostGIS, Redis/RQ service integration, Docker, Android SDK/APK/AAB: NOT RUN here. A local Chromium Playwright attempt was blocked by the environment with `ERR_BLOCKED_BY_ADMINISTRATOR`; browser E2E therefore remains NOT RUN.

## Still open — not represented as complete

- Downhole assay QA/QC and certificate/batch blocking are not integrated into the resource estimator.
- The resource model supports optional PyKrige 3-D ordinary kriging, but does not provide a full variogram/anisotropy study or constrain blocks to interpreted 3-D geological wireframes.
- Density is a constant supplied by the user, not a spatial density model.
- Resource uncertainty, cross-validation, swath plots, reconciliation and classification are not implemented.
- GemPy multi-surface geometry and LoopStructural mesh extraction need runtime acceptance in the actual Python 3.12 engine image.
- The PWA has drillhole capture and block preview; the separate Flutter app remains a prototype and is not the field client.
- Complete attachment backup/restore, worker crash/retry, live server deployment, Android real-device acceptance, Tanzania pilot, legal review and commercial licensing remain external release gates.

## Release decision

This is a source-level engineering increment (RC2), not a claim of production readiness. It is suitable for the next full Codespaces verification cycle only after the owner reviews the changes. Do not use synthetic output as evidence of a real deposit or publish any mineral resource/reserve statement from this software.

## 2026-11-27 source hardening follow-up

This follow-up modifies the RC2 working tree; it does not retroactively change the historical RC2 test counts above.

### Changes made

- Hardened minimum-curvature desurvey inputs: finite collar coordinates/elevation/depth, positive hole depth, monotonic survey stations, survey depths within the collar depth, azimuth 0–360 degrees and dip −90..+90 degrees.
- Hardened downhole compositing: assay intervals must be finite, positive-length and within collar depth; lithology intervals are validated for positive length, collar-depth bounds and overlap before compositing, rather than only checking the domain at a composite midpoint.
- Added regression tests for invalid azimuth/dip, assay intervals beyond end-of-hole, overlapping lithology intervals and duplicate survey depths.
- Added Flutter form support for downhole survey stations and selectable collar type (drillhole, pit or trench); GPS is no longer mandatory for downhole assay/interval/survey records.
- Removed the misleading `default-project` demonstration record path from the Flutter home quick action; it now opens the actual capture form.
- Added optional sample camera capture with app-private file copying and a local attachment queue.
- Added foreground attachment upload and a combined per-project push/attachment/pull sync method to the Flutter service.
- Replaced the invalid `license validation` placeholder with an explicit no-license-grant status notice. No license was selected on behalf of the owner.
- Clarified that Android packaging under `mobile/capacitor/` wraps the PWA; the separate Flutter source is not the app built by that packaging path.

### Verification performed in this environment

- Isolated resource-estimation tests: **10 passed, 1 skipped**. The skipped case requires PyKrige, which is not installed in this environment.
- Python `compileall` for backend app, migrations and tests: **passed**.
- Node syntax checks for PWA, service worker, field workflow, Capacitor bridge and web staging script: **passed**.
- Shell syntax checks for scripts: **passed**.
- Fresh SQLite Alembic migration through revision `0010_user_email`: **passed**.
- Alembic metadata drift check: **passed; no new upgrade operations detected**.

### Checks not performed / blocked

- Full backend pytest suite: **not run** because `bcrypt==4.3.0` is absent and this environment cannot reach the package index. No fake password-hashing shim was used.
- PyKrige 3D kriging runtime: **not run** because PyKrige is absent.
- GemPy, LoopStructural, pyGIMLi runtime: **not run** in this environment.
- Flutter analyze/tests/build: **not run** because Flutter SDK is absent.
- Browser Playwright E2E, Docker/PostgreSQL/PostGIS/Redis integration, Android APK/AAB build, signing, deployed API, attachment restore and Tanzania field pilot: **not run**.

### Release interpretation

These source changes improve validation and mobile field capture/sync primitives, but do not close the documented commercial, scientific, production deployment or field acceptance gates. The resource estimator remains exploratory and must not be represented as a JORC/NI 43-101 Mineral Resource/Reserve estimate. The Flutter client remains incomplete and is not at PWA parity.
