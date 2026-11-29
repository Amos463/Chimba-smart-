# ChimbaSmart mobile clients — engineering status

This repository currently contains **two distinct mobile paths**:

1. `mobile/capacitor/` packages the web PWA in `frontend/` into an Android Capacitor shell. This is the path used by the Codespaces Android packaging script.
2. `mobile/` (Flutter source under `lib/`) is a separate native UI foundation. It is not yet at parity with the PWA and is not the Android artifact built by the Capacitor script.

## Flutter foundation currently present

- SQLite local record store with a versioned schema and offline queue.
- GPS acquisition with permission handling.
- Field forms for surface samples, assays, collars, downhole surveys, intervals, structural observations and general GIS/geophysics notes.
- Optional sample photographs copied into app-private storage and queued for upload.
- Foreground sync primitives for record push/pull, attachment upload and per-project sync.
- Secure storage for access and refresh tokens.

## Flutter gaps / release gates

- No complete project onboarding, organization/team management or polished login/project-selection workflow.
- No automatic background sync scheduler or guaranteed retry after process death.
- No complete in-app conflict review/resolution workflow.
- No full attachment download/cache/backup/restore workflow.
- No full Flutter 3D geological viewer, block-model review, map/offline basemap or engine job management parity with the PWA/backend.
- No production device, battery, permission, camera, GPS, storage-pressure or weak-network acceptance test in Tanzania.
- Flutter SDK was not available in the source-review environment, so `flutter analyze`, `flutter test` and APK/AAB builds were not run for this source update.

## Verification

From this directory, with Flutter installed:

```bash
flutter pub get
flutter analyze
flutter test
flutter build apk --release
```

The Android Capacitor shell has a separate workflow under `capacitor/` and is built from `frontend/`. A Capacitor debug/release build must not be described as a Flutter build.

## Release status

This is an engineering foundation, not a field-certified or commercially released mobile application. Use the PWA pilot path only after the security, deployment, data backup, browser/device and geological acceptance gates have been reviewed. The project-level license is not yet selected; see the repository `LICENSE.md`.
