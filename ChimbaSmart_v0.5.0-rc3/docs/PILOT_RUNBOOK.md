# Pilot runbook (rc3) — from zip to first field day

## A. In Codespaces (about 30–60 min) — do this BEFORE any server
1. Upload the zip contents to your GitHub repository (replace the old files), open a Codespace.
2. `chmod +x RUN_CHIMBASMART_CODESPACES.sh && ./RUN_CHIMBASMART_CODESPACES.sh`
3. Read the output. Required green: backend pytest (all files, especially `test_rc3_hardening.py`),
   `alembic check`, PWA UI smoke (25/25), `verify_engines.py`.
4. In the app open Uchambuzi → *Angalia utayari wa data* with your test project: every ✗ is a data or server gap to close before the pilot.
5. Open the GitHub **Actions** tab: *Backend CI* (includes Playwright e2e), *Engine CI* (download the artifact
   `engine-verification-report-N`). Send me every FAIL line; each is a precise adapter/test fix, not a redesign.

## B. Server (a small VM: 2 vCPU / 4 GB is enough for a pilot; 8 GB if using GemPy/LoopStructural)
1. Point a DNS name at the VM; open ports 80/443; install Docker.
2. `cp .env.example .env` and set: `POSTGRES_PASSWORD`, `JWT_SECRET` (`openssl rand -base64 48`), `DOMAIN`,
   SMTP_* (needed for password reset). Keep `CORS_ORIGINS` as is for the Android app.
3. `docker compose --profile https up -d --build`
4. First admin: `docker compose exec api python -m app.cli create-user admin 'a-long-password-12+' --role admin`
5. Checks: `https://DOMAIN/ready` returns 200 with database, redis, attachments `ok`; log in from a phone browser;
   request a password reset and confirm the email arrives.
6. Backup now and test restore on a scratch machine (`scripts/backup_postgres.sh`, `scripts/restore_postgres_verify.sh`);
   also copy the `attachments_data` volume — photos are NOT in the database dump.

## C. Android app
Build the APK from GitHub Actions (*Android build*), set the API URL to `https://DOMAIN`, install on two phones.
Acceptance on each phone: GPS fix ≤10 m outdoors, camera photo attaches, airplane-mode capture of a sample and a
drillhole, close/reopen app, reconnect → records appear on the server, no duplicates.

## D. First field week (pilot rules)
* One geologist owns data quality; everyone else uses roles `field_technician` / `geologist`.
* Agree the **dip convention** once and write it on the first page of every log book (see FIELD_GUIDE_SW.md).
* Take collar coordinates and elevation with DGPS/total station where decisions depend on 3-D models.
* Review every 3-D result with the original logs; treat the warnings list as a checklist.
* Daily: look at "Hali ya mashimo" and the conflicts list; weekly: backup + restore drill.

## E. Go / no-go for the pilot
GO when A is fully green, B step 5–6 pass, and C passes on two phones. NO-GO if any of: restore not tested,
SMTP not working, any engine you plan to demonstrate shows FAIL in the verification report.
