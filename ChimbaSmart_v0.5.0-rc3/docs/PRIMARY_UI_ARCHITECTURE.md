# Primary UI architecture

## Decision

**Primary application UI: the PWA in `frontend/`.** It is the most complete
working interface: login and project selection, sample and assay management,
offline capture/sync/conflict resolution, drillholes, structures, density, ERT,
engine readiness, analysis jobs, 2D maps, interactive 3D result views and PDF
reports are integrated into one navigable app and use the FastAPI endpoints.
The layouts are responsive and the service worker caches the application shell.

The Android Capacitor package stages and wraps this same PWA, so its default
experience does not create another interface.

**Preserved alternative: the Flutter application in `mobile/`.** It remains
available for future development and Flutter builds, but its current navigation
is a capture-focused home screen with local storage and is not feature-equivalent
to the PWA. It is not served by FastAPI, is not the default web application, and
must not be treated as the primary pilot UI. No Flutter files or assets were
removed.

## Entry points

| Experience | Entry point | Launch/build path |
|---|---|---|
| Primary PWA | `frontend/index.html`, scripts `frontend/app.js` and `frontend/field-workflows.js` | FastAPI serves the PWA at `/`; service worker is `frontend/sw.js`. |
| Android primary shell | `mobile/capacitor/` | `npm ci && npm run cap:sync`, then Android Gradle build. `scripts/stage-web-assets.mjs` copies the PWA assets into the native shell. |
| Preserved Flutter alternative | `mobile/lib/main.dart` → `ChimbaSmartApp` → `HomeScreen` → `FieldCaptureScreen` | `cd mobile && flutter pub get && flutter run`; web alternative: `flutter build web --release`. |

Flutter routes remain local to the alternative Flutter app. The PWA's sections
are navigated by `data-go` buttons and `show()` in `frontend/app.js`; primary
screens are login, project home, capture, samples, drillholes, geology, map,
analysis, and reports. The analysis view also shows recent jobs and engine
readiness. Do not add a competing default link to the Flutter web build.

## API integration

The PWA uses the same-origin authenticated API by default. The Capacitor bridge
routes API requests to an explicitly configured HTTPS service URL.

| UI function | API routes |
|---|---|
| Authentication/session | `/auth/login`, `/auth/refresh`, `/auth/logout`, password reset routes |
| Projects and metadata | `/projects`, `/projects/{pid}/metadata`, `/projects/{pid}/members` |
| Offline synchronization | `/sync/push`, `/sync/pull`, `/projects/{pid}/conflicts` and conflict-resolution routes |
| Samples and map | `/projects/{pid}/samples`, `/projects/{pid}/analysis` |
| Geological capture/import | `/sync/push`, `/projects/{pid}/geology-data`, `/projects/{pid}/geology/csv-import` |
| Engine capabilities | `/engines`, `/projects/{pid}/engine-readiness` |
| Jobs/results | `POST /jobs`, `/jobs/{jid}`, `/projects/{pid}/jobs` |
| Reports | `/projects/{pid}/report.pdf`, `/jobs/{jid}/report.pdf` |

IndexedDB stores queued offline records, rejected records, conflicts and metadata
for the PWA. Server validation and authorization remain authoritative. Do not
display queued records as persisted or projected analysis results.

## Preserving/developing the alternative

Keep all files under `mobile/lib/`, `mobile/web/`, `mobile/android/` and
`mobile/ios/`. To develop the alternative, build/run it from `mobile/`; do not
change FastAPI's `/` route or Capacitor asset staging to point to Flutter
without an explicit architecture decision and a complete feature-parity review.

## Reproducible checks

```bash
cd ChimbaSmart_v0.5.0-rc3
node --check frontend/app.js
node --check frontend/field-workflows.js
node --check frontend/sw.js
python frontend/tests/ui-smoke/test_ui.py
```

The actual-backend PWA browser acceptance test is
`frontend/e2e/pwa.spec.cjs` and is run by `.github/workflows/backend-ci.yml`.
For Flutter, the separate alternative can be checked with:

```bash
cd mobile
flutter pub get
flutter analyze
flutter test
flutter build web --release
```
