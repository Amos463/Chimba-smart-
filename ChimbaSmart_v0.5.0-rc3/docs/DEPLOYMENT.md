# Deployment status

The repository includes Docker Compose services for PostgreSQL/PostGIS, Redis, FastAPI, the standard RQ worker and isolated optional-engine worker. This configuration is an engineering deployment baseline, not a production deployment certification.

## Required environment

- `ENV=prod`
- `DATABASE_URL`
- `JWT_SECRET`
- `POSTGRES_PASSWORD`
- `CORS_ORIGINS`
- `ATTACHMENTS_DIR`
- `REDIS_URL`
- `ACCESS_TOKEN_MINUTES`
- `REFRESH_TOKEN_DAYS`
- `MAX_REQUEST_BYTES`

## HTTPS

Run behind an HTTPS reverse proxy. Forward the original client address and request ID. Restrict database and Redis ports to private networks.

## Database

Run `alembic upgrade head` during a controlled migration step before starting the new API generation. Create a verified backup before every migration.

## Workers

- Standard jobs use RQ queue `chimbasmart`.
- Heavy optional jobs (GemPy, LoopStructural, pyGIMLi, PyKrige) route to `chimbasmart-engines`, run by the separate `engine-worker` image.
- Redis queue routing is configured, but worker crash/retry/restart and API-to-worker-to-database acceptance have NOT RUN in a live deployment.
- PyGSLIB is not enabled; its official binary failed import validation and its source build is not compatible with Python 3.12. See `SERVER_ENGINE_DEPLOYMENT_REPORT.md`.

## Engine container

Build locally with `docker build -f backend/Dockerfile.engines -t chimbasmart-engine-worker .`. The image build itself must be verified by GitHub Actions before release; no Actions run is recorded yet.

## Operational requirements

- Terminate TLS at a maintained HTTPS reverse proxy and enforce secure forwarded headers.
- The Compose API port is bound to `127.0.0.1:8000`; publish it only through the HTTPS reverse proxy. Do not change this to `0.0.0.0` in production.
- Keep PostgreSQL and Redis on private networks; apply authentication, ACLs, TLS and firewall rules.
- Configure persistent, encrypted attachment storage and tested database/attachment backups.
- Configure monitoring for API health, worker queue depth, failed jobs, storage, database and Redis.
- Run migrations from a controlled deployment job after a verified backup.
- Do not use the development SQLite database for production.

Production secrets, domain, TLS certificate, monitoring, retention and restore objectives require owner configuration.


## rc3 deployment notes
* **HTTPS:** set `DOMAIN` in `.env` and run `docker compose --profile https up -d` (Caddy obtains certificates; ports 80/443).
* **Proxy headers:** the API image starts uvicorn with `--proxy-headers`; `FORWARDED_ALLOW_IPS` (default `*` in Compose)
  makes login rate limits use the real client IP. Do not publish port 8000 publicly when this is `*`.
* **SMTP_*** variables are passed to the API (password reset sends email only when `SMTP_HOST` is set).
* **CORS:** default `https://localhost,capacitor://localhost` = Android/iOS Capacitor app origins. The PWA served by
  the API is same-origin and needs no entry. Add other origins explicitly.
* **JWT_SECRET** must be ≥32 random characters; placeholders are refused in prod. Swagger/OpenAPI are disabled in prod.
* Images run as UID 10001. A pre-existing root-owned `attachments_data` volume from an older deployment must be
  re-owned: `docker compose run --rm --user root api chown -R 10001:10001 /app/data/attachments`.
* `GET /ready` verifies database, Redis and attachment storage in prod.
