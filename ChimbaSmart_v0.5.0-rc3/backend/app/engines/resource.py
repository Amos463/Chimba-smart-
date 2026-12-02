"""Exploratory drillhole desurvey, compositing and 3-D block interpolation.

This is deliberately NOT a mineral resource/reserve reporting implementation.
It provides reproducible geometry and an auditable exploratory block model only.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

import numpy as np

DISCLAIMER = (
    "Mfano huu ni wa uchunguzi tu. Si Mineral Resource/Reserve estimate, "
    "hauja-classify Inferred/Indicated/Measured, na si ripoti ya JORC/NI 43-101."
)


def _finite(value: Any, name: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} lazima iwe namba") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} lazima iwe finite")
    return result


DIP_CONVENTIONS = ("down_positive", "down_negative")


def apply_dip_convention(rows: list[dict], convention: str | None, hole: str = "?") -> list[dict]:
    """Return survey rows with dip expressed as positive-down (internal convention).

    Field logs differ: many Tanzanian/Australian logs write a hole dipping DOWN as a
    NEGATIVE dip. Silently accepting a negative dip would send the hole into the sky,
    so an undeclared convention is refused whenever a negative dip is present.
    """
    if convention in (None, ""):
        for row in rows:
            if _finite(row.get("dip_deg"), f"{hole}.survey.dip_deg") < 0:
                raise ValueError(
                    f"Shimo {hole}: dip hasi imegunduliwa. Chagua dip_convention=down_positive "
                    "(chanya = chini) au down_negative (hasi = chini); mfumo hauwezi kubashiri."
                )
        return list(rows)
    mode = str(convention).lower()
    if mode not in DIP_CONVENTIONS:
        raise ValueError("dip_convention lazima iwe down_positive au down_negative")
    if mode == "down_negative":
        return [{**row, "dip_deg": -_finite(row.get("dip_deg"), f"{hole}.survey.dip_deg")} for row in rows]
    return list(rows)


def _direction(azimuth_deg: float, dip_deg: float) -> np.ndarray:
    """Unit vector: azimuth clockwise from north; positive dip points down."""
    az = math.radians(azimuth_deg % 360.0)
    dip = math.radians(dip_deg)
    return np.asarray([
        math.sin(az) * math.cos(dip),
        math.cos(az) * math.cos(dip),
        -math.sin(dip),
    ], dtype=float)


def _minimum_curvature_delta(length: float, first: np.ndarray, second: np.ndarray) -> np.ndarray:
    dot = float(np.clip(np.dot(first, second), -1.0, 1.0))
    dogleg = math.acos(dot)
    if dogleg < 1e-10:
        ratio = 1.0
    else:
        ratio = 2.0 / dogleg * math.tan(dogleg / 2.0)
    return (length / 2.0) * (first + second) * ratio


def desurvey_hole(collar: dict, surveys: list[dict], depths: list[float], *,
                  extrapolate: bool = False, notes: list[str] | None = None) -> dict[float, list[float]]:
    """Return XYZ at requested MDs using minimum-curvature trajectory segments.

    extrapolate=False keeps the strict contract (a station at 0 m and one at the end of hole).
    extrapolate=True follows normal practice for short holes: a missing 0 m station copies the
    first measured direction up to the collar, and a missing end-of-hole station copies the last
    measured direction down to total depth. Every such assumption is appended to ``notes``.
    """
    hole = str(collar.get("hole_id", "?"))
    if collar.get("elevation_m") is None:
        raise ValueError(f"Shimo {hole}: elevation_m ya collar inahitajika kwa 3D")
    total_depth = _finite(collar.get("depth_m"), f"{hole}.depth_m")
    if total_depth <= 0:
        raise ValueError(f"Shimo {hole}: depth_m lazima iwe zaidi ya sifuri")
    _finite(collar.get("e"), f"{hole}.e")
    _finite(collar.get("n"), f"{hole}.n")
    _finite(collar.get("elevation_m"), f"{hole}.elevation_m")
    stations = sorted(surveys, key=lambda row: _finite(row.get("depth_m"), f"{hole}.survey.depth_m"))
    if not stations:
        raise ValueError(f"Shimo {hole}: angalau survey stations 2 zinahitajika (au 1 ukiruhusu extrapolation)")
    if any(b["depth_m"] == a["depth_m"] for a, b in zip(stations, stations[1:])):
        raise ValueError(f"Shimo {hole}: survey depths lazima zipande bila kurudia")
    if extrapolate:
        stations = list(stations)
        if float(stations[0]["depth_m"]) > 1e-6:
            first = stations[0]
            stations.insert(0, {**first, "depth_m": 0.0})
            if notes is not None:
                notes.append(f"{hole}: survey ya 0 m haikuwepo; mwelekeo wa kwanza ({float(first['depth_m']):g} m) umenakiliwa hadi collar")
        if float(stations[-1]["depth_m"]) < total_depth - 1e-6:
            last = stations[-1]
            stations.append({**last, "depth_m": total_depth})
            if notes is not None:
                notes.append(f"{hole}: survey ya mwisho ilikuwa {float(last['depth_m']):g} m; mwelekeo umeendelezwa hadi {total_depth:g} m (hatari ya hitilafu ya trajectory)")
    if len(stations) < 2:
        raise ValueError(f"Shimo {hole}: angalau survey stations 2 zinahitajika")
    if float(stations[0]["depth_m"]) > 1e-6:
        raise ValueError(f"Shimo {hole}: survey ya mwanzo lazima iwe kwenye 0 m")
    if float(stations[-1]["depth_m"]) < total_depth - 1e-6:
        raise ValueError(f"Shimo {hole}: survey ya mwisho lazima ifike mwisho wa shimo")
    md = [_finite(row["depth_m"], f"{hole}.survey.depth_m") for row in stations]
    if any(b <= a for a, b in zip(md, md[1:])):
        raise ValueError(f"Shimo {hole}: survey depths lazima zipande bila kurudia")
    if md[0] < -1e-8 or md[-1] > total_depth + 1e-6:
        raise ValueError(f"Shimo {hole}: survey depth iko nje ya urefu wa shimo")
    vectors = []
    for index, row in enumerate(stations):
        azimuth = _finite(row.get("azimuth_deg"), f"{hole}.survey.azimuth_deg")
        dip = _finite(row.get("dip_deg"), f"{hole}.survey.dip_deg")
        if not 0 <= azimuth <= 360:
            raise ValueError(f"Shimo {hole}: azimuth lazima iwe 0..360 degrees")
        if not -90 <= dip <= 90:
            raise ValueError(f"Shimo {hole}: dip lazima iwe -90..90 degrees")
        vectors.append(_direction(azimuth, dip))
    positions = [np.asarray([
        _finite(collar.get("e"), f"{hole}.e"),
        _finite(collar.get("n"), f"{hole}.n"),
        _finite(collar.get("elevation_m"), f"{hole}.elevation_m"),
    ], dtype=float)]
    for i in range(1, len(stations)):
        positions.append(positions[-1] + _minimum_curvature_delta(md[i] - md[i - 1], vectors[i - 1], vectors[i]))

    def at(target: float) -> np.ndarray:
        if target < -1e-8 or target > total_depth + 1e-8:
            raise ValueError(f"Shimo {hole}: kina cha {target} m kiko nje ya collar depth")
        target = min(max(target, 0.0), total_depth)
        if target <= md[0]:
            return positions[0].copy()
        idx = int(np.searchsorted(md, target, side="right") - 1)
        if idx >= len(md) - 1:
            return positions[-1].copy()
        fraction = (target - md[idx]) / (md[idx + 1] - md[idx])
        v0, v1 = vectors[idx], vectors[idx + 1]
        # Spherical interpolation avoids a discontinuity at azimuth wrap-around.
        dot = float(np.clip(np.dot(v0, v1), -1.0, 1.0))
        angle = math.acos(dot)
        if angle < 1e-10:
            vt = v0
        else:
            vt = (math.sin((1 - fraction) * angle) * v0 + math.sin(fraction * angle) * v1) / math.sin(angle)
            vt = vt / np.linalg.norm(vt)
        return positions[idx] + _minimum_curvature_delta(target - md[idx], v0, vt)

    return {float(depth): at(float(depth)).tolist() for depth in depths}


def _domain_at(intervals: list[dict], hole_id: str, depth: float) -> str:
    matches = [r for r in intervals if r.get("hole_id") == hole_id and r.get("kind") == "lithology"
               and float(r["from_m"]) <= depth < float(r["to_m"])]
    if len(matches) > 1:
        raise ValueError(f"Shimo {hole_id}: lithology intervals zinagongana kwenye {depth} m")
    return str(matches[0].get("value_text") or "UNCLASSIFIED").strip().upper() if matches else "UNCLASSIFIED"


def build_composites(ds: dict, length: float, minimum_coverage: float, *,
                     dip_convention: str | None = None, allow_extrapolation: bool = False,
                     merge_short_residual: bool = True, notes: list[str] | None = None) -> list[dict]:
    """Length-weighted downhole composites with desurveyed mid-point coordinates.

    dip_convention: None (refuse negative dips), "down_positive" or "down_negative".
    allow_extrapolation: tolerate holes with only collar/short surveys (assumptions go to ``notes``).
    merge_short_residual: a final bin shorter than half a composite is absorbed by the previous bin
    instead of becoming a tiny, equally-weighted composite.
    """
    collars = {str(c["hole_id"]): c for c in ds.get("collars", []) if c.get("kind") == "hole"}
    surveys_by: dict[str, list[dict]] = defaultdict(list)
    assays_by: dict[str, list[dict]] = defaultdict(list)
    for row in ds.get("surveys", []):
        surveys_by[str(row["hole_id"])].append(row)
    lithology_by_hole: dict[str, list[dict]] = defaultdict(list)
    for row in ds.get("intervals", []):
        hole_id = str(row.get("hole_id", ""))
        if (row.get("kind") == "assay" and row.get("value_num") is not None
                and row.get("qa_role", "primary") == "primary"
                and row.get("qa_status") != "blocked"
                and not row.get("below_detection", False)):
            assays_by[hole_id].append(row)
        elif row.get("kind") == "lithology":
            lithology_by_hole[hole_id].append(row)
    for hole_id, rows in lithology_by_hole.items():
        collar = collars.get(hole_id)
        if collar is None:
            raise ValueError(f"Shimo {hole_id}: lithology haina collar")
        end = _finite(collar.get("depth_m"), f"{hole_id}.depth_m")
        ordered_lith = sorted(rows, key=lambda r: _finite(r.get("from_m"), f"{hole_id}.lithology.from_m"))
        for row in ordered_lith:
            start_depth = _finite(row.get("from_m"), f"{hole_id}.lithology.from_m")
            end_depth = _finite(row.get("to_m"), f"{hole_id}.lithology.to_m")
            if start_depth < 0 or end_depth <= start_depth or end_depth > end + 1e-6:
                raise ValueError(f"Shimo {hole_id}: lithology interval iko nje ya kina cha collar au haina urefu sahihi")
        for left, right in zip(ordered_lith, ordered_lith[1:]):
            if float(right["from_m"]) < float(left["to_m"]) - 1e-8:
                raise ValueError(f"Shimo {hole_id}: lithology intervals zinagongana")
    composites = []
    for hole_id, assays in assays_by.items():
        collar = collars.get(hole_id)
        if not collar:
            raise ValueError(f"Shimo {hole_id}: collar haipo au si drillhole")
        if any(str(a.get("unit", "g/t")).lower() != "g/t" for a in assays):
            raise ValueError(f"Shimo {hole_id}: resource estimation ya sasa inakubali g/t pekee")
        surveys = apply_dip_convention(surveys_by.get(hole_id, []), dip_convention, hole_id)
        ordered = sorted(assays, key=lambda a: _finite(a["from_m"], f"{hole_id}.assay.from_m"))
        end = _finite(collar.get("depth_m"), f"{hole_id}.depth_m")
        for assay in ordered:
            start_depth = _finite(assay.get("from_m"), f"{hole_id}.assay.from_m")
            end_depth = _finite(assay.get("to_m"), f"{hole_id}.assay.to_m")
            if start_depth < 0 or end_depth <= start_depth or end_depth > end + 1e-6:
                raise ValueError(f"Shimo {hole_id}: assay interval iko nje ya kina cha collar au haina urefu sahihi")
        for left, right in zip(ordered, ordered[1:]):
            if float(right["from_m"]) < float(left["to_m"]) - 1e-8:
                raise ValueError(f"Shimo {hole_id}: assay intervals zinagongana")
        a_from = [float(a["from_m"]) for a in ordered]
        a_to = [float(a["to_m"]) for a in ordered]
        a_val = []
        for assay in ordered:
            grade = _finite(assay["value_num"], "assay.value_num")
            if grade < 0:
                raise ValueError("Assay grade haiwezi kuwa hasi")
            a_val.append(grade)
        bins = []
        start = 0.0
        first = 0
        while start < end - 1e-8:
            stop = min(start + length, end)
            if merge_short_residual and end - stop < 0.5 * length - 1e-9:
                stop = end
            while first < len(a_to) and a_to[first] <= start:
                first += 1
            weighted = covered = 0.0
            k = first
            while k < len(a_from) and a_from[k] < stop:
                overlap = max(0.0, min(stop, a_to[k]) - max(start, a_from[k]))
                if overlap:
                    weighted += overlap * a_val[k]
                    covered += overlap
                k += 1
            coverage = covered / (stop - start)
            if covered > 0 and coverage >= minimum_coverage:
                bins.append((start, stop, weighted / covered, coverage))
            start = stop
        if bins:
            mids = [(a + b) / 2.0 for a, b, _, _ in bins]
            coords = desurvey_hole(collar, surveys, mids, extrapolate=allow_extrapolation, notes=notes)
            if len(composites) + len(bins) > 20000:
                raise ValueError('Composites zimezidi 20,000; ongeza composite_length_m au gawanya mradi kwa domain/area')
            for a, b, grade, coverage in bins:
                mid = (a + b) / 2.0
                x, y, z = coords[mid]
                composites.append({
                    "hole_id": hole_id, "from_m": round(a, 4), "to_m": round(b, 4),
                    "mid_depth_m": round(mid, 4), "bin_length_m": round(b - a, 4), "x": x, "y": y, "z": z,
                    "grade_gpt": float(grade), "coverage": float(coverage),
                    "domain": _domain_at(ds.get("intervals", []), hole_id, mid),
                })
    return composites


def _axis_centres(values: np.ndarray, block_size: float) -> np.ndarray:
    lo = math.floor(float(values.min()) / block_size) * block_size + block_size / 2
    hi = math.floor(float(values.max()) / block_size) * block_size + block_size / 2
    count = int(round((hi - lo) / block_size)) + 1
    return lo + np.arange(max(count, 1), dtype=float) * block_size


MAX_GRID_CELLS = 200_000
MAX_GRID_WORK = 600_000_000        # cells x composites distance evaluations
MAX_ESTIMATED_BLOCKS = 20_000      # keeps the stored result and the phone viewer responsive
GOOD_COLLAR_GPS_M = 5.0


def search_blocks(xyz: np.ndarray, xs: np.ndarray, ys: np.ndarray, zs: np.ndarray,
                  radius: float, min_neighbours: int, max_neighbours: int):
    """Vectorised (chunked) neighbour search for every grid cell.

    Returns (points, meta, unestimated) where meta[i] = (neighbour indices, distances) ordered by
    increasing distance and truncated to max_neighbours.
    """
    gx, gy, gz = np.meshgrid(xs, ys, zs, indexing="ij")
    cells = np.column_stack((gx.ravel(), gy.ravel(), gz.ravel()))
    chunk = max(1, int(1_500_000 // max(len(xyz), 1)))
    points: list[np.ndarray] = []
    meta: list[tuple[np.ndarray, np.ndarray]] = []
    unestimated = 0
    for offset in range(0, len(cells), chunk):
        block = cells[offset:offset + chunk]
        dist = np.sqrt(((block[:, None, :] - xyz[None, :, :]) ** 2).sum(axis=2))
        within = dist <= radius
        counts = within.sum(axis=1)
        for index in range(len(block)):
            if counts[index] < min_neighbours:
                unestimated += 1
                continue
            keep = np.where(within[index])[0]
            d = dist[index, keep]
            order = np.argsort(d)[:max_neighbours]
            points.append(block[index])
            meta.append((keep[order], d[order]))
            if len(points) > MAX_ESTIMATED_BLOCKS:
                raise ValueError(
                    f"Blocks zilizokadiriwa zimezidi {MAX_ESTIMATED_BLOCKS:,}; ongeza block_size_m au punguza search_radius_m/eneo")
    return points, meta, unestimated


def estimate_blocks(ds: dict, params: dict) -> dict:
    """Create an exploratory 3-D IDW / ordinary-kriging block model from desurveyed composites."""
    composite_length = _finite(params.get("composite_length_m", 1.0), "composite_length_m")
    minimum_coverage = _finite(params.get("minimum_coverage", 0.8), "minimum_coverage")
    block_size = _finite(params.get("block_size_m", 10.0), "block_size_m")
    search_radius = _finite(params.get("search_radius_m", 50.0), "search_radius_m")
    power = _finite(params.get("idw_power", 2.0), "idw_power")
    density_raw = params.get("bulk_density_t_m3")
    density = None if density_raw in (None, "") else _finite(density_raw, "bulk_density_t_m3")
    density_by_lithology = params.get("density_by_lithology") or {}
    if not density_by_lithology:
        measured_density = {}
        for density_row in ds.get("densities", []):
            domain = str(density_row.get("domain") or "").strip().upper()
            if domain and density_row.get("quality") in ("certified", "verified"):
                value = density_row.get("density_t_m3")
                if value is not None:
                    measured_density.setdefault(domain, []).append(float(value))
        density_by_lithology = {
            domain: sum(values) / len(values)
            for domain, values in measured_density.items()
        }
    if not isinstance(density_by_lithology, dict):
        raise ValueError("density_by_lithology lazima iwe object ya lithology: density")
    normalized_density = [(str(k).strip().upper(), _finite(v, f"density_by_lithology.{k}")) for k, v in density_by_lithology.items()]
    if any(not key for key, _ in normalized_density) or len({key for key, _ in normalized_density}) != len(normalized_density):
        raise ValueError("Majina ya lithology kwenye density_by_lithology yawe tofauti na yasiyo tupu")
    density_by_lithology = dict(normalized_density)
    cutoff = _finite(params.get("cutoff_grade_gpt", 0.0), "cutoff_grade_gpt")
    top_cut = params.get("top_cut_grade_gpt")
    top_cut = None if top_cut in (None, "") else _finite(top_cut, "top_cut_grade_gpt")
    sensitivity_cutoffs = params.get("sensitivity_cutoffs_gpt", [0.0, cutoff, max(cutoff, 0.5), max(cutoff, 1.0), max(cutoff, 2.0), max(cutoff, 3.0)])
    if not isinstance(sensitivity_cutoffs, (list, tuple)) or len(sensitivity_cutoffs) > 20:
        raise ValueError("sensitivity_cutoffs_gpt lazima iwe orodha ya hadi cut-off 20")
    sensitivity_cutoffs = sorted(set(_finite(v, "sensitivity_cutoffs_gpt") for v in sensitivity_cutoffs))
    method = str(params.get("estimation_method", "idw")).lower()
    variogram_model = str(params.get("variogram_model", "spherical")).lower()
    min_neighbours = int(params.get("minimum_neighbours", 3))
    max_neighbours = int(params.get("maximum_neighbours", 12))
    dip_convention = params.get("dip_convention") or None
    allow_extrapolation = bool(params.get("allow_survey_extrapolation", True))
    merge_short = bool(params.get("merge_short_residual", True))
    if not 0.1 <= composite_length <= 10: raise ValueError("composite_length_m lazima iwe 0.1..10")
    if not 0 < minimum_coverage <= 1: raise ValueError("minimum_coverage lazima iwe (0,1]")
    if not 1 <= block_size <= 100: raise ValueError("block_size_m lazima iwe 1..100")
    if not 1 <= search_radius <= 500: raise ValueError("search_radius_m lazima iwe 1..500")
    if not 0.5 <= power <= 5: raise ValueError("idw_power lazima iwe 0.5..5")
    if density is not None and not 1 <= density <= 5: raise ValueError("bulk_density_t_m3 lazima iwe 1..5")
    if any(not 1 <= v <= 5 for v in density_by_lithology.values()): raise ValueError("Density ya kila lithology lazima iwe 1..5 t/m³")
    if cutoff < 0: raise ValueError("cutoff_grade_gpt haiwezi kuwa hasi")
    if top_cut is not None and top_cut <= 0: raise ValueError("top_cut_grade_gpt lazima iwe zaidi ya sifuri")
    if any(v < 0 for v in sensitivity_cutoffs): raise ValueError("Sensitivity cut-off haiwezi kuwa hasi")
    if method not in ("idw", "ordinary_kriging_3d"): raise ValueError("estimation_method lazima iwe idw au ordinary_kriging_3d")
    if variogram_model not in ("linear", "power", "gaussian", "spherical", "exponential"): raise ValueError("variogram_model hairuhusiwi")
    if not 1 <= min_neighbours <= max_neighbours <= 32: raise ValueError("Neighbour limits si sahihi")
    if dip_convention is not None and str(dip_convention).lower() not in DIP_CONVENTIONS:
        raise ValueError("dip_convention lazima iwe down_positive au down_negative")

    survey_notes: list[str] = []
    composites = build_composites(ds, composite_length, minimum_coverage, dip_convention=dip_convention,
                                  allow_extrapolation=allow_extrapolation, merge_short_residual=merge_short,
                                  notes=survey_notes)
    if len(composites) < max(5, min_neighbours):
        raise ValueError(f"Composites halali {len(composites)}; zinahitajika angalau {max(5, min_neighbours)}")
    requested_domain = str(params.get("domain", "")).strip().upper()
    domains = sorted({row["domain"] for row in composites})
    if not requested_domain:
        if len(domains) != 1:
            raise ValueError("Chagua domain moja; block model haitachanganya lithologies tofauti")
        requested_domain = domains[0]
    selected = [row for row in composites if row["domain"] == requested_domain]
    if density_by_lithology and requested_domain not in density_by_lithology:
        raise ValueError(f"Weka density_by_lithology kwa domain {requested_domain}; density ya jumla haitatumika kimyakimya")
    if requested_domain not in density_by_lithology and density is None:
        raise ValueError(f"Weka bulk_density_t_m3 wazi au density_by_lithology kwa domain {requested_domain}; hakuna default itakayotumika")
    if len(selected) < max(5, min_neighbours):
        raise ValueError(f"Domain {requested_domain} ina composites {len(selected)} tu; hazitoshi")
    xyz = np.asarray([[r["x"], r["y"], r["z"]] for r in selected], dtype=float)
    raw_grades = np.asarray([r["grade_gpt"] for r in selected], dtype=float)
    grades = np.minimum(raw_grades, top_cut) if top_cut is not None else raw_grades.copy()
    top_cut_count = int(np.count_nonzero(raw_grades > top_cut)) if top_cut is not None else 0
    # Explicitly preserve original values in the composite ledger while estimating from capped values.
    for row, raw, capped in zip(selected, raw_grades, grades):
        row["uncapped_grade_gpt"] = float(raw)
        row["estimated_grade_gpt"] = float(capped)
        row["top_cut_applied"] = bool(capped < raw)
    if method == "ordinary_kriging_3d" and len(xyz) > 1000:
        raise ValueError("3D ordinary kriging kwa sasa ina kikomo cha composites 1,000 kwa memory/time; gawanya domain/area au tumia IDW kwa screening")
    if len(np.unique(xyz, axis=0)) < 5:
        raise ValueError("Composites zinahitaji angalau nafasi 5 tofauti za 3D")
    if np.linalg.matrix_rank(xyz - xyz.mean(axis=0)) < 3:
        raise ValueError("Composites hazina 3D spatial spread ya kutosha; drillholes zisambae katika XYZ")
    xs, ys, zs = (_axis_centres(xyz[:, i], block_size) for i in range(3))
    total_cells = len(xs) * len(ys) * len(zs)
    if total_cells > MAX_GRID_CELLS:
        raise ValueError(f"Grid ina cells {total_cells:,}; kikomo ni {MAX_GRID_CELLS:,}. Ongeza block_size_m au gawanya eneo")
    if total_cells * len(xyz) > MAX_GRID_WORK:
        raise ValueError(f"Hesabu ni nzito mno (cells {total_cells:,} x composites {len(xyz):,}); ongeza block_size_m au composite_length_m")
    candidate_points, candidate_meta, unestimated = search_blocks(
        xyz, xs, ys, zs, search_radius, min_neighbours, max_neighbours)
    if not candidate_points:
        raise ValueError("Hakuna block yenye majirani wa kutosha ndani ya search radius")
    kriging_values = kriging_variance = None
    fitted_variogram_parameters = None
    if method == "ordinary_kriging_3d":
        try:
            from pykrige.ok3d import OrdinaryKriging3D
        except ImportError as exc:
            raise RuntimeError("PyKrige 3D haijasakinishwa kwenye engine worker") from exc
        if len(candidate_points) > 10000: raise ValueError("3D kriging candidate blocks zimezidi 10,000")
        model = OrdinaryKriging3D(xyz[:, 0], xyz[:, 1], xyz[:, 2], grades,
                                  variogram_model=variogram_model, verbose=False, enable_plotting=False, pseudo_inv=True)
        fitted = getattr(model, "variogram_model_parameters", None)
        fitted_variogram_parameters = [float(v) for v in np.asarray(fitted).reshape(-1)] if fitted is not None else None
        points = np.asarray(candidate_points, dtype=float)
        kriging_values, kriging_variance = model.execute("points", points[:, 0], points[:, 1], points[:, 2], backend="vectorized")
        kriging_values = np.ma.filled(np.ma.asarray(kriging_values, dtype=float), np.nan).reshape(-1)
        kriging_variance = np.ma.filled(np.ma.asarray(kriging_variance, dtype=float), np.nan).reshape(-1)
    blocks = []
    estimated_volume = estimated_tonnes = contained_gold_g = 0.0
    negative_clipped = 0
    for index, (point, meta) in enumerate(zip(candidate_points, candidate_meta)):
        keep, d = meta
        if method == "ordinary_kriging_3d":
            grade = float(kriging_values[index]); variance = float(kriging_variance[index])
            if not math.isfinite(grade) or not math.isfinite(variance):
                unestimated += 1
                continue
            if variance < -1e-6: raise RuntimeError("PyKrige imerudisha kriging variance hasi isiyokubalika")
            variance = max(0.0, variance)
            if grade < 0:
                # Ordinary kriging can undershoot next to high grades (negative weights); grade cannot be < 0.
                grade = 0.0
                negative_clipped += 1
        else:
            exact = np.where(d < 1e-8)[0]
            if len(exact): grade = float(grades[keep[exact[0]]])
            else:
                weights = 1.0 / np.maximum(d, 1e-8) ** power
                grade = float(np.dot(weights, grades[keep]) / weights.sum())
            variance = None
        if not math.isfinite(grade) or grade < 0:
            raise RuntimeError(f"{method} imerudisha grade isiyo sahihi")
        block_density = density_by_lithology.get(requested_domain, density)
        if block_density is None:  # defensive guard; validated above
            raise RuntimeError("Density haikuchaguliwa kwa domain hii")
        volume = block_size ** 3; tonnes = volume * block_density; metal_g = tonnes * grade
        include = grade >= cutoff
        block = {
            "x": float(point[0]), "y": float(point[1]), "z": float(point[2]),
            "block_size_m": block_size, "grade_gpt": grade,
            "bulk_density_t_m3": block_density, "volume_m3": volume,
            "tonnes": tonnes, "contained_gold_g": metal_g,
            "neighbour_count": int(len(keep)), "nearest_sample_m": float(d.min()),
            "above_cutoff": bool(include),
        }
        if variance is not None: block["kriging_variance"] = variance
        blocks.append(block)
        if include:
            estimated_volume += volume; estimated_tonnes += tonnes; contained_gold_g += metal_g
    if not blocks:
        raise ValueError("Hakuna block yenye majirani wa kutosha ndani ya search radius")

    collars_by = {str(c["hole_id"]): c for c in ds.get("collars", []) if c.get("kind") == "hole"}
    used_holes = sorted({r["hole_id"] for r in selected})
    imprecise = [h for h in used_holes
                 if collars_by.get(h, {}).get("gps_accuracy_m") is None
                 or float(collars_by[h]["gps_accuracy_m"]) > GOOD_COLLAR_GPS_M]
    weak_elevation_source = [h for h in used_holes
                             if collars_by.get(h, {}).get("elevation_source", "unknown") in (None, "unknown", "phone_gps")]
    short_composites = sum(1 for r in selected if r.get("bin_length_m", composite_length) < 0.5 * composite_length - 1e-9)
    warnings = [DISCLAIMER,
        ("IDW si kriging; hakuna variogram wala uncertainty model." if method == "idw" else "3D ordinary kriging ni exploratory; variogram, anisotropy na uncertainty zinahitaji geostatistical review."),
        (f"Density ya domain {requested_domain} = {density_by_lithology[requested_domain]:g} t/m³ imetoka kwenye density_by_lithology." if requested_domain in density_by_lithology else f"Density ya domain {requested_domain} = {density:g} t/m³ imetolewa wazi na mtumiaji; haijatokana na density measurements."),
        "Domain ni filter ya lithology ya downhole; boundaries za 3D hazijafungwa na geological surfaces.",
        "Downhole intervals zenye failed/unresolved QA/QC zimeondolewa; intervals zisizo na controls zimewekewa hali ya not_assessed.",
        "Assays zilizo chini ya detection limit zimeondolewa kwenye composites; raw values zimehifadhiwa, bila imputation.",
        "Tonnage na contained metal ni hesabu za blocks zilizokadiriwa tu, si resource statement.",
        "Blocks zisizokuwa na majirani wa kutosha zimeachwa bila estimate; usizihesabu kama zero grade."]
    if imprecise:
        warnings.append(f"Collars {len(imprecise)}/{len(used_holes)} hazina GPS ya usahihi wa ≤{GOOD_COLLAR_GPS_M:g} m. Hitilafu ya collar huhamia moja kwa moja kwenye block model; tumia DGPS/total station kwa maamuzi.")
    if weak_elevation_source:
        warnings.append(f"Collars {len(weak_elevation_source)}/{len(used_holes)} zina elevation source isiyothibitishwa au GPS ya simu. Thibitisha vertical datum na elevation kwa DGPS/DEM iliyorekebishwa/total station kabla ya kutegemea 3D Z.")
    if survey_notes:
        warnings.append(f"Trajectory ya mashimo {len(survey_notes)} imekadiriwa kwa extrapolation ya survey (angalia survey_assumptions); pima survey ya mwisho wa shimo.")
    if negative_clipped:
        warnings.append(f"Blocks {negative_clipped} zilipata kriging grade hasi na zimewekwa 0 (negative weights karibu na grades kubwa).")
    if method == "ordinary_kriging_3d":
        warnings.append("Kriging hutumia composites zote za domain kuamua weights; search_radius/neighbours hutumika kuchagua blocks na neighbour_count pekee.")
    average_grade = (contained_gold_g / estimated_tonnes) if estimated_tonnes > 0 else None
    # Leave-one-hole-out IDW validation: all composites from the held-out hole are
    # excluded from training to avoid adjacent-composite leakage within the same hole.
    cv_predictions = []
    hole_ids = sorted({str(row["hole_id"]) for row in selected})
    cv_folds = 0
    for held_hole in hole_ids:
        test_idx = [i for i, row in enumerate(selected) if str(row["hole_id"]) == held_hole]
        train_idx = [i for i, row in enumerate(selected) if str(row["hole_id"]) != held_hole]
        if not train_idx:
            continue
        cv_folds += 1
        train_xyz = xyz[train_idx]
        train_grades = grades[train_idx]
        for i in test_idx:
            distances = np.linalg.norm(train_xyz - xyz[i], axis=1)
            order = np.argsort(distances)[:min(max_neighbours, len(train_idx))]
            d = distances[order]
            g = train_grades[order]
            exact = np.where(d < 1e-8)[0]
            predicted = float(g[exact[0]]) if len(exact) else float(np.dot(1.0 / np.maximum(d, 1e-8) ** power, g) / (1.0 / np.maximum(d, 1e-8) ** power).sum())
            observed = float(grades[i])
            cv_predictions.append({"hole_id": held_hole, "observed_gpt": observed, "predicted_gpt": predicted, "error_gpt": predicted-observed})
    cv_errors = np.asarray([r["error_gpt"] for r in cv_predictions], dtype=float)
    cross_validation = {
        "method": "leave_one_hole_out_idw_diagnostic", "n": len(cv_predictions),
        "hole_count": len(hole_ids), "folds": cv_folds,
        "mean_error_gpt": float(cv_errors.mean()) if len(cv_errors) else None,
        "mae_gpt": float(np.abs(cv_errors).mean()) if len(cv_errors) else None,
        "rmse_gpt": float(np.sqrt(np.mean(cv_errors**2))) if len(cv_errors) else None,
        "predictions": cv_predictions,
        "warning": ("Leave-one-hole-out ya uchunguzi: composites zote za shimo lililojaribiwa zimeondolewa kwenye training. Si uthibitisho huru wa rasilimali; idadi ya mashimo na mpangilio wa sampling bado huathiri matokeo." if cv_folds >= 2 else "Cross-validation haikuhesabika: mashimo huru hayatoshi."),
    }
    cutoff_sensitivity = []
    for sensitivity_cutoff in sensitivity_cutoffs:
        chosen_blocks = [b for b in blocks if b["grade_gpt"] >= sensitivity_cutoff]
        tonnes = sum(b["tonnes"] for b in chosen_blocks)
        metal = sum(b["contained_gold_g"] for b in chosen_blocks)
        cutoff_sensitivity.append({"cutoff_grade_gpt": sensitivity_cutoff, "block_count": len(chosen_blocks),
            "volume_m3": sum(b["volume_m3"] for b in chosen_blocks), "tonnes": tonnes,
            "contained_gold_g": metal, "contained_gold_kg": metal/1000.0,
            "average_grade_gpt": metal/tonnes if tonnes else None})
    return {
        "method": "desurveyed_downhole_composites_3d_" + method + "_block_model",
        "estimation_method": method, "variogram_model": variogram_model if method == "ordinary_kriging_3d" else None,
        "fitted_variogram_parameters": fitted_variogram_parameters,
        "engine": "ChimbaSmart Resource Estimation (NumPy/PyKrige)",
        "crs": ds.get("crs"), "input_hash": ds.get("input_hash"),
        "dip_convention": str(dip_convention).lower() if dip_convention else "not_declared_no_negative_dips",
        "domain": requested_domain, "available_domains": domains,
        "composite_count": len(selected), "composites": selected,
        "block_count_estimated": len(blocks), "block_count_unestimated": unestimated,
        "blocks": blocks,
        "survey_assumptions": survey_notes,
        "quality": {
            "holes_used": len(used_holes), "collars_without_precise_gps": len(imprecise),
            "collars_with_weak_elevation_source": len(weak_elevation_source),
            "short_composites": short_composites, "negative_kriging_clipped": negative_clipped,
            "top_cut_applied_count": top_cut_count,
            "grid_cells": int(total_cells),
        },
        "downhole_assay_qa": {
            "intervals_in_dataset": sum(1 for row in ds.get("intervals", [])
                if row.get("kind") == "assay" and row.get("qa_role", "primary") == "primary"),
            "composites_used": len(selected),
            "intervals_blocked": sum(1 for row in ds.get("intervals", [])
                if row.get("kind") == "assay" and row.get("qa_role", "primary") == "primary"
                and row.get("qa_status") == "blocked"),
            "intervals_waived": sum(1 for row in ds.get("intervals", [])
                if row.get("kind") == "assay" and row.get("qa_role", "primary") == "primary"
                and row.get("qa_status") == "waived"),
            "controls": [check for check in ds.get("qa_checks", [])
                if check.get("source") == "downhole_interval"],
            "waivers": ds.get("qa_waivers", []),
        },
        "assumptions": {
            "composite_length_m": composite_length, "minimum_coverage": minimum_coverage,
            "block_size_m": block_size, "search_radius_m": search_radius,
            "idw_power": power, "estimation_method": method, "variogram_model": variogram_model if method == "ordinary_kriging_3d" else None, "bulk_density_t_m3": density,
            "selected_density_t_m3": density_by_lithology.get(requested_domain, density),
            "density_source": "density_by_lithology" if requested_domain in density_by_lithology else "explicit_user_input",
            "cutoff_grade_gpt": cutoff, "top_cut_grade_gpt": top_cut,
            "density_by_lithology": density_by_lithology, "minimum_neighbours": min_neighbours,
            "maximum_neighbours": max_neighbours,
            "allow_survey_extrapolation": allow_extrapolation, "merge_short_residual": merge_short,
            "density_is_user_supplied_constant": requested_domain not in density_by_lithology,
            "density_selected_by_lithology_domain": bool(density_by_lithology),
            "domain_is_selected_from_downhole_lithology_intervals": True,
            "downhole_qaqc_filtering_applied": True,
        },
        "cross_validation": cross_validation,
        "cutoff_sensitivity": cutoff_sensitivity,
        "top_cut": {"enabled": top_cut is not None, "grade_gpt": top_cut, "capped_composite_count": top_cut_count},
        "above_cutoff": {
            "volume_m3": estimated_volume, "tonnes": estimated_tonnes,
            "contained_gold_g": contained_gold_g,
            "contained_gold_kg": contained_gold_g / 1000.0,
            "average_grade_gpt": average_grade,
        },
        "warnings": warnings,
    }


def derive_gempy_contacts(ds: dict, padding_m: float = 10.0, *, dip_convention: str | None = None,
                          include_hole_ends: bool = False, allow_extrapolation: bool = True,
                          notes: list[str] | None = None) -> tuple[list[dict], list[float]]:
    """Derive named lithology contacts from logged drillhole interval boundaries.

    Only boundaries between two DIFFERENT logged units are geological contacts. The first interval
    start (collar/ground surface) and the last interval end (end of hole) are artefacts of where
    drilling began and stopped, so they are excluded unless ``include_hole_ends`` is True.
    """
    collars = {str(c["hole_id"]): c for c in ds.get("collars", []) if c.get("kind") == "hole"}
    surveys_by: dict[str, list[dict]] = defaultdict(list)
    lithology_by: dict[str, list[dict]] = defaultdict(list)
    for row in ds.get("surveys", []):
        surveys_by[str(row["hole_id"])].append(row)
    for row in ds.get("intervals", []):
        if row.get("kind") == "lithology" and row.get("value_text"):
            lithology_by[str(row["hole_id"])].append(row)
    contacts: list[dict] = []
    for hole_id, rows in lithology_by.items():
        collar = collars.get(hole_id)
        if not collar:
            continue
        rows = sorted(rows, key=lambda r: float(r["from_m"]))
        depths = sorted({float(r["from_m"]) for r in rows} | {float(r["to_m"]) for r in rows})
        if not depths:
            continue
        surveys = apply_dip_convention(surveys_by.get(hole_id, []), dip_convention, hole_id)
        coordinates = desurvey_hole(collar, surveys, depths, extrapolate=allow_extrapolation, notes=notes)
        for index, interval in enumerate(rows):
            lith = str(interval["value_text"]).strip().upper().replace(" ", "_")
            start = float(interval["from_m"]); end = float(interval["to_m"])
            if index == 0:
                if include_hole_ends:
                    contacts.append({"x": coordinates[start][0], "y": coordinates[start][1], "z": coordinates[start][2], "name": f"TOP_{lith}"})
            else:
                previous = str(rows[index - 1]["value_text"]).strip().upper().replace(" ", "_")
                if abs(float(rows[index - 1]["to_m"]) - start) < 1e-6 and previous != lith:
                    name = f"CONTACT_{previous}_TO_{lith}"
                    contacts.append({"x": coordinates[start][0], "y": coordinates[start][1], "z": coordinates[start][2], "name": name})
            if include_hole_ends and index == len(rows) - 1:
                contacts.append({"x": coordinates[end][0], "y": coordinates[end][1], "z": coordinates[end][2], "name": f"BASE_{lith}"})
    counts: dict[str, int] = defaultdict(int)
    for contact in contacts:
        counts[contact["name"]] += 1
    insufficient = {name: count for name, count in counts.items() if count < 3}
    if insufficient:
        details = ", ".join(f"{name}={count}" for name, count in sorted(insufficient.items()))
        raise ValueError(f"GemPy inahitaji angalau contact points 3 kwa kila surface; {details}. Ongeza drillholes/lithology logs.")
    if len(contacts) < 3:
        raise ValueError("Hakuna contacts za kijiolojia za kutosha: GemPy inahitaji mpaka kati ya lithologies mbili tofauti "
                         "(mfano ORE→WASTE) unaoonekana kwenye angalau drillholes 3. Rekodi lithology intervals zinazogusana.")
    coords = np.asarray([[c["x"], c["y"], c["z"]] for c in contacts], dtype=float)
    extent = []
    for axis in range(3):
        low = float(coords[:, axis].min()); high = float(coords[:, axis].max())
        pad = max(float(padding_m), (high - low) * 0.05, 1.0)
        extent.extend([low - pad, high + pad])
    # GemPy extent order is [xmin, xmax, ymin, ymax, zmin, zmax].
    return contacts, extent


def order_surfaces(contacts: list[dict], explicit: list[str] | None = None) -> list[str]:
    """Surface names ordered youngest/top first (GemPy ERODE stack order).

    Default assumption: undeformed, upright sequence, so higher mean elevation = younger. A
    structurally complex area (folds, overturned beds) needs an explicit ``surface_order``.
    """
    names = sorted({str(c.get("name", "Surface1")).strip() for c in contacts})
    if explicit:
        wanted = [str(n).strip() for n in explicit]
        if sorted(wanted) != names:
            raise ValueError("surface_order lazima iwe na surfaces zote bila kurudia: " + ", ".join(names))
        return wanted
    mean_z = {n: float(np.mean([float(c["z"]) for c in contacts if str(c.get("name", "Surface1")).strip() == n])) for n in names}
    return sorted(names, key=lambda n: (-mean_z[n], n))


def derive_orientations(contacts: list[dict]) -> list[dict]:
    """One best-fit-plane orientation (pole pointing up) per surface, from its contact points.

    GemPy cannot solve a structural group without orientation data. A plane fitted through contact
    points is a standard starting estimate, but it is an interpretation: review it geologically.
    """
    names = sorted({str(c.get("name", "Surface1")).strip() for c in contacts})
    result = []
    for name in names:
        pts = np.asarray([[float(c["x"]), float(c["y"]), float(c["z"])] for c in contacts
                          if str(c.get("name", "Surface1")).strip() == name], dtype=float)
        if len(pts) < 3:
            raise ValueError(f"Surface {name}: points 3 zinahitajika kukadiria orientation")
        centre = pts.mean(axis=0)
        _, singular, vt = np.linalg.svd(pts - centre)
        if singular[1] <= 1e-6 * max(singular[0], 1.0):
            raise ValueError(f"Surface {name}: contact points ziko mstari mmoja; orientation haiwezi kukadiriwa. "
                             "Ongeza shimo nje ya mstari au toa orientations wewe mwenyewe.")
        normal = vt[-1]
        if normal[2] < 0:
            normal = -normal
        result.append({"name": name, "x": float(centre[0]), "y": float(centre[1]), "z": float(centre[2]),
                       "pole_gx": float(normal[0]), "pole_gy": float(normal[1]), "pole_gz": float(normal[2]),
                       "fit_rms_m": float(singular[-1] / math.sqrt(len(pts)))})
    return result


# ---------------------------------------------------------------- field structure -> model inputs
def strike_dip_to_pole(strike_deg: float, dip_deg: float) -> tuple[float, float, float]:
    """Upward unit pole (E, N, Up) of a plane from strike (right-hand rule) and dip.

    RHR: the plane dips toward strike + 90. The upward normal of a plane tilts toward its dip direction
    (the east face of a roof slopes down to the east and its outward normal points east and up).
    """
    alpha = math.radians(_finite(strike_deg, "strike_deg") + 90.0)
    delta = math.radians(_finite(dip_deg, "dip_deg"))
    return (math.sin(delta) * math.sin(alpha), math.sin(delta) * math.cos(alpha), math.cos(delta))


def _angle_between_deg(a: tuple, b: tuple) -> float:
    dot = max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b))))
    return math.degrees(math.acos(dot))


def assign_field_orientations(field: list[dict], contacts: list[dict], max_distance_m: float = 250.0) -> tuple[list[dict], list[str]]:
    """Attach measured strike/dip to the nearest geological surface (horizontal distance).

    Field orientations carry only lat/lon (projected to e/n); a phone's altitude is unreliable, so the
    elevation is taken from the nearest contact point of the chosen surface. Measurements farther than
    max_distance_m from every contact point are not used and are reported.
    """
    notes: list[str] = []
    if not field or not contacts:
        return [], notes
    cxy = np.asarray([[float(c["x"]), float(c["y"])] for c in contacts], dtype=float)
    out: list[dict] = []
    skipped_far = skipped_missing = 0
    for item in field:
        if item.get("e") is None or item.get("n") is None:
            skipped_missing += 1
            continue
        d = np.hypot(cxy[:, 0] - float(item["e"]), cxy[:, 1] - float(item["n"]))
        index = int(np.argmin(d))
        if d[index] > max_distance_m:
            skipped_far += 1
            continue
        gx, gy, gz = strike_dip_to_pole(item["strike_deg"], item["dip_deg"])
        contact = contacts[index]
        out.append({"name": str(contact["name"]).strip(), "x": float(item["e"]), "y": float(item["n"]), "z": float(contact["z"]),
                    "pole_gx": gx, "pole_gy": gy, "pole_gz": gz, "source": "field"})
    if skipped_far:
        notes.append(f"Vipimo vya strike/dip {skipped_far} viko mbali zaidi ya {max_distance_m:g} m kutoka contacts zote na havikutumika.")
    if skipped_missing:
        notes.append(f"Vipimo {skipped_missing} havina nafasi ya projected (e/n) na havikutumika.")
    return out, notes


def resolve_orientations(contacts: list[dict], field: list[dict], max_distance_m: float = 250.0) -> tuple[list[dict], list[str], list[str]]:
    """Orientation data for every surface: measured strike/dip first, best-fit plane only where none exists.

    Returns (orientations, notes, derived_surface_names). Where both exist the angle between the measured pole
    and the contact plane is reported: a large angle means the logs and the structural readings disagree.
    """
    contacts = [{**c, "name": str(c.get("name", "Surface1")).strip()} for c in contacts]
    names = sorted({c["name"] for c in contacts})
    measured, notes = assign_field_orientations(field, contacts, max_distance_m)
    by_surface: dict[str, list[dict]] = defaultdict(list)
    for o in measured:
        by_surface[o["name"]].append(o)
    orientations = list(measured)
    derived_names: list[str] = []
    for name in names:
        subset = [c for c in contacts if c["name"] == name]
        try:
            plane = derive_orientations(subset)[0]
        except ValueError:
            plane = None
        if name in by_surface:
            if plane is not None:
                mean = np.mean([[o["pole_gx"], o["pole_gy"], o["pole_gz"]] for o in by_surface[name]], axis=0)
                norm = float(np.linalg.norm(mean))
                if norm > 1e-9:
                    angle = _angle_between_deg(tuple(mean / norm), (plane["pole_gx"], plane["pole_gy"], plane["pole_gz"]))
                    if angle > 25.0:
                        notes.append(f"Surface {name}: strike/dip za shambani zinatofautiana na plane ya contacts kwa ~{angle:.0f}° — hakiki logi na vipimo.")
            continue
        if plane is None:
            raise ValueError(f"Surface {name}: hakuna strike/dip za shambani karibu na contacts, na contacts ziko mstari mmoja; "
                             "ongeza kipimo cha strike/dip karibu na contact au shimo nje ya mstari.")
        plane = {**plane, "source": "derived_plane"}
        orientations.append(plane)
        derived_names.append(name)
        notes.append(f"Surface {name}: hakuna kipimo cha shambani; plane ya contacts imetumika (tafsiri, si kipimo).")
    return orientations, notes, derived_names


def derive_loop_inputs(contacts: list[dict], field: list[dict], extent: list[float],
                       max_distance_m: float = 250.0, max_value_points: int = 300) -> tuple[list[dict], list[list[float]], list[str]]:
    """LoopStructural constraints from drillhole contacts + structural readings.

    Gradient constraints come from resolve_orientations. Contact points become value constraints whose value is the
    surface mean elevation, i.e. the scalar field is treated as stratigraphic height (an upright, gently deformed
    sequence); folded or overturned sequences need hand-built constraints.
    """
    orientations, notes, _ = resolve_orientations(contacts, field, max_distance_m)
    constraints = [{"x": o["x"], "y": o["y"], "z": o["z"], "nx": o["pole_gx"], "ny": o["pole_gy"], "nz": o["pole_gz"]} for o in orientations]
    mean_z: dict[str, float] = {}
    for name in {str(c["name"]).strip() for c in contacts}:
        mean_z[name] = float(np.mean([float(c["z"]) for c in contacts if str(c["name"]).strip() == name]))
    step = max(1, math.ceil(len(contacts) / max_value_points))
    for contact in contacts[::step]:
        constraints.append({"x": float(contact["x"]), "y": float(contact["y"]), "z": float(contact["z"]), "val": mean_z[str(contact["name"]).strip()]})
    bounds = [[float(extent[0]), float(extent[2]), float(extent[4])], [float(extent[1]), float(extent[3]), float(extent[5])]]
    notes.append("LoopStructural: thamani za contacts = wastani wa elevation ya surface (mfuatano wima usio na mikunjo).")
    return constraints, bounds, notes


def nearest_distance_grid(xy: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """Distance (m) from every grid cell to its nearest sample; shape (len(ys), len(xs))."""
    out = np.empty((len(ys), len(xs)))
    for row, y in enumerate(ys):
        out[row] = np.hypot(xy[:, 0][None, :] - xs[:, None], (xy[:, 1] - y)[None, :]).min(axis=1)
    return out


def default_mask_distance(xy: np.ndarray) -> float:
    """2.5 x the median nearest-neighbour spacing: beyond that a surface is extrapolation, not interpolation."""
    if len(xy) < 2:
        return float("inf")
    d = np.hypot(xy[:, 0][:, None] - xy[:, 0][None, :], xy[:, 1][:, None] - xy[:, 1][None, :])
    np.fill_diagonal(d, np.inf)
    return float(2.5 * np.median(d.min(axis=1)))


def mask_grid(values, distance_grid: np.ndarray, max_distance_m: float) -> tuple[list[list], int]:
    """Replace cells farther than max_distance_m from any sample by None (JSON null). Returns (grid, masked_count)."""
    arr = np.asarray(values, dtype=float)
    far = distance_grid > max_distance_m
    arr = np.where(far | ~np.isfinite(arr), np.nan, arr)
    return [[None if not math.isfinite(v) else float(v) for v in row] for row in arr], int(far.sum())
