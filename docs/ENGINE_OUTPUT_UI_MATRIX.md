# Engine output-to-UI matrix

This matrix describes the result objects produced by `backend/app/engines` and the current PWA consumers. It distinguishes result fields displayed directly from fields available in the persisted job JSON. A successful job means the configured adapter returned and persisted a result; it is not a scientific certification.

## Shared job envelope

| API field | Meaning | UI destination |
|---|---|---|
| `id`, `engine`, `engine_version`, `status` | Job identity and canonical lifecycle (`queued`, `running`, `succeeded`, `failed`, `cancelled`) | Job metadata and recent-jobs list |
| `project_context` | Project/site, projected CRS, elevation datum | Job metadata |
| `input_hash`, `input_dataset_reference` | Hash of prepared input and authenticated snapshot URL | Job metadata; prepared input JSON download |
| `validation_report` | Validation result, engine readiness, errors, counts, and warnings | Job metadata and failure message; full report in job JSON |
| `execution_ms`, `warnings`, `error` | Runtime and diagnostics | Job metadata / result panel |
| `output_metadata`, `result_reference`, `result` | Output field inventory, authenticated result URL, and full engine response | Result panel; complete envelope/result JSON download |

`GET /jobs/{id}` and the result/input download routes enforce project membership. The prepared input snapshot and result JSON are stored with the job; new jobs do not point at a live project-analysis endpoint that could change after execution. Job JSON preserves fields that do not have a dedicated visualization.

## Per-engine outputs

| Engine | Result fields produced by the adapter | Current UI destination and limitations |
|---|---|---|
| Trend2D | `trend` (`n`, `n_used`, `bearing`, `r2`, `confidence`, `model_parameters`, `predicted_values`, `residuals`, `inlier_mask`, `trend_surface`, `input_sample_points`, method and warnings); top-level `x`, `y`, `values`, `crs`, `input_hash`, processing counts | Trend surface raster with sample markers; fit metrics and per-sample observed/predicted/residual/inlier table. CSV exports the full grid; JSON preserves all trend metadata. Rectangular trend surface extrapolates the fitted plane and has no uncertainty estimate. |
| Orientation Mean | `plane` (mean strike/dip, source kind and available orientation metadata), `warning` | Mean strike/dip and source warning in result panel; complete response in JSON. No stereonet is implemented. |
| IDW | `method`, `power`, `sample_type`, `crs`, grid `x`/`y`/`values`, `masked_cells`, `max_distance_m`, `sample_count`, `sample_points`, input hash, processing counts and warnings | 2D grid with sample markers; grid shape, finite/masked count and value range. CSV exports coordinate/value rows; JSON retains sample provenance and parameters. |
| PyKrige | IDW-like grid and sample fields plus `variogram_model` and prediction `variance` | 2D predicted-value grid; variance availability and variogram are shown. CSV exports coordinates, values and variance, including null/no-data cells; complete numerical output is in JSON. |
| Downhole Compositing | `composites`, `original_intervals`, composite length/coverage parameters, CRS, input hash and warnings | Composite interval table (first 100 rows, with truncation notice); CSV exports composites. Original intervals and all composite rows remain available in JSON (including when longer than the on-screen table). |
| Resource Block Model | `blocks`, composites, estimated/unestimated counts, estimation method, variogram metadata, density and domain assumptions, survey assumptions, quality/QA-QC counts, cross-validation predictions/metrics, cutoff sensitivity, top-cut and above-cutoff summaries, warnings | Block summary, cutoff sensitivity and cross-validation summary; actual returned blocks rendered as grade-coloured cells. CSV exports block rows; JSON preserves all blocks, composites and QA/QC/validation detail. This is exploratory estimation, not a Mineral Resource statement. |
| GemPy | `surface_meshes` (surface name, vertices and triangle indices), surface names/count, extent, resolution, surface ordering, orientation provenance, CRS, input hash and warnings | Returned triangle meshes rendered in the canvas viewer. 3D rotation, zoom, pan, reset, 2D plan projection and nearest-triangle selection are available. Mesh vertices/faces and metadata are preserved in JSON; CSV is a surface summary only. |
| LoopStructural | `values` (3D scalar grid with explicit `x`/`y`/`z` axes and nulls for no-data nodes), `surface_meshes` (when the installed adapter extracts isosurfaces), feature name, extent, grid size, finite/no-data counts, CRS, input hash and warnings | Extracted mesh rendered in the canvas viewer when present; finite/no-data counts displayed. CSV exports the scalar grid with XYZ coordinates; JSON preserves scalar values and meshes. If no mesh is returned, the warning is retained and no decorative substitute is drawn. The current viewer does not render a 3D scalar volume or geological sections. |
| pyGIMLi ERT | Forward: `rhoa`, electrode positions/profile, quadrupoles, initial resistivities and metadata. Inversion: `model_resistivity_ohm_m`, mesh nodes/cell centres (native and projected), electrodes/profile, quadrupoles, measured `rhoa`, χ²/RMS, error model, CRS and warnings. | Inversion cell values are shown against returned cell-centre geometry in the ERT section; measured apparent resistivities and convergence metrics are shown. Inversion CSV exports cell centres/resistivity; forward CSV exports simulated measurement values/quadrupoles. The complete measured inversion data and mesh arrays remain in JSON. Forward output is explicitly labelled synthetic and is not shown as an inversion. |
| pygslib | No runnable adapter/result schema; registry identifies its runtime as unavailable on the current Python/Linux deployment. | Readiness reports the adapter/runtime limitation. No successful result is fabricated. |

## Viewer and export scope

- The canvas viewer displays only geometry actually returned by GemPy, LoopStructural, or the resource block estimator. It does not create placeholder surfaces.
- The 2D option is an XY plan projection and discards vertical separation for that view; it is not a geological section.
- Drillhole traces, samples, structures, ERT meshes as a 3D scene, coordinate axes/scale bars, layer visibility, and cross-section navigation are not yet integrated into this viewer.
- CSV is a tabular convenience export for the supported result shapes. Download the job JSON for lossless engine output, including mesh faces, scalar arrays, warnings, and metadata.
- A data-quality warning or an output rendered successfully does not establish geological representativeness, spatial support, or resource classification.
