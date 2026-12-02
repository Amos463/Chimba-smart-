# ChimbaSmart RC4 Phase 9 — Data-flow audit

This audit records source-level integration and local execution evidence for
`chimbasmart/rc4-phase9-dataflow`. It is not a field validation, resource
certification, or declaration of commercial readiness.

## Completion matrix

| Workflow / engine | Source → storage → API → processing | Engine executed / result | UI / report | Tests and status | Remaining limits |
|---|---|---|---|---|---|
| Surface samples → trend/map | PWA GPS capture and offline queue → `Sample`/`Assay` records → `/sync/push`, `/projects/{pid}/analysis` → `dataset.build`, CRS projection, `quick()` | Trend2D uses projected sample coordinates and g/t grades; IDW and PyKrige are separately runnable jobs with persisted JSON results | Surface point map and trend; job grids render in analysis; project and job PDF endpoints | Full backend tests include sample analysis and API regressions. **PARTIAL** | The map's trend and point layer are distinct from IDW/kriging grid jobs; no real field dataset test. |
| Downhole assays → resource blocks | Collar, survey and interval records → `Collar`/`Survey`/`Interval` → `/sync/push`, `/jobs` → QA/QC assessment, minimum-curvature desurvey, length-weighted composites, domain/density checks | `resource_block_model` executes IDW or 3D ordinary kriging and persists blocks, source/composite data, uncertainty and cross-validation diagnostics | Job result and 3D block display; per-job PDF report | End-to-end API test sends database records through QA/QC filtering, block estimation and PDF. Control failure and audited waiver tests pass. **COMPLETE (software path)** | Exploratory only. No real field data, competent-person review, or Mineral Resource/Reserve classification. |
| Drillhole QA/QC | Blank, standard and duplicate interval values, batch IDs, detection limits and duplicate references persist on interval records; project/batch waivers retain actor/reason history | Failed/unresolved controls block relevant assays; passed/waived/not-assessed status is emitted; blocked and below-detection intervals are excluded from compositing/resource estimation; raw values remain unchanged | QA status and warnings are returned in job results and included in job reports | Pass/fail/waiver and estimator-exclusion API tests pass. **COMPLETE (software controls)** | QA tolerances and laboratory control policy require project geologist/lab review; no real certificate or laboratory batch validation. |
| Structural geology → surfaces | Field orientations and geological structures sync to geological tables; drillhole lithology/contact derivation uses stored collar, survey and interval data | GemPy and LoopStructural adapters execute real libraries on synthetic cases and create surface meshes from supplied/derived constraints | Surface meshes render in a separate 3D surface view; job PDF contains parameters, provenance and warnings | Synthetic adapter/model tests pass. **PARTIAL** | Arbitrary stored `GeologicalStructure` records are not yet a complete end-to-end constraint contract for both engines. No field interpretation/expert validation. |
| ERT survey → inversion | Survey, electrode and measurement sync records; `/projects/{pid}/geology-data` and `/projects/{pid}/engine-readiness` expose saved data; `/jobs` assembles saved electrodes/quadrupoles | pyGIMLi measured-data inversion consumes apparent resistivity and returns model cells, electrodes, misfit diagnostics and provenance; forward simulation is separately identified | Resistivity section plot distinguishes measured-data inversion from synthetic forward output; job PDF is downloadable | Invalid/missing/duplicate measurement checks and actual pyGIMLi inversion tests pass. **PARTIAL (software path; field validation absent)** | No mine/field survey has been tested. Geometric/configuration checks and explicit CRS/datum/elevation prerequisites do not substitute for electrode error-model or geophysical expert review. |
| Result persistence, retrieval and retry | Jobs retain engine/version, status, parameters, input hash, result JSON, warnings and errors; `/jobs/{id}` retrieves results; failed jobs preserve an error status | Job runner records real adapter output or a failure; request can be retried as a new job | Recent-job list reopens stored results; failed status/error is rendered; job PDF endpoint serves report | Resource-result retrieval and report-generation API test passes. **PARTIAL** | Focused tests do not exhaustively assert retry lifecycle or every engine's result view/report fields. |
| Project CRS and vertical datum | Project metadata stored on `Project`; `PATCH /projects/{pid}/metadata` requires project-management permission and records before/after in audit history | Projected CRS validates as projected EPSG or supported named mode; no implicit transformation is performed by the settings endpoint | PWA project-settings inputs populate from selected project and save through the audited endpoint | API verifies persistence, invalid geographic CRS rejection and audit event. **COMPLETE (metadata workflow)** | Existing imported coordinates are not transformed by editing metadata; survey owners remain responsible for declaring correct CRS/datum. |
| PWA / Flutter capture compatibility | PWA and Flutter interval payloads carry compatible QA/QC field names; PWA offline sync behavior retains queued/rejected/conflict records | Backend validation is shared through the sync API | PWA UI captures interval controls and ERT records; Flutter capture adds interval QA/QC fields | Backend and JavaScript syntax checks pass. **PARTIAL** | Flutter/Dart toolchain was unavailable; no mobile build or offline feature-parity test was run. |
| PDF reporting | Project data and persisted job data are read from API/database | Report builder includes project/survey metadata, counts, engine/version, input hash, parameters, QA/QC/waiver counts, diagnostics, review state and warnings | `/jobs/{id}/report.pdf` and existing project PDF route | API test confirms a valid PDF is generated after the resource workflow. **PARTIAL** | Report field-by-field content assertions and independent report review remain outstanding. |

## Scientific validation levels

| Level | Evidence / status |
|---|---|
| 1. Adapter availability | Registry reports adapter and library readiness separately. PyGSLIB remains blocked. |
| 2. Actual engine execution | Local tests execute PyKrige, GemPy, LoopStructural and pyGIMLi; resource IDW/3D kriging are exercised by software tests. |
| 3. Synthetic known-answer / controlled software tests | Backend regression and optional-engine tests pass, including synthetic measured-data-shaped ERT input. Synthetic tests establish software behavior only. |
| 4. Real mine/field dataset | **Not completed.** No real field dataset was supplied or tested. |
| 5. Independent geological expert validation | **Not completed.** No independent competent-person review was available. |

PyGSLIB remains blocked by the Python/native compatibility and reproducible
licensing constraints documented in
[the Phase 2–8 completion report](./RC4_PHASE2_8_COMPLETION_REPORT.md).
No engine result should be treated as a certified mineral resource or reserve.

## Phase 9 changes and verification

- Reversible Alembic migration `0013_downhole_assay_qaqc` adds downhole
  interval QA/QC fields. Fresh SQLite upgrade, downgrade by one revision,
  re-upgrade and `alembic check` all pass.
- Full backend test command:
  `cd ChimbaSmart_v0.5.0-rc3/backend && python -m pytest -q -rs`
  — **124 passed, 2 skipped**. Skips require `REDIS_URL` and
  `TEST_POSTGRES_URL`, respectively.
- Targeted scientific/API suite:
  `python -m pytest -q tests/test_resource_estimation.py tests/test_geological_data_extension.py tests/test_api.py tests/test_optional_engines.py`
  — **86 passed, 1 skipped**.
- PWA syntax:
  `cd ChimbaSmart_v0.5.0-rc3 && node --check frontend/app.js && node --check frontend/field-workflows.js`
  — pass.
- `git diff --check` — pass.
- Flutter/Dart build, Docker build, real field validation and independent
  geological review were not run.

No GitHub Actions run exists for this local feature branch; it has not been
published or merged. Existing workflows are listed at
[Backend CI](https://github.com/Amos463/Chimba-smart-/blob/main/.github/workflows/backend-ci.yml),
[Engine CI](https://github.com/Amos463/Chimba-smart-/blob/main/.github/workflows/engine-ci.yml),
[Flutter web and PWA checks](https://github.com/Amos463/Chimba-smart-/blob/main/.github/workflows/web-build.yml),
and [Android testing builds](https://github.com/Amos463/Chimba-smart-/blob/main/.github/workflows/android-build.yml).
