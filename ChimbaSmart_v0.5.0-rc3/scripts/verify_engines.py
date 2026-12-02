#!/usr/bin/env python3
"""Runtime acceptance of the scientific engines against their REAL libraries.

Why this exists: engine adapters call third-party APIs (GemPy, LoopStructural, pyGIMLi, PyKrige).
Unit tests with stubs cannot prove those calls are correct. This script runs each engine on a small
synthetic problem with a KNOWN answer and writes engine-verification-report.json.

Run (inside the engine image or an environment with requirements-open-source-engines.txt):
    cd backend && python ../scripts/verify_engines.py            # exit 1 on any FAIL
    python ../scripts/verify_engines.py --require-all            # also exit 1 on SKIP (library missing)
In the worker image:  docker compose run --rm engine-worker python scripts/verify_engines.py --require-all
"""
import json, math, os, sys, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
for candidate in (os.getcwd(), os.path.join(HERE, "..", "backend"), os.path.join(HERE, "..")):
    if os.path.isdir(os.path.join(candidate, "app", "engines")):
        sys.path.insert(0, os.path.abspath(candidate)); break

import numpy as np
from app.engines import ENGINES
from app.engines.resource import estimate_blocks, derive_gempy_contacts, derive_loop_inputs

RESULTS = []


def case(name):
    def wrap(fn):
        def run():
            started = time.time()
            try:
                detail = fn()
                RESULTS.append({"name": name, "status": "PASS", "detail": detail or "", "seconds": round(time.time() - started, 2)})
            except ImportError as exc:
                RESULTS.append({"name": name, "status": "SKIP", "detail": f"library missing: {exc}", "seconds": round(time.time() - started, 2)})
            except Exception as exc:  # noqa: BLE001 - we want every failure recorded
                if isinstance(exc, RuntimeError) and "haijasakinishwa" in str(exc):   # engine reports a missing optional library
                    RESULTS.append({"name": name, "status": "SKIP", "detail": str(exc), "seconds": round(time.time() - started, 2)}); return
                RESULTS.append({"name": name, "status": "FAIL", "detail": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc(limit=6),
                                "seconds": round(time.time() - started, 2)})
        run.__name__ = fn.__name__
        return run
    return wrap


def layered_dataset(grid=3, rows=2, spacing=60.0):
    """Vertical holes through OVERBURDEN / WASTE / ORE with gently dipping contacts and a grade trend."""
    collars, surveys, intervals = [], [], []
    for i in range(grid * rows):
        hole = f"V{i + 1}"; e = (i % grid) * spacing; n = (i // grid) * spacing
        top_waste = 10.0 + 0.04 * e            # contact depths grow eastwards (dipping contacts)
        top_ore = 40.0 + 0.04 * e + 0.02 * n
        collars.append({"hole_id": hole, "kind": "hole", "e": e, "n": n, "elevation_m": 500.0, "depth_m": 100.0, "gps_accuracy_m": 1.0})
        surveys += [{"hole_id": hole, "depth_m": 0.0, "azimuth_deg": 0.0, "dip_deg": 90.0}, {"hole_id": hole, "depth_m": 100.0, "azimuth_deg": 0.0, "dip_deg": 90.0}]
        for a, b, lith in ((0.0, top_waste, "OVERBURDEN"), (top_waste, top_ore, "WASTE"), (top_ore, 100.0, "ORE")):
            intervals.append({"hole_id": hole, "from_m": a, "to_m": b, "kind": "lithology", "value_num": None, "value_text": lith})
        intervals.append({"hole_id": hole, "from_m": top_ore, "to_m": 100.0, "kind": "assay", "value_num": 1.0 + 0.5 * (i % grid) + 0.25 * (i // grid), "unit": "g/t"})
    return {"collars": collars, "surveys": surveys, "intervals": intervals, "samples": [], "orientations": [], "crs": "EPSG:32736", "input_hash": "verify-engines"}


@case("resource_block_model IDW (known geometry)")
def check_idw():
    ds = layered_dataset()
    r = estimate_blocks(ds, {"domain": "ORE", "composite_length_m": 5, "block_size_m": 20, "search_radius_m": 90, "density_by_lithology": {"ORE": 2.85}})
    z = [b["z"] for b in r["blocks"]]
    assert r["block_count_estimated"] > 0 and r["above_cutoff"]["tonnes"] > 0
    assert min(z) < 500.0 and max(z) < 500.0, "ore blocks must lie BELOW the collar elevation"
    assert all(math.isfinite(b["grade_gpt"]) and b["grade_gpt"] >= 0 for b in r["blocks"])
    return f"{r['block_count_estimated']} blocks, {r['above_cutoff']['tonnes']:.0f} t"


@case("resource_block_model top-cut, LOO cross-validation, cutoff sensitivity, density by lithology")
def check_resource_quality_diagnostics():
    ds = layered_dataset()
    r = estimate_blocks(ds, {"domain": "ORE", "composite_length_m": 10, "block_size_m": 30,
        "search_radius_m": 120, "top_cut_grade_gpt": 2.0, "density_by_lithology": {"ORE": 2.85},
        "sensitivity_cutoffs_gpt": [0.0, 0.5, 1.0, 2.0]})
    assert r["top_cut"]["enabled"] and r["top_cut"]["capped_composite_count"] > 0
    assert r["cross_validation"]["n"] == r["composite_count"]
    assert len(r["cutoff_sensitivity"]) == 4
    assert all(b["bulk_density_t_m3"] == 2.85 for b in r["blocks"])
    return f"{r['composite_count']} composites; CV RMSE={r['cross_validation']['rmse_gpt']:.4f}; {len(r['cutoff_sensitivity'])} cut-offs"


@case("resource_block_model 3-D ordinary kriging (PyKrige)")
def check_ok3d():
    ds = layered_dataset()
    r = estimate_blocks(ds, {"domain": "ORE", "composite_length_m": 10, "block_size_m": 30, "search_radius_m": 120, "estimation_method": "ordinary_kriging_3d", "density_by_lithology": {"ORE": 2.85}})
    assert r["block_count_estimated"] > 0 and all("kriging_variance" in b for b in r["blocks"])
    return f"{r['block_count_estimated']} blocks, variogram params {r['fitted_variogram_parameters']}"


@case("resource_block_model dip convention (down_negative == down_positive)")
def check_dip_convention():
    a = layered_dataset(); b = layered_dataset()
    for row in a["surveys"]: row["dip_deg"] = 70.0; row["azimuth_deg"] = 45.0
    for row in b["surveys"]: row["dip_deg"] = -70.0; row["azimuth_deg"] = 45.0
    params = {"domain": "ORE", "composite_length_m": 10, "block_size_m": 30, "search_radius_m": 120, "density_by_lithology": {"ORE": 2.85}}
    ra = estimate_blocks(a, {**params, "dip_convention": "down_positive"}); rb = estimate_blocks(b, {**params, "dip_convention": "down_negative"})
    assert ra["above_cutoff"]["tonnes"] == rb["above_cutoff"]["tonnes"]
    try:
        estimate_blocks(b, params); raise AssertionError("negative dips without a declared convention must be refused")
    except ValueError as exc:
        assert "dip_convention" in str(exc)
    return "conventions agree; undeclared negative dip refused"


def _field_orientations(ds):
    """Measured strike/dip consistent with the layered dataset: contacts deepen eastwards (slope 0.04) => dip east, strike north."""
    import math
    return [{"e": e, "n": n, "strike_deg": 0.0, "dip_deg": math.degrees(math.atan(0.04)), "kind": "compass"} for e, n in ((30.0, 30.0), (90.0, 30.0))]


@case("gempy using MEASURED strike/dip from the field")
def check_gempy_field_orientations():
    engine = ENGINES["gempy"]
    ds = layered_dataset(); ds["orientations"] = _field_orientations(ds)
    contacts, extent = derive_gempy_contacts(ds, 10.0)
    ds["_contacts"] = contacts; ds["_gempy_extent"] = extent
    r = engine.run(ds, {"resolution": [16, 16, 16]})
    assert r["field_orientation_count"] >= 1 and r["surface_mesh_count"] >= 1
    return f"{r['field_orientation_count']} field orientations, derived fallback={r['orientations_derived']}"


@case("loopstructural from drillhole contacts + field strike/dip")
def check_loop_from_drillholes():
    engine = ENGINES["loopstructural"]
    ds = layered_dataset(); ds["orientations"] = _field_orientations(ds)
    contacts, extent = derive_gempy_contacts(ds, 10.0)
    constraints, bounds, notes = derive_loop_inputs(contacts, ds["orientations"], extent)
    ds["_loop_constraints"] = constraints; ds["_loop_extent"] = bounds
    assert engine.validate(ds) == [], engine.validate(ds)
    r = engine.run(ds, {"constraints": constraints, "extent": bounds, "grid_size": 8, "nelements": 800})
    assert r["finite_value_count"] > 0
    return f"{len(constraints)} constraints, {r['finite_value_count']} finite values, {r['surface_mesh_count']} surfaces"


@case("idw 2-D leaves cells far from samples blank")
def check_idw_mask():
    engine = ENGINES["idw"]
    pts = [(0, 0), (20, 0), (0, 20), (20, 20), (1000, 1000), (1020, 1000), (1000, 1020)]
    ds = {"samples": [{"sample_id": f"S{i}", "kind": "soil", "e": float(x), "n": float(y), "grade": float(i + 1), "assay_unit": "g/t", "assay_status": "ok", "qa_status": "not_assessed"} for i, (x, y) in enumerate(pts)],
          "crs": "EPSG:32736", "input_hash": "m", "orientations": [], "collars": [], "surveys": [], "intervals": []}
    r = engine.run(ds, {"grid_size": 20})
    assert r["masked_cells"] > 0 and any(v is None for row in r["values"] for v in row)
    return f"{r['masked_cells']} cells masked at {r['max_distance_m']:.0f} m"


@case("pykrige 2-D ordinary kriging")
def check_pykrige():
    engine = ENGINES["pykrige"]
    ds = {"samples": [{"sample_id": f"S{i}", "kind": "rock_chip", "e": float(i % 3) * 100.0, "n": float(i // 3) * 100.0, "grade": float(i + 1), "assay_unit": "g/t"} for i in range(9)],
          "crs": "EPSG:32736", "input_hash": "v", "collars": [], "surveys": [], "intervals": [], "orientations": []}
    assert engine.validate(ds) == []
    r = engine.run(ds, {"grid_size": 6, "variogram_model": "spherical"})
    assert len(r["values"]) == 6 and len(r["variance"]) == 6
    return "grid 6x6"


@case("gempy from drillhole contacts (derived orientations + stratigraphic order)")
def check_gempy_derived():
    engine = ENGINES["gempy"]
    ds = layered_dataset()
    contacts, extent = derive_gempy_contacts(ds, 10.0)
    ds["_contacts"] = contacts; ds["_gempy_extent"] = extent
    assert engine.validate(ds) == [], engine.validate(ds)
    r = engine.run(ds, {"resolution": [16, 16, 16]})
    assert r["surface_mesh_count"] >= 1
    assert r["surface_order"][0] == "CONTACT_OVERBURDEN_TO_WASTE", r["surface_order"]   # higher surface first
    assert r["orientations_derived"] is True
    zmin, zmax = extent[4], extent[5]
    for mesh in r["surface_meshes"]:
        v = np.asarray(mesh["vertices"], float)
        assert np.isfinite(v).all() and v[:, 2].min() >= zmin - 1 and v[:, 2].max() <= zmax + 1, "mesh outside model extent"
    return f"{r['surface_mesh_count']} meshes, order {r['surface_order']}"


@case("gempy explicit surface (library smoke test)")
def check_gempy_explicit():
    engine = ENGINES["gempy"]
    contacts = [{"x": 20, "y": 50, "z": -20}, {"x": 50, "y": 50, "z": -20}, {"x": 80, "y": 50, "z": -20}, {"x": 50, "y": 20, "z": -20}]
    ds = {"crs": "EPSG:32736", "input_hash": "g", "_contacts": contacts, "_gempy_extent": [0, 100, 0, 100, -100, 0],
          "orientations": [{"x": 50, "y": 50, "z": -20, "pole_gx": 0, "pole_gy": 0, "pole_gz": 1}]}
    r = engine.run(ds, {"resolution": [10, 10, 10]})
    assert r["surface_mesh_count"] >= 1 and len(r["surface_meshes"][0]["vertices"]) >= 3
    return "ok"


@case("loopstructural (Claudius dataset)")
def check_loop():
    from LoopStructural.datasets import load_claudius
    data, bb = load_claudius(); engine = ENGINES["loopstructural"]
    mid = data.iloc[len(data) // 2]
    constraints = [{"x": float(bb[0, 0]), "y": float(bb[0, 1]), "z": float(bb[0, 2]), "nx": 0, "ny": 0, "nz": 1},
                   {"x": float(bb[1, 0]), "y": float(bb[1, 1]), "z": float(bb[1, 2]), "nx": 0, "ny": 0, "nz": 1},
                   {"x": float(mid["X"]), "y": float(mid["Y"]), "z": float(mid["Z"]), "nx": 0, "ny": 0, "nz": 1}]
    ds = {"crs": "EPSG:28350", "input_hash": "l", "orientations": [], "_loop_constraints": constraints, "_loop_extent": [bb[0].tolist(), bb[1].tolist()]}
    assert engine.validate(ds) == []
    r = engine.run(ds, {"constraints": constraints, "extent": [bb[0].tolist(), bb[1].tolist()], "grid_size": 5, "nelements": 500})
    assert r["finite_value_count"] > 0
    return f"{r['finite_value_count']} finite values"


@case("pygimli ERT forward simulation")
def check_pygimli():
    engine = ENGINES["pygimli"]
    electrodes = [[-2, 0, 0], [-1, 0, 0], [0, 0, 0], [1, 0, 0], [2, 0, 0]]
    measurements = [{"a": 0, "b": 1, "m": 3, "n": 2}, {"a": 0, "b": 1, "m": 2, "n": 3}, {"a": 3, "b": 2, "m": 1, "n": 0}]
    ds = {"crs": "EPSG:32736", "input_hash": "p", "orientations": [], "_geophysics_electrodes": electrodes, "_geophysics_measurements": measurements}
    assert engine.validate(ds) == []
    r = engine.run(ds, {"electrodes": electrodes, "measurements": measurements})
    assert len(r["rhoa"]) == 3 and all(v > 0 for v in r["rhoa"])
    assert r["analysis_type"] == "forward_simulation_only" and r["inversion_supported"] is False
    return f"forward rhoa={[round(v, 2) for v in r['rhoa']]}; separate measured inversion case tested"


@case("pygimli measured-data ERT inversion")
def check_pygimli_inversion():
    engine = ENGINES["pygimli"]
    electrodes = [[-2, 0, 0], [-1, 0, 0], [0, 0, 0], [1, 0, 0], [2, 0, 0]]
    measurements = [
        {"a": 0, "b": 1, "m": 3, "n": 2, "rhoa": 100.0},
        {"a": 0, "b": 1, "m": 2, "n": 3, "rhoa": 100.0},
        {"a": 3, "b": 2, "m": 1, "n": 0, "rhoa": 100.0},
    ]
    ds = {"crs": "EPSG:32736", "input_hash": "p-inversion", "orientations": []}
    r = engine.run(ds, {"analysis_type": "inversion", "electrodes": electrodes,
                        "measurements": measurements, "relative_error": 0.03,
                        "lambda": 20, "max_iterations": 3})
    assert r["analysis_type"] == "measured_data_inversion"
    assert r["inversion_supported"] is True
    assert r["mesh_cell_count"] > 0
    assert len(r["model_resistivity_ohm_m"]) > 0
    return f"{r['mesh_cell_count']} mesh cells; chi2={r['chi2']}; relRMS={r['relative_rms_percent']}%"


def main():
    require_all = "--require-all" in sys.argv
    for fn in (check_idw, check_idw_mask, check_dip_convention, check_resource_quality_diagnostics, check_ok3d, check_pykrige, check_gempy_derived, check_gempy_field_orientations,
               check_gempy_explicit, check_loop, check_loop_from_drillholes, check_pygimli, check_pygimli_inversion):
        fn()
    report = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "python": sys.version.split()[0],
              "engines": {n: {"adapter_ready": e.adapter_ready, "library_installed": e.library_installed, "version": e.version} for n, e in ENGINES.items()},
              "results": RESULTS}
    with open("engine-verification-report.json", "w") as fh:
        json.dump(report, fh, indent=2, default=str)
    width = max(len(r["name"]) for r in RESULTS)
    for r in RESULTS:
        print(f"{r['status']:5} {r['name']:<{width}}  {r['seconds']:>6}s  {r['detail']}")
        if r["status"] == "FAIL": print(r.get("trace", ""))
    failed = [r for r in RESULTS if r["status"] == "FAIL"]; skipped = [r for r in RESULTS if r["status"] == "SKIP"]
    print(f"\n{len(RESULTS) - len(failed) - len(skipped)} passed, {len(failed)} failed, {len(skipped)} skipped -> engine-verification-report.json")
    sys.exit(1 if failed or (require_all and skipped) else 0)


if __name__ == "__main__":
    main()
