"""Strict CSV parser for drillhole collars, surveys, assay intervals and lithology intervals."""
from __future__ import annotations
import csv, io, json
from pydantic import ValidationError
from .typed import (CollarIn, SurveyIn, IntervalIn, DensityMeasurementIn,
                    GeologicalStructureIn, GeophysicalSurveyIn, ERTElectrodeIn, ERTMeasurementIn)

MAX_ROWS = 5000
MAX_BYTES = 10 * 1024 * 1024
SPECS = {
    "collar": (CollarIn, {"hole_id", "lat", "lon", "depth_m"}, {"hole_id", "kind", "lat", "lon", "elevation_m", "depth_m", "gps_accuracy_m", "elevation_source", "crs"}),
    "survey": (SurveyIn, {"hole_id", "depth_m", "azimuth_deg", "dip_deg"}, {"hole_id", "depth_m", "azimuth_deg", "dip_deg"}),
    "assay": (IntervalIn, {"hole_id", "from_m", "to_m", "value_num"}, {"hole_id", "from_m", "to_m", "value_num", "unit"}),
    "lithology": (IntervalIn, {"hole_id", "from_m", "to_m", "lithology"}, {"hole_id", "from_m", "to_m", "lithology"}),
    "density": (DensityMeasurementIn, {"density_t_m3", "method"}, {"density_t_m3","specific_gravity","method","domain","quality","sample_id","hole_id","lat","lon","depth_m","provenance"}),
    "structure": (GeologicalStructureIn, {"kind", "lat", "lon"}, {"kind","lat","lon","elevation_m","strike_deg","dip_deg","dip_direction_deg","confidence","domain","provenance","measurement_note","gps_accuracy_m","measurement_at_utc","measurement_method"}),
    "ert_survey": (GeophysicalSurveyIn, {"survey_id"}, {"survey_id","method","array_type","electrode_spacing_m","lat","lon","datum","field_metadata"}),
    "ert_electrode": (ERTElectrodeIn, {"survey_id","electrode_index","easting","northing"}, {"survey_id","electrode_index","electrode_id","easting","northing","elevation_m","quality"}),
    "ert_measurement": (ERTMeasurementIn, {"survey_id"}, {"survey_id","sequence","a_index","b_index","m_index","n_index","electrode_a","electrode_b","electrode_m","electrode_n","current_a","voltage_v","apparent_resistivity_ohm_m","quality"}),
}

def parse_drillhole_csv(raw: bytes, record_type: str) -> dict:
    if record_type not in SPECS:
        return {"ok": False, "record_type": record_type, "rows": [], "errors": ["Aina ya CSV lazima iwe collar, survey, assay au lithology."], "row_count": 0}
    if not raw or len(raw) > MAX_BYTES:
        return {"ok": False, "record_type": record_type, "rows": [], "errors": [f"Faili liwe na data na lisizidi {MAX_BYTES // (1024*1024)} MB."], "row_count": 0}
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {"ok": False, "record_type": record_type, "rows": [], "errors": ["CSV lazima iwe UTF-8 (BOM inaruhusiwa)."], "row_count": 0}
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if not reader.fieldnames:
        return {"ok": False, "record_type": record_type, "rows": [], "errors": ["CSV haina header."], "row_count": 0}
    headers = [str(h or "").strip().lower() for h in reader.fieldnames]
    if len(headers) != len(set(headers)):
        return {"ok": False, "record_type": record_type, "rows": [], "errors": ["Header zina majina yanayojirudia."], "row_count": 0}
    Model, required, allowed = SPECS[record_type]
    missing = sorted(required - set(headers)); unknown = sorted(set(headers) - allowed)
    if missing or unknown:
        errors=[]
        if missing: errors.append("Safu zinazokosekana: " + ", ".join(missing))
        if unknown: errors.append("Safu zisizotambulika: " + ", ".join(unknown))
        return {"ok": False, "record_type": record_type, "rows": [], "errors": errors, "row_count": 0}
    rows=[]; errors=[]; seen=set()
    try:
        parsed_rows=list(reader)
    except csv.Error as exc:
        return {"ok": False, "record_type": record_type, "rows": [], "errors": [f"CSV format si sahihi: {exc}"], "row_count": 0}
    for line, rawrow in enumerate(parsed_rows, start=2):
        if len(rows) + len(errors) >= MAX_ROWS:
            errors.append(f"Idadi imezidi kikomo cha {MAX_ROWS} mistari."); break
        if None in rawrow:
            errors.append(f"Mstari {line}: una thamani nyingi kuliko header.")
            continue
        row={str(k).strip().lower(): (v.strip() if isinstance(v,str) else v) for k,v in rawrow.items()}
        if not any(v not in (None, "") for v in row.values()):
            continue
        payload={k:v for k,v in row.items() if v not in (None, "")}
        if record_type=="ert_survey" and "field_metadata" in payload:
            try:
                payload["field_metadata"]=json.loads(payload["field_metadata"])
            except json.JSONDecodeError:
                errors.append(f"Mstari {line}: field_metadata lazima iwe JSON object.")
                continue
        if record_type == "collar": payload.setdefault("kind", "hole")
        if record_type == "assay": payload.update(kind="assay", value_num=payload.get("value_num"), value_text=None)
        elif record_type == "lithology": payload.update(kind="lithology", value_num=None, value_text=payload.pop("lithology", None), unit="")
        try:
            item=Model.model_validate(payload)
            clean=item.model_dump()
            if record_type == "collar":
                key=(clean["hole_id"].strip().upper(), "collar")
            elif record_type == "survey":
                key=(clean["hole_id"].strip().upper(), clean["depth_m"])
            elif record_type == "density":
                key=(clean["method"].strip().upper(), clean["sample_id"] if clean["sample_id"] else clean["hole_id"] or str(line))
            elif record_type == "structure":
                key=(clean["kind"], clean["lat"], clean["lon"], clean["strike_deg"], clean["dip_deg"])
            elif record_type == "ert_survey":
                key=(clean["survey_id"].strip().upper(),)
            elif record_type == "ert_electrode":
                key=(clean["survey_id"].strip().upper(), clean["electrode_index"])
            elif record_type == "ert_measurement":
                key=(clean["survey_id"].strip().upper(), clean["sequence"])
            else:
                key=(clean["hole_id"].strip().upper(), clean["kind"], clean["from_m"], clean["to_m"])
            if key in seen: raise ValueError("Rekodi inayojirudia ndani ya faili")
            seen.add(key)
            rows.append(clean)
        except (ValidationError, ValueError, TypeError) as exc:
            if isinstance(exc, ValidationError): detail="; ".join(f"{'.'.join(map(str,e['loc']))}: {e['msg']}" for e in exc.errors()[:3])
            else: detail=str(exc)
            errors.append(f"Mstari {line}: {detail}")
    # Check overlaps and survey monotonicity before any database write.
    if record_type == "survey":
        by_hole={}
        for r in rows: by_hole.setdefault(r["hole_id"].upper(), []).append(r["depth_m"])
        for hole, depths in by_hole.items():
            if len(depths) != len(set(depths)): errors.append(f"Shimo {hole}: survey depth inajirudia.")
    if record_type in ("assay", "lithology"):
        by_hole={}
        for r in rows: by_hole.setdefault(r["hole_id"].upper(), []).append((r["from_m"],r["to_m"]))
        for hole, intervals in by_hole.items():
            ordered=sorted(intervals)
            for a,b in zip(ordered,ordered[1:]):
                if b[0] < a[1]-1e-9: errors.append(f"Shimo {hole}: intervals zinagongana ({a[0]}–{a[1]} na {b[0]}–{b[1]} m).")
    return {"ok": not errors and bool(rows), "record_type": record_type, "rows": rows, "errors": errors, "row_count": len(rows)}
