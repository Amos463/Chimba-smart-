# Engine readiness matrix

Statuses describe implementation/test level, not geological validity.
“Synthetic execution” is not field validation or professional certification.
The API's `/engines` and `/projects/{pid}/engine-readiness` are runtime
authorities for a particular worker installation and dataset.

| Engine | Adapter / library | Current calculation and test evidence | UI/result path | Remaining limits |
|---|---|---|---|---|
| Trend 2D | Implemented; base stack | Deterministic regression from projected surface samples; backend/API tests | PWA map and analysis | Surface samples only; no real field validation. |
| Orientation mean | Implemented; base stack | Circular orientation calculation with existing tests | PWA analysis output | Field compass quality depends on measurement provenance. |
| IDW 2D | Implemented; NumPy | Actual grid interpolation, support masking, tests | PWA job grid | Exploratory interpolation. |
| PyKrige 2D | Implemented; PyKrige 1.7.3 in base requirements | Ordinary kriging and variance with actual-library tests | PWA job grid/result | Variogram choice and stationarity need geological review. |
| Downhole compositing | Implemented | Interval overlap, coverage, units, QA status and desurvey integration tests | PWA composite table | Composites are derived data, not an estimate by themselves. |
| 3D block model — IDW | Implemented | Desurveyed QA-filtered composites, domain/density checks, estimation and diagnostics tests | PWA selectable/inspectable blocks, job report | Exploratory only; no resource classification. |
| 3D block model — ordinary kriging | Implemented using PyKrige | Real 3D ordinary kriging and variance, tests | PWA blocks and job report | Requires enough spatial support and suitable variogram; not field validated. |
| GemPy | Adapter and pinned dependency | CI synthetic library execution and mesh generation | PWA 3D surface view | Contacts, stratigraphy and structural relationships require expert review. |
| LoopStructural | Adapter and pinned dependency | Synthetic library execution plus contact-isosurface extraction test at the supplied stratigraphic levels | PWA 3D surface-mesh view, labelled separately from block cells | Field structural constraints/topology need expert review. |
| pyGIMLi | Adapter and pinned dependency | Synthetic forward plus measured-data-shaped inversion with UTM coordinates, profile normalization and diagnostics | PWA explicitly labels forward vs inversion and renders inversion section | Current adapter is 2D and rejects electrodes outside one approximately straight profile; no real ERT field dataset or geophysicist review. |
| PyGSLIB | Blocked | No supported reproducible Python/native environment and redistribution clearance | Not offered as an executable production engine | Keep isolated; do not claim readiness/equivalence. |

The primary PWA can request jobs and display persisted results. Synthetic
known-answer tests establish software behavior only. A local actual-backend
browser acceptance run covers the available engines using records explicitly
marked `synthetic-engine-ui-test`; it is not field validation. Validation
levels 4 (real mine/field data) and 5 (independent geological expert) remain
outstanding.
None of these engines creates a JORC/NI 43-101 or other compliant Mineral
Resource/Reserve statement.
