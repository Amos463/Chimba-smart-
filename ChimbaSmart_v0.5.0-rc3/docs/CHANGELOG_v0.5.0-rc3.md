# v0.5.0-rc3 (2026-11-28)
Engineering candidate on top of rc2. Full detail and verification levels: `RC3_AUDIT_REPORT.md`.

**Field app:** single-flight token refresh (no random logouts), GPS best-fix with accuracy gate, negative-dip guard,
hole overview screen, client-side drillhole validation, next sample number, recent analysis jobs, 3 s offline
fallback, PNG/maskable icons.
**Engines:** `dip_convention`, survey extrapolation with warnings, residual-composite merge, vectorised block search
(200k cells), kriging negative clip, collar-GPS quality flags, GemPy orientations + stratigraphic order, geological
contacts only (no collar/EOH pseudo-surfaces by default), `scripts/verify_engines.py`.
**Backend:** project-takeover fix, job de-duplication/expiry/list, conflict replacement re-projection, JSON 413,
login hardening, prod secret validation, CSP/HSTS/Permissions-Policy, Swagger off in prod, 12-char passwords, `/ready` checks.
**Ops:** non-root images with fonts + healthchecks, Compose SMTP/restart/Redis-health/CORS for Android, optional Caddy HTTPS,
CI: UI smoke, Compose validation, engine acceptance artifact.
**Behaviour changes:** `derive_gempy_contacts` no longer emits `TOP_`/`BASE_` unless `include_hole_ends=true`;
password minimum is 12; global user role must be `admin` or `field_user`; finished jobs are no longer returned for new
identical requests; residual composite bins are merged.

**Engines ↔ app (added late in rc3):** field strike/dip now drive GemPy (nearest-surface assignment, elevation from contacts, disagreement with the
contact plane is flagged); LoopStructural can be run from the app (gradients from strike/dip + contact value constraints); pyGIMLi ERT input screen;
`GET /projects/{id}/engine-readiness` + readiness screen; IDW and kriging 2-D leave far-from-sample cells blank; small-sample kriging warning;
orientations are projected (e/n) in the dataset; `verify_engines.py` covers the new paths.
