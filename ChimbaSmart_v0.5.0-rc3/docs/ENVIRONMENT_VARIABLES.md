# Environment variables

Use the placeholder-only `.env.example` as a starting point. The real `.env`
is ignored by Git and must be kept private. The Compose file passes a fixed
PostgreSQL/PostGIS URL and Redis URL to each service.

| Variable | Required | Meaning / production notes |
|---|---:|---|
| `ENV` | Yes | Set to `prod` in Compose. Production config rejects missing/non-PostgreSQL `DATABASE_URL`, missing `REDIS_URL`, weak JWT secrets and wildcard CORS. |
| `DATABASE_URL` | Yes | SQLAlchemy URL, e.g. `postgresql+psycopg://user:password@db:5432/chimbasmart`. Must not use SQLite in production. URL-escape credentials if not URL-safe. |
| `POSTGRES_PASSWORD` | Yes | Compose database password. Generate a distinct hex secret; never reuse the JWT key. |
| `JWT_SECRET` | Yes | At least 32 random characters; placeholders and known weak strings are rejected in production. |
| `REDIS_URL` | Yes | Compose uses `redis://redis:6379/0`. Keep Redis private; it backs rate limiting, queues and engine-worker heartbeat. |
| `ATTACHMENTS_DIR` | Yes for persistence | Compose sets `/app/data/attachments` on a named volume. Back it up separately from PostgreSQL. |
| `CORS_ORIGINS` | If native clients | Comma-separated exact trusted origins; default Compose origins are localhost Capacitor origins. PWA is same-origin. Wildcard is rejected in production. |
| `FORWARDED_ALLOW_IPS` | Reverse proxy | Uvicorn proxy-header trust list. Compose defaults to `*` only because API port is loopback-only and Caddy is the trusted ingress. Do not expose that port publicly. |
| `DOMAIN` | HTTPS profile | Real DNS name pointing to the host; ports 80/443 must be reachable for Caddy TLS. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_USE_TLS` | Optional | Required to enable self-service password-reset email. Store SMTP credentials in a secret manager in hosted environments. |
| `JOB_STALE_MINUTES` | Optional | Stale queued/running job threshold; default 40 minutes. |
| `ACCESS_TOKEN_MINUTES`, `REFRESH_TOKEN_DAYS` | Optional | Access/refresh session lifetime; defaults 15 minutes / 7 days. |
| `MAX_REQUEST_BYTES` | Optional | Maximum request size, default 10 MiB. |
| `AUTO_CREATE_TABLES` | Optional | Defaults on for SQLite development and off for PostgreSQL; production schema changes use Alembic. |
| `FRONTEND_DIR` | Optional | Override static PWA path in custom packaging. |

Generate secret values with `openssl rand -hex 32`. The examples are
placeholders, not valid production values. Do not paste credentials into issue
comments, logs or source files.
