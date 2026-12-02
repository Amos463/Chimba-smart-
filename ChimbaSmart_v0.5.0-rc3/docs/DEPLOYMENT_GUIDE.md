# Controlled pilot deployment guide

This is a reproducible Compose deployment recipe, not evidence that a VPS has
been provisioned or a field pilot has been accepted. Do not deploy until the
final-completion PR's CI checks pass and the project owner approves the target.

## Requirements and boundary

- Docker Engine with Docker Compose v2.
- A Linux host with persistent encrypted storage, host firewalling, TLS and
  monitored backups.
- PostgreSQL/PostGIS and Redis remain on the Compose-private network. The API
  port binds to `127.0.0.1:8000`; publish public web access only through Caddy
  with a real DNS name and working ports 80/443.
- Engine libraries (GemPy, LoopStructural, pyGIMLi, PyKrige) are substantial.
  Their memory/CPU needs depend on model resolution and input size; no
  production resource benchmark is available. Load-test representative work
  before choosing worker capacity.

## Configure secrets

```bash
cd ChimbaSmart_v0.5.0-rc3
cp .env.example .env
openssl rand -hex 32
```

Use separate randomly generated values for `POSTGRES_PASSWORD` and `JWT_SECRET`.
Edit `.env` with the values and real `DOMAIN`; do not commit or share the file.
Set only required Capacitor origins in `CORS_ORIGINS`. Never use `*` in
production. Review [environment variables](./ENVIRONMENT_VARIABLES.md).

## First start and upgrades

Back up the existing database and attachments before any upgrade. The API
container currently runs `alembic upgrade head` before starting Uvicorn; for a
controlled first start, you may run migrations explicitly first:

```bash
docker compose run --rm --no-deps api alembic upgrade head
docker compose --profile https up -d --build
docker compose ps
curl --fail https://$DOMAIN/ready
```

With the HTTPS profile, Caddy obtains/renews certificates for the configured
domain. Do not use the example domain. Verify `/ready` reports database, Redis
and attachment storage as ready. Create the first administrator only after the
API has initialized the schema:

```bash
docker compose exec api python -m app.cli create-user ADMIN_NAME 'LONG_RANDOM_PASSWORD' --role admin
```

Run the API, standard RQ worker and isolated scientific engine worker. The
`engine-worker` advertises its capabilities through a Redis heartbeat; verify
`/projects/{pid}/engine-readiness` after creating a project. A job that remains
queued or reports a missing worker must not be presented as executed.

## Updates and operations

1. Review the release diff and required migrations.
2. Verify a fresh backup and a restore to an isolated database/attachment copy.
3. Pull the approved branch/tag; do not deploy an unreviewed working branch.
4. Run controlled migrations and then restart services:
   `docker compose run --rm --no-deps api alembic upgrade head`,
   `docker compose --profile https up -d --build`.
5. Verify `/health`, `/ready`, login, worker heartbeat, one permitted job,
   result retrieval and PDF download.
6. Monitor API logs, worker queue depth, failed jobs, disk, attachments,
   PostgreSQL and Redis. Establish alerting and retention before field use.

Never expose port 5432 or 6379 publicly. Compose Caddy serves the PWA; the
Android Capacitor package uses the same PWA and must be configured with the
approved HTTPS API URL.

## Current verification boundary

GitHub Actions has built the isolated engine-worker image and tested Compose
configuration. Local Docker was unavailable during this completion task; no
Compose service startup, API image build, actual host deployment or VPS
procurement is claimed. The final-completion branch adds a CI Compose startup
and worker smoke check; cite its actual run status before deployment.
