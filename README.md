# ChimbaSmart

Current engineering candidate: **ChimbaSmart v0.5.0-rc3**.

- Product overview and quickstart: [`ChimbaSmart_v0.5.0-rc3/README.md`](ChimbaSmart_v0.5.0-rc3/README.md)
- Codespaces handoff: [`ChimbaSmart_v0.5.0-rc3/CODESPACES_HANDOFF.txt`](ChimbaSmart_v0.5.0-rc3/CODESPACES_HANDOFF.txt)
- 3-D drillhole block model scope and limitations: [`ChimbaSmart_v0.5.0-rc3/docs/RESOURCE_BLOCK_MODEL.md`](ChimbaSmart_v0.5.0-rc3/docs/RESOURCE_BLOCK_MODEL.md)
- GemPy drillhole-to-surface workflow: [`ChimbaSmart_v0.5.0-rc3/docs/GEMPY_DRILLHOLE_MODEL.md`](ChimbaSmart_v0.5.0-rc3/docs/GEMPY_DRILLHOLE_MODEL.md)
- **Start here — audit, fixes and verification matrix:** [`docs/RC3_AUDIT_REPORT.md`](ChimbaSmart_v0.5.0-rc3/docs/RC3_AUDIT_REPORT.md)
- Pilot runbook (Codespaces → server → phones → field): [`docs/PILOT_RUNBOOK.md`](ChimbaSmart_v0.5.0-rc3/docs/PILOT_RUNBOOK.md)
- Mwongozo wa fundi (Kiswahili): [`docs/FIELD_GUIDE_SW.md`](ChimbaSmart_v0.5.0-rc3/docs/FIELD_GUIDE_SW.md)
- Older reports: [`docs/archive/`](ChimbaSmart_v0.5.0-rc3/docs/archive)

## One-command Codespaces verification

From the repository root:

```bash
chmod +x RUN_CHIMBASMART_CODESPACES.sh
./RUN_CHIMBASMART_CODESPACES.sh
```

This installs the Python 3.12 backend and scientific-engine dependencies, runs tests and migrations, builds the isolated engine worker image when Docker is available, synchronizes Capacitor, and builds testing APK/AAB artifacts when Android SDK and Java 21 are available. It does not push to GitHub unless explicitly run with `PUSH=1`.

**Release status:** This is an updated engineering source package based on RC2 (rc3 fixes and verification levels are in `docs/RC3_AUDIT_REPORT.md`), not a production-certified or commercially licensed release. The 2026-11-27 source-hardening work and exact local verification limits are recorded in the source report. The PWA/Capacitor Android path and separate Flutter prototype must not be confused. Read the source report, license status and scientific limitations before field use.


## Ukaguzi wa Codespaces (toleo la 28 Novemba 2026)

Tumia `./RUN_CHIMBASMART_CODESPACES.sh` kwa Python/backend + migrations pekee. Script hii imewekewa kikomo cha matumizi ya diski na inahitaji angalau 3 GB nafasi huru. Docker engine image, maktaba nzito za engines, Chromium e2e na Android APK/AAB huachwa kwa GitHub Actions; usiendeshe build nzito zote ndani ya Codespaces. Angalia `ChimbaSmart_v0.5.0-rc3/docs/RC3_NEXT_HARDENING_2026-11-28_SW.md` kwa kazi zilizofanywa na mapengo yaliyobaki.
