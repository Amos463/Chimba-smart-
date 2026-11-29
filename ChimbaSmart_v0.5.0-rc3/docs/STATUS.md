# Status — v0.5.0-rc3 (2026-11-28)

Engineering candidate. NOT production-certified, NOT licensed for sale (licensing deferred by owner decision).

| Area | State |
|---|---|
| Field PWA (capture, drillholes, offline, sync, hole overview) | Implemented; UI smoke 25/25 in Chromium vs API stub |
| Backend API / RBAC / sync / jobs | Implemented; rc3 fixes reviewed statically, **tests must run in CI/Codespaces** |
| Resource block model (IDW / 3-D OK) | Implemented; IDW verified numerically; kriging needs PyKrige run |
| GemPy / LoopStructural / pyGIMLi / PyKrige adapters | Present and reachable from the app; field strike/dip feed GemPy/Loop; **real-library acceptance not run** (`scripts/verify_engines.py`) |
| Android (Capacitor) | Builds in CI per rc1 evidence; physical-device acceptance NOT RUN |
| Flutter | Prototype only |
| Server deployment, HTTPS, SMTP, backup+restore incl. photos | Defined (PILOT_RUNBOOK); NOT RUN |

Next: PILOT_RUNBOOK sections A→E. Evidence and every limitation: `RC3_AUDIT_REPORT.md`.
