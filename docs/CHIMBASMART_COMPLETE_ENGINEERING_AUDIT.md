# ChimbaSmart Complete Engineering Audit

**Audit date:** 2026-12-09
**Repository:** Amos463/Chimba-smart-
**Release observed:** ChimbaSmart v0.5.0-rc3
**Latest audited `main`:** `a7fa62139ff4634ee069354fb4f4e3ac2024cb6f`
**Audit branch:** `chimbasmart-master-engineering-audit`

## Status definitions

- **Implemented and verified:** source implementation exists and was exercised by a passing test or local build.
- **Implemented but not verified:** source implementation exists but the required external service, hardware or field evidence was unavailable.
- **Partially implemented:** one or more required workflow stages are present but incomplete or disconnected.
- **Broken:** a reproduced failure or contradictory implementation prevented the workflow.
- **Missing:** no implementation was found.
- **Blocked:** external dependency, licensing, credentials or infrastructure prevents verification.

## Repository and PR audit

### Pull requests

| PR | Outcome | Verified finding |
|---|---|---|
| #1 Market pilot | Merged | Historical baseline only; not evidence of current field readiness. |
| #2 Flutter WIP | Merged | Flutter prototype/partial source remains secondary to PWA. |
| #3 RC3 completion v2 | Merged | Added later baseline functionality; superseded by subsequent releases. |
| #4/#5 Phase 1 cleanup | Merged | Virtual environment/runtime artifact cleanup and ignore rules. |
| #6 Geological data + pyGIMLi | Merged | Added geological tables, density/structures/ERT and measured-data inversion. Field validation remains blocked. |
| #7 Phase 9 dataflow | Merged | Added end-to-end geological data flow. |
| #8 Controlled-pilot readiness | Merged into #7 branch | Worker launch and RC4/UI readiness fixes; no scientific certification claimed. |
| #9 ERT survey refresh | Merged | Fixed stale survey-list responses; all branch CI checks passed. |
| #10 Railway worker Dockerfiles | Merged | Added API/job worker and engine worker image definitions; runtime deployment credentials are owner-dependent. |

No open PR existed at the start of this audit. PR #9 and #10 had no review comments. PR #10 changed only two Dockerfiles and is implemented but deployment-to-Railway remains owner/credential-dependent.

### CI/commit observations

- Current `main` combines PR #9 and #10 at `a7fa621`.
- PR #9/10 branch pushes passed Backend CI, Engine CI, Android testing builds and Flutter Web/PWA checks.
- The earlier `main` Engine CI failure for measured-data inversion was reproduced and fixed in PR #9.
- Scheduled Engine CI on `main` at `47858603856` was successful.
- This audit does not claim a release is production-certified or scientifically validated.

## Application trace

### Data model

The FastAPI sync API creates `Record` history and typed tables for collars, surveys, intervals, orientations, samples, assays, density, structures and ERT data. Project metadata includes projected CRS, coordinate units and elevation datum.

### Engine preparation

`dataset.build()` retrieves project records and creates a hashed, CRS-explicit engine dataset. It preserves source IDs on geological structures and maps structure strike/dip observations into the same traceable engine-orientation collection used by GemPy and LoopStructural.

### Job execution

API job submission creates a persisted `Job`; local execution or RQ/Redis workers execute adapters and persist status/results. Migration 0015 adds job input snapshots and validation reports. Redis/PostGIS runtime services are environment-dependent.

## Field-data workflow audit

| Workflow | Implementation | Verification status | Remaining limitation |
|---|---|---|---|
| Surface samples | PWA capture, GPS, elevation, accuracy, lithology, assay and offline queue | Implemented and verified in PWA smoke/suite | No real field calibration; collection timestamp is server/record metadata rather than an explicit assay payload field |
| Geological structures | PWA capture, strike/dip/dip-direction, location, confidence, domain, notes and GPS accuracy | Implemented and verified in focused tests | Measurement timestamp/method fields require migration and repeated UI/device verification |
| Drillholes | Collar/survey/interval forms, CSV import and overlap/depth validation | Implemented and verified in backend tests | Recovery/sample-quality fields remain incomplete |
| Density | Density, SG, method, domain, quality and provenance | Implemented and verified | Domain coverage and laboratory certification cannot be established from synthetic tests |
| ERT | Survey/electrode/measurement forms, A/B/M/N, quality, apparent resistivity and saved-survey inversion | Implemented and verified synthetically | Field topography, error model and expert inversion review remain blocked |
| PWA offline sync | IndexedDB queue, sync retry, duplicate/conflict handling and acknowledgement | Implemented; partially verified | Multi-device conflict resolution and real network loss/recovery require infrastructure/device testing |
| Flutter | Source/application exists but is not field-workflow parity | Partially implemented | Not the verified primary PWA workflow |

## Reproduced/integrated findings

1. **Fixed: structure observations were not engine orientations.** `GeologicalStructure` records were stored separately and GemPy/LoopStructural consumed only `Orientation` records. The central dataset now emits both preserved structures and traceable transformed engine orientation rows.
2. **Verified: PWA stale ERT refresh.** Stale overlapping `/geology-data` responses could clear the selected saved survey; stale responses are ignored.
3. **Partially: coordinate provenance.** Original WGS84 coordinates are retained while projected coordinates are generated by `dataset.build()`. No silent coordinate conversion occurs, but field workflows do not expose one project CRS consistently for every record.
4. **Implemented: structure measurement provenance.** Migration 0014 adds optional structure GPS accuracy, measurement timestamp and method; the field workflow retains these fields with the original structure observation.
5. **Missing: complete chain of custody.** Lab certificates and batch IDs exist for supported assays, but sample collector identity, custody transfer and aliquot history are incomplete.
6. **Missing: recovery and downhole sample-quality fields.** Core recovery, RQD and sample-condition fields are not modeled end-to-end.

## Scientific engine status

See `docs/ENGINE_DATA_REQUIREMENTS_MATRIX.md`.

Trend2D, Orientation Mean, IDW, PyKrige, Downhole Composites and Resource Block Model have real adapters and tests. GemPy, LoopStructural and pyGIMLi are real library adapters and synthetic/real-library CI has passed; field accuracy is not established. pyGSLIB remains blocked by native/Python compatibility and licensing review.

## Verification evidence

- Focused geological/resource/optional-engine suite: **51 passed** after structure traceability and resource tests.
- Complete backend suite: **133 passed, 2 skipped**; Redis/PostGIS services were not configured locally.
- PWA Chromium smoke: **36/36 passed**.
- Real-backend Engine PWA E2E: **1/1 passed**.
- CI for PR #9 and PR #10: Backend, Engine, Android and Web/PWA workflows passed.

Counts may change after migration and full-suite reruns.

## Remaining blockers and owner decisions

- PostgreSQL/PostGIS and Redis integration require real infrastructure credentials.
- Real mining-site data and qualified geological review are unavailable.
- pyGIMLi, GemPy and LoopStructural results remain exploratory until field-validated.
- pyGSLIB licensing/native compatibility remains unresolved.
- Android release signing keys and production deployment credentials must remain owner-controlled.
- Complete chain-of-custody, recovery/RQD and explicit measurement provenance need owner workflow confirmation.

## Phase 4–6 update: job lifecycle, output integration and viewer

The following changes were implemented and verified on the audit branch after the preceding audit evidence:

- Job API responses now expose canonical lifecycle states, project context, engine version, input hash, validation report, execution duration, output metadata and result reference.
- Job execution atomically claims only `queued` jobs. Cancellation is supported only before execution starts; attempts to cancel a running job return HTTP 409 rather than falsely reporting that an uninterruptible engine stopped.
- Migration 0015 persists the engine-prepared input snapshot and validation report. Authenticated input/result JSON routes preserve reusable inputs and complete outputs; non-finite values are rejected instead of emitting invalid JSON.
- Trend2D now returns a 25×25 predicted surface and per-sample predictions/residuals. Nearly collinear spatial layouts are rejected, and an unrepresentable overflow surface fails rather than serializing infinite values.
- The PWA displays trend metrics and sample residuals, IDW/Kriging grids and available variance, job metadata, and engine-specific existing outputs. It provides JSON, prepared-input JSON, and supported tabular CSV downloads. Failed jobs clear prior visual results.
- Mesh and block-model canvas controls now support rotation/zoom/pan, reset, an explicitly labelled XY plan projection, and selection of nearby returned mesh triangles or block cells.
- The output field and UI/export mapping is documented in [`ENGINE_OUTPUT_UI_MATRIX.md`](./ENGINE_OUTPUT_UI_MATRIX.md).

**Verified for these changes:** backend suite **136 passed, 2 skipped**; PWA Chromium smoke **43/43 checks passed**; JavaScript/Python syntax and `git diff --check` passed; a fresh SQLite database upgraded through Alembic head `0015_job_execution_artifacts` and contained both new job artifact columns. The real-backend multi-engine browser E2E and deployed PostgreSQL/PostGIS/Redis worker integration were not rerun in this phase.

**Still not implemented in the 3D workspace:** drillhole/sample/structure overlays, ERT mesh as a shared 3D scene, geological cross-sections, axis/scale bars, and layer visibility. The 2D control is only an XY plan projection. These limitations are explicit in the output/UI matrix; current rendering does not imply a full GIS viewer or scientific validation.
