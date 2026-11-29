# ChimbaSmart exploratory 3-D drillhole block model

## Implemented in this source checkpoint

The `resource_block_model` job performs the following reproducible processing steps:

1. Reads drillhole collars, downhole survey stations and assay/lithology intervals from the project's typed database records.
2. Requires collar elevation and survey stations at 0 m and at/after the end-of-hole depth.
3. Desurveys measured-depth positions using minimum curvature. Azimuth is clockwise from grid north; positive dip points down.
4. Composites downhole assay intervals by length-weighted grade and a configurable minimum interval coverage.
5. Assigns each composite to the lithology interval at its midpoint. A domain must be selected when more than one lithology domain is present.
6. Creates a regular 3-D block-centre grid and performs either inverse-distance weighting (IDW) or optional 3-D ordinary kriging through PyKrige. Blocks require a minimum number of composites inside the configured search radius.
7. Calculates block volume, user-supplied constant-density tonnes, grade, contained gold in grams/kilograms, and cut-off summaries.
8. Returns input hash, processing assumptions, composites, block values, unestimated block count and explicit limitations.

## Job name and example parameters

Submit a job using `engine: "resource_block_model"`:

```json
{
  "project_id": "PROJECT_UUID",
  "engine": "resource_block_model",
  "params": {
    "domain": "ORE",
    "composite_length_m": 1.0,
    "minimum_coverage": 0.8,
    "block_size_m": 10,
    "search_radius_m": 50,
    "idw_power": 2,
    "estimation_method": "ordinary_kriging_3d",
    "variogram_model": "spherical",
    "minimum_neighbours": 3,
    "maximum_neighbours": 12,
    "bulk_density_t_m3": 2.7,
    "cutoff_grade_gpt": 0.5
  }
}
```

`domain` may be omitted only when all composites resolve to one lithology domain. The current API accepts collar, survey and interval records through the normal offline sync pipeline. Azimuths must be grid-north referenced (apply magnetic declination correction before entry). 3-D ordinary kriging is limited to 1,000 composites and 10,000 candidate blocks per job to bound memory/time.

## Mandatory scientific limitations

This is an **exploratory block interpolation prototype**, not a Mineral Resource or Ore Reserve estimator. Even when 3-D ordinary kriging is selected, variogram fitting and the resulting variance are not a substitute for a reviewed geostatistical study. It does not:

- perform a complete variography workflow, directional variograms, anisotropy modelling or variogram cross-validation;
- constrain blocks to interpreted 3-D geological wireframes;
- integrate downhole QA/QC controls/certificates into the estimator;
- measure or spatially model bulk density (density is a user-supplied constant);
- produce uncertainty simulations or confidence classification;
- determine reasonable prospects for eventual economic extraction;
- classify Inferred, Indicated or Measured Resources;
- report under JORC, SAMREC, CIM/NI 43-101 or another reporting code.

IDW does not extrapolate a block when fewer than the configured minimum neighbours fall inside the search radius. Such blocks are returned as unestimated, not as zero grade. The bounding-box grid is not itself a geological orebody wireframe; the selected lithology domain is only a downhole midpoint filter.

All outputs require QA/QC review, geological interpretation, independent validation and sign-off by an appropriately qualified/Competent Person before any operational or commercial resource statement. Do not use synthetic data to support a real deposit claim.

## Required next engineering gates

- Add downhole assay QA/QC batch/certificate linkage and blocking rules.
- Add compositing tests for gaps, overlap, unit conversion and end-of-hole remainder.
- Add reference datasets and compare desurvey coordinates against an independently verified survey calculation.
- Add full variogram fitting/review, directional continuity, anisotropy and cross-validation around the current optional 3-D ordinary kriging method.
- Add density measurements and spatial density domains.
- Add interpreted geological wireframes/surfaces and constrain blocks to domains.
- Add block model export (CSV/Parquet/VTK/OBJ as appropriate) and scalable pagination/download rather than returning large arrays in one API response.
- Add uncertainty and swath-plot validation; reconcile estimates against production where available.
- Have a qualified geologist review the entire workflow and assumptions.


## rc3 changes (see RC3_AUDIT_REPORT.md)
* **Dip convention** is explicit: `dip_convention = down_positive | down_negative`. Negative dips without a declared
  convention are refused (a silently inverted hole points into the sky).
* **Survey extrapolation** (`allow_survey_extrapolation`, default true): a missing 0 m station copies the first
  measured direction to the collar; a missing end-of-hole station copies the last direction to total depth. Every
  assumption is listed in `survey_assumptions` and in `warnings`. Set false to demand full surveys.
* A final composite bin shorter than half a composite is merged into the previous bin (`merge_short_residual`).
* Limits: 200,000 grid cells, composites × cells ≤ 6e8, at most 20,000 estimated blocks; 3-D kriging ≤ 1,000 composites.
* Negative kriging estimates are clipped to 0 and counted in `quality.negative_kriging_clipped`.
* `quality.collars_without_precise_gps` flags holes whose collar GPS accuracy is unknown or worse than 5 m.
* Results include the tonnage-weighted average grade above cut-off.
