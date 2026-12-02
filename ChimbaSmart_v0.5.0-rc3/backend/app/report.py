import html, datetime, json
from .geo import compass

def _svg(rows, w=520, h=360):
    if not rows: return ""
    xs, ys = [r["e"] for r in rows], [r["n"] for r in rows]
    x0,x1,y0,y1=min(xs),max(xs),min(ys),max(ys)
    dx,dy=max(x1-x0,1.0),max(y1-y0,1.0)
    scale=min((w-80)/dx,(h-90)/dy)
    ox=w/2-(x0+x1)/2*scale; oy=h/2+(y0+y1)/2*scale
    s=[]
    for r in rows:
        col="#777" if r["grade"] is None else "#c0392b" if r["grade"]<.5 else "#e0a800" if r["grade"]<2 else "#1e8449"
        cx,cy=ox+r["e"]*scale,oy-r["n"]*scale
        s.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" fill="{col}"/><text x="{cx+8:.1f}" y="{cy+3:.1f}" font-size="9">{html.escape(r.get("sample_id",r.get("hole_id","")))}</text>')
    bar_m=next((m for m in (1,2,5,10,20,50,100,200,500,1000,2000,5000,10000,20000,50000) if scale and 40<=m*scale<=120),100)
    bar_px=bar_m*scale if scale else 90
    s.append(f'<path d="M{w-40} 55 V25 M{w-48} 34 L{w-40} 25 L{w-32} 34" stroke="#111" fill="none" stroke-width="2"/><text x="{w-45}" y="18" font-size="10">N</text>')
    s.append(f'<path d="M30 {h-25} h{bar_px}" stroke="#111" stroke-width="3"/><text x="30" y="{h-30}" font-size="9">{bar_m:.0f} m</text>')
    return f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" style="border:1px solid #999">{"".join(s)}</svg>'

def drill_summary(ds):
    """Per-hole completeness table used by the report (and a quick 3-D readiness check)."""
    surveys={}; assays={}; lith={}
    for s in ds.get("surveys", []): surveys.setdefault(str(s["hole_id"]), []).append(float(s["depth_m"]))
    for i in ds.get("intervals", []):
        bucket = assays if i.get("kind") == "assay" else lith
        bucket[str(i["hole_id"])] = bucket.get(str(i["hole_id"]), 0) + 1
    rows = []
    for c in ds.get("collars", []):
        if c.get("kind") != "hole": continue
        hid = str(c["hole_id"]); depths = sorted(surveys.get(hid, []))
        ready = bool(depths) and c.get("elevation_m") is not None
        rows.append({"hole_id": hid, "depth_m": c.get("depth_m"), "surveys": len(depths), "assays": assays.get(hid, 0),
                     "lithology": lith.get(hid, 0), "gps_accuracy_m": c.get("gps_accuracy_m"),
                     "ready_3d": "ndiyo" if ready else "hapana (survey/elevation)"})
    return sorted(rows, key=lambda r: r["hole_id"])

def build_html(user, rows, tr, plane, qa_checks=None, input_hash=None, drill_rows=None):
    tb = "".join(f'<tr><td>{html.escape(r.get("sample_id",r.get("hole_id","")))}</td><td>{html.escape(r["kind"])}</td><td>{r.get('depth') if r.get('depth') is not None else '—'}</td><td>{html.escape(r["rock"])}</td><td>{"" if r["grade"] is None else r["grade"]}</td></tr>' for r in rows)
    t = f'Madini yanaongezeka upande wa <b>{compass(tr["bearing"])}</b> ({tr["bearing"]:.0f}°), uhakika: {tr["confidence"]}.' if tr.get("ok") else tr.get("msg", "")
    p = f'Strike {plane["strike"]:.0f}°, Dip {plane["dip"]:.0f}° kuelekea {compass(plane["dip_dir"])}.' if plane else "Data hazitoshi kukadiria strike/dip."
    qa_checks=qa_checks or []
    qa_rows="".join(f"<tr><td>{html.escape(str(q.get('sample_id','')))}</td><td>{html.escape(str(q.get('role','')))}</td><td>{html.escape(str(q.get('status','')))}</td><td>{html.escape(str(q.get('detail','')))}</td></tr>" for q in qa_checks)
    qa_html=f"<h3>QA/QC</h3><table><tr><th>Sampuli</th><th>Role</th><th>Hali</th><th>Maelezo</th></tr>{qa_rows}</table>" if qa_checks else "<p class=n>QA/QC haijafanyiwa tathmini kwenye data hii.</p>"
    drill_html=""
    if drill_rows:
        body="".join(f"<tr><td>{html.escape(d['hole_id'])}</td><td>{d['depth_m'] if d['depth_m'] is not None else '—'}</td><td>{d['surveys']}</td><td>{d['assays']}</td><td>{d['lithology']}</td><td>{'—' if d['gps_accuracy_m'] is None else round(float(d['gps_accuracy_m']),1)}</td><td>{html.escape(d['ready_3d'])}</td></tr>" for d in drill_rows)
        drill_html=f"<h3>Mashimo (drillholes)</h3><table><tr><th>Shimo</th><th>Urefu (m)</th><th>Survey</th><th>Assay</th><th>Lithology</th><th>GPS ±m</th><th>Tayari kwa 3D</th></tr>{body}</table>"
    provenance=f"<p class=n>Input hash: {html.escape(str(input_hash))}</p>" if input_hash else ""
    method=f"<p class=n>Trend method: {html.escape(str(tr.get('method','not available')))}; sampuli zilizotumika: {tr.get('n_used',tr.get('n','—'))}; outliers excluded: {tr.get('outliers_excluded',0)}; sample type: {html.escape(str(tr.get('sample_type','—')))}</p>"
    return f"""<html lang=sw><meta charset=utf-8><style>body{{font-family:sans-serif;margin:30px}}table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #bbb;padding:5px;font-size:12px}}h1{{color:#0f4c47}}.n{{color:#666;font-size:11px}}</style>
<h1>Ripoti ya Sampuli</h1><p>Mtumiaji: {html.escape(user)} | Tarehe: {datetime.date.today()}</p>{_svg(rows)}
<h3>Mwelekeo</h3><p>{t}</p><p>{p}</p>{method}{qa_html}{drill_html}{provenance}<h3>Sampuli za uso</h3>
<table><tr><th>Namba ya sampuli</th><th>Aina</th><th>Kina (m)</th><th>Mwamba</th><th>g/t</th></tr>{tb}</table>
<p class=n>Ripoti hii ni muhtasari wa data zilizowekwa na mtumiaji. Si makadirio ya rasilimali (si JORC/NI 43-101). Makadirio yanategemea idadi na ubora wa sampuli.</p></html>"""

def build_job_html(user, project, dataset, job):
    result=json.loads(job.result_json) if job.result_json else {}
    params=json.loads(job.params_json or "{}")
    counts=dataset.get("processing_counts",{})
    project_rows=[
        ("Project",project.get("project_name") or project.get("project_id")),
        ("Mine/site",project.get("mine_site_name") or "—"),
        ("Country/location",", ".join(x for x in (project.get("country"),project.get("location_name")) if x) or "—"),
        ("CRS",dataset.get("crs") or project.get("projected_crs") or "unknown"),
        ("Coordinate units",project.get("coordinate_units") or "unknown"),
        ("Elevation datum",project.get("elevation_datum") or "unknown"),
        ("Samples",len(dataset.get("samples",[]))),
        ("Drillholes",sum(1 for row in dataset.get("collars",[]) if row.get("kind")=="hole")),
        ("Downhole intervals",len(dataset.get("intervals",[]))),
        ("QA/QC controls",len([row for row in dataset.get("qa_checks",[]) if row.get("source")=="downhole_interval"])),
        ("Project QA waivers",len(dataset.get("qa_waivers",[]))),
        ("Blocked downhole assays",counts.get("downhole_assay_interval_blocked_count",0)),
        ("Waived downhole assays",counts.get("downhole_assay_interval_waived_count",0)),
    ]
    project_table="".join(
        f"<tr><th>{html.escape(str(key))}</th><td>{html.escape(str(value))}</td></tr>"
        for key,value in project_rows
    )
    warnings=list(dict.fromkeys(
        (json.loads(job.warnings_json or "[]") if job.warnings_json else [])
        +result.get("warnings",[])
        +dataset.get("processing_warnings",[])
    ))
    warning_list="".join(f"<li>{html.escape(str(warning))}</li>" for warning in warnings) or "<li>None recorded.</li>"
    diagnostics={
        key:result.get(key) for key in
        ("cross_validation","fitted_variogram_parameters","chi2","relative_rms_percent",
         "absolute_rms_ohm_m","downhole_assay_qa","quality","assumptions")
        if result.get(key) is not None
    }
    categories=[
        "Measured: raw field and laboratory records remain in the project database.",
        "Derived: coordinate projections, desurveyed positions and composites are calculated values.",
        "Model estimates: the persisted job result is an exploratory estimate, not a measured value.",
        "Synthetic demonstration: not asserted unless explicitly identified by the job parameters.",
    ]
    category_list="".join(f"<li>{html.escape(text)}</li>" for text in categories)
    return f"""<html lang=en><meta charset=utf-8><style>body{{font-family:sans-serif;margin:30px}}table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #bbb;padding:5px;font-size:12px;text-align:left}}h1{{color:#0f4c47}}.n{{color:#666;font-size:11px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}</style>
<h1>Scientific engine job report</h1>
<p>Generated for {html.escape(user)} on {datetime.date.today().isoformat()}</p>
<h2>Project and survey metadata</h2><table>{project_table}</table>
<h2>Execution provenance</h2><table>
<tr><th>Job</th><td>{html.escape(str(job.id))}</td></tr>
<tr><th>Engine</th><td>{html.escape(str(job.engine))}</td></tr>
<tr><th>Engine version</th><td>{html.escape(str(job.engine_version or "unknown"))}</td></tr>
<tr><th>Input hash</th><td>{html.escape(str(job.input_hash or "unknown"))}</td></tr>
<tr><th>Execution status</th><td>{html.escape(str(job.status))}</td></tr>
<tr><th>Review status</th><td>{html.escape(str(job.review_state))}</td></tr>
</table>
<h2>Parameters</h2><pre>{html.escape(json.dumps(params,sort_keys=True,indent=2,default=str))}</pre>
<h2>Diagnostics and QA/QC</h2><pre>{html.escape(json.dumps(diagnostics,sort_keys=True,indent=2,default=str))}</pre>
<h2>Data categories</h2><ul>{category_list}</ul>
<h2>Warnings and limitations</h2><ul>{warning_list}</ul>
<p class=n>Exploratory output only; it is not a Mineral Resource or Reserve statement and has not been independently validated unless stated by separate evidence.</p>
</html>"""

def to_pdf(doc):
    try:
        from weasyprint import HTML
        return HTML(string=doc).write_pdf(), "application/pdf"
    except Exception as exc:
        raise RuntimeError("PDF engine haipatikani au imeshindwa; ripoti haijatolewa kama PDF.") from exc
