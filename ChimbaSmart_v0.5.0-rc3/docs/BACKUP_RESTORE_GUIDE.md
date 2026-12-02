# Backup and restore guide

PostgreSQL and attachments are separate persistence domains and both must be
backed up. Redis queues are operational state, not the authoritative record
store; schedule jobs after recovery if necessary.

## Backup

Run from a host/container with PostgreSQL client tools and network access to the
database:

```bash
export DATABASE_URL='postgresql://user:password@db-host:5432/chimbasmart'
export BACKUP_DIR=/secure/backups/chimbasmart
scripts/backup_postgres.sh
```

The helper also normalizes the Compose SQLAlchemy prefix
`postgresql+psycopg://` for libpq tools, creates a restrictive-permission
custom-format dump, validates its archive list, and only then publishes the
completed file. Encrypt and copy the archive off-host; retain keys separately.
Back up `ATTACHMENTS_DIR` with the same consistency point/retention. Record
checksums and backup timestamps without recording secrets.

## Restore rehearsal

Restore only to a newly provisioned, isolated, disposable database and a
disposable attachment directory. The helper uses `pg_restore --clean` and
replaces objects in its destination:

```bash
scripts/restore_postgres_verify.sh /secure/backups/chimbasmart/FILE.dump \
  'postgresql://user:password@localhost:5432/chimbasmart_restore_test'
```

The helper refuses obvious live-looking host/database strings, but this is not
a safety boundary. Independently inspect the destination before running it.
Restore attachments to an isolated directory; check row counts, PostGIS,
migrations, `/ready`, authentication, sample retrieval and a PDF report. Record
the result and elapsed time. Never use a production destination in a rehearsal.

## Current evidence

The earlier basic dump/restore note in `BACKUP_RESTORE.md` reports a verified
disposable PostGIS restore in a prior session. This task's environment has no
local Docker daemon or PostgreSQL server, so it cannot repeat the server-side
rehearsal locally. PostgreSQL client tools are available. The disposable
PostgreSQL backup/restore check passed in
[Backend CI run 46842690289](https://github.com/Amos463/Chimba-smart-/actions/runs/46842690289).
No attachment disaster-recovery or recovery-time objective has yet been
independently verified.
