# GemPy 3-D geological surfaces from drillhole lithology logs

## PWA workflow

1. Create a project and select it on the PWA.
2. Open **Drillholes / Mashimo**.
3. Capture each hole collar with GPS, measured collar elevation (m AMSL), and total depth.
4. Capture a survey station at 0 m and a station at end-of-hole. Azimuths must be referenced to grid north (apply magnetic declination correction). Add intermediate stations where deviation changes.
5. Enter lithology intervals with consistent domain names (for example `ORE`, `WASTE`, `QUARTZ_VEIN`). Use actual logged intervals; do not invent boundaries.
6. Synchronize all records to the server.
7. Open Analysis and choose **3D geological surfaces (GemPy)**.
8. The job derives named contact points from logged lithology boundaries, creates an extent with padding, runs GemPy and returns surface mesh vertices/triangles for the rotatable preview.

## Automatic contact rules

- Each drillhole needs a collar with easting/northing/elevation, at least two survey stations including 0 m and end-of-hole, and lithology intervals.
- A top contact is derived at the first logged lithology interval start; a base contact is derived at the final logged interval end.
- A transition contact is derived where two adjacent, contiguous lithology intervals have different domain names.
- Every derived surface name must have at least three contact points from the drillhole dataset. The job is rejected if a surface has fewer than three points.
- GemPy receives multiple named surfaces in one structural group. The current automatic workflow does not infer fault chronology, folds, unconformities or orientation measurements from the PWA compass form.
- The current PWA-generated model uses a default 20×20×20 resolution and 10 m extent padding. Higher resolution increases worker memory/time and mesh output size.

## Interpretation limits

The model is an interpolation of logged contacts, not direct imaging of the subsurface. Drillhole spacing, survey accuracy, logging quality, coordinate reference system and geological continuity control its reliability. A top/base contact may not represent a true continuous surface when the unit pinches out, is faulted, eroded or has not been intersected by enough holes. The software does not currently infer fault networks from geophysics or structural measurements in this automatic workflow.

The output is a geological interpretation aid. It is not a mineral resource/reserve model and must be reviewed against maps, sections, assays, geophysics, field observations and qualified geological judgement.


## rc3 changes
* Contacts are boundaries between two **different** logged units (`CONTACT_A_TO_B`). Collar (`TOP_`) and end-of-hole
  (`BASE_`) points are drilling artefacts and are excluded unless `include_hole_ends=true`.
  A single-unit log therefore yields no contacts and is refused with an explanatory message.
* **Orientations** are derived per surface from a best-fit plane through its contact points (pole pointing up) when none
  are supplied; this is an interpretation and is flagged in the result (`orientations_derived`).
  Contacts on a single straight line (holes on one section line) cannot define a plane: supply orientations or add a hole.
* **Surface order** is youngest/top first, estimated from mean elevation (upright, unfolded sequence). Use
  `surface_order` for folded or overturned sequences. The applied order is returned as `surface_order`.
* `dip_convention` and `allow_survey_extrapolation` apply exactly as for the block model.
* Run `scripts/verify_engines.py` to prove the GemPy calls against the installed library.
