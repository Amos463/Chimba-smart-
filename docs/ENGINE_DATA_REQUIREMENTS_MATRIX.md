# Engine Data Requirements Matrix

This matrix distinguishes execution requirements from technically acceptable calculation and scientifically defensible interpretation. The statements below are derived from the installed adapters and repository tests, not geological certification.

| Engine | Required information | Optional useful information | Units / CRS | Minimum execution requirement | Quality and validation requirements | Real outputs | PWA destination | Status |
|---|---|---|---|---|---|---|---|---|
| Trend2D | Valid lat/lon and one assay population | Sample type, assay metadata, QA/QC | WGS84 input; projected XY derived by app | At least 4 valid samples, 4 distinct locations and a well-conditioned 2D spatial distribution | Finite coordinates/grades, one sample type, near-collinearity rejection, QA/review | Bearing, regression trend, R², confidence, predicted/residual arrays and exploratory trend grid | Analysis / trend surface and sample table | Implemented and verified synthetically |
| Orientation Mean | Strike and dip observations | Dip direction, kind, confidence, provenance/domain | Degrees | One valid strike/dip pair | 0≤strike≤360, 0≤dip≤90; right-hand-rule consistency | Mean plane strike/dip, source kind, warning | Analysis | Implemented and verified |
| IDW 2D | Lat/lon and assay grades | Sample type, grid/power settings | g/t; projected metres after app CRS transform | Valid g/t population | Consistent sample type, finite values, spatial coverage | Grid values and masked cells | Analysis grid canvas | Implemented and verified |
| PyKrige 2-D | Lat/lon and enough valid grades | Variogram/model settings | g/t; projected metres | Existing adapter has minimum-count/domain checks | Spatial distribution, stationarity/variogram review, QA/QC | Kriging grid/result | Analysis grid canvas | Implemented; library and synthetic tests passed |
| Downhole Composite | Drillhole collar, survey, assay intervals | Lithology intervals, QA batch/waivers | Depth metres; assay g/t; projected CRS for 3D | Valid collar and assay intervals | Interval bounds, order, continuity/overlap, dip convention, QA blocking | Length-weighted composites, coverage | Analysis | Implemented and verified |
| Resource Block Model | Collars, surveys, assay intervals, block parameters, density/cutoff | Lithology density map, top-cut, sensitivity cutoffs | Metres/depth, g/t, t/m³ | Valid holes/surveys/assays and required density assumptions | Minimum curvature, domain coverage, density provenance, QA, dip convention, review | Blocks, tonnes, contained grade, cutoffs, cross-validation | 3-D canvas and analysis report | Implemented and numerically tested; not mineral-resource certified |
| GemPy | Named lithology contacts from ≥3 holes per surface plus usable spatial/structural constraints | Measured/derived orientations, surface order | Metres; projected CRS | 3 contact points per surface plus non-collinear geometry | Consistent drillhole desurvey/dip convention; geological review; structure-domain consistency | Surface meshes, vertices/triangles, input hash, warnings | 3-D canvas | Implemented and library/synthetic tested; field-validation blocked |
| LoopStructural | Lithology contacts and orientation/gradient constraints | Survey stations, field structures, explicit bounds | Metres; projected CRS | ≥3 XYZ constraints | Upright/gently deformed assumption; topology/anisotropy review | Constraints, surface meshes | 3-D canvas | Implemented and library/synthetic tested; field-validation blocked |
| pyGIMLi ERT measured inversion | Saved survey, array type, positive electrode spacing, datum, projected EPSG CRS, electrode elevations, A/B/M/N, positive apparent resistivity, quality=good | Relative error, lambda, iterations, topography | Ω·m; electrode coordinates metres; elevation same datum | ≥4 electrodes and ≥1 measured quadrupole | Error model, convergence, electrode geometry, CRS/datum and quality checks; expert interpretation | Resistivity model cells, mesh, chi²/RMS, measurements | ERT canvas/table | Implemented and synthetic/library tested; field-validation blocked |
| pyGIMLi forward | Electrode positions and quadrupoles | Relative error | Ω·m and metres | ≥4 manual electrodes and valid indices | Clearly marked synthetic forward simulation; no field measurement claim | Simulated rhoa, geometry | ERT table/canvas | Implemented and verified as forward-only demo |
| pyGSLIB | Not available in the maintained adapter | None | Not operational | Official/native package compatibility absent | Licensing review and Python-compatible runtime required | No production adapter output | Not available in UI | Blocked |

## Central data-preparation contract

`dataset.build(db, project)` is the central traceable preparation point. It:

1. retrieves project-owned SQLAlchemy records,
2. derives a projected CRS for project coordinates,
3. transforms lat/lon to projected e/n for engine use while retaining original lat/lon,
4. preserves structure observations and assay/QA data,
5. transforms geological structures with strike/dip into engine orientation rows carrying `source_record_uuid` and `source_kind`,
6. builds an input hash over normalized source data,
7. returns processing counts/warnings and source-linked records.

The Job stores the normalized source/engine-prepared input snapshot, input hash, effective engine parameters and validation report when preparation succeeds. Results and snapshots are available through authenticated job routes. Missing required fields are rejected or reported, and synthetic assumptions are not represented as field measurements. See [`ENGINE_OUTPUT_UI_MATRIX.md`](./ENGINE_OUTPUT_UI_MATRIX.md) for per-output UI and export mapping.
