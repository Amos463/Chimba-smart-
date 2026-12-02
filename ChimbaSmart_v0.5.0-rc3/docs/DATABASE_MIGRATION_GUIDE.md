# Database migration guide

The application uses SQLAlchemy models and Alembic. PostgreSQL/PostGIS is the
production database. SQLite is supported for local tests/development only.
Migration history through `0013_downhole_assay_qaqc` is expected at this
revision.

## Pre-deployment checklist

1. Confirm the target database and application version; never point test
   commands at a production URL.
2. Create and verify a PostgreSQL custom-format backup and an attachment copy.
3. Review the migration source for data changes and obtain approval.
4. Pause writes/jobs or use the documented maintenance window.
5. Run `alembic upgrade head` from the backend environment, then `alembic check`.
6. Verify `GET /ready`, authentication, record sync and a small permitted job.

Compose's API command invokes `alembic upgrade head` before Uvicorn. For an
explicit migration operation use:

```bash
docker compose run --rm --no-deps api alembic upgrade head
```

Local validation:

```bash
cd backend
DATABASE_URL=sqlite:////tmp/chimbasmart-migration.db AUTO_CREATE_TABLES=0 alembic upgrade head
DATABASE_URL=sqlite:////tmp/chimbasmart-migration.db AUTO_CREATE_TABLES=0 alembic check
DATABASE_URL=sqlite:////tmp/chimbasmart-migration.db AUTO_CREATE_TABLES=0 alembic downgrade 0012_geological_data_extension
DATABASE_URL=sqlite:////tmp/chimbasmart-migration.db AUTO_CREATE_TABLES=0 alembic upgrade head
```

PostgreSQL/PostGIS upgrade, PostGIS-column checks and `0013` downgrade/re-upgrade
are exercised by `backend/tests/test_postgres_postgis.py` when
`TEST_POSTGRES_URL` points to a disposable database. Do not run that test against
a live database.

## Rollback

Downgrades of `0013_downhole_assay_qaqc` drop the QA/QC columns introduced by
that migration. Once populated, those fields contain user data: do not downgrade
after ingestion unless the owner explicitly approves the data loss and has a
verified backup. Restore a backup to an isolated database for rollback
rehearsal; do not treat schema reversibility as proof of data preservation.
