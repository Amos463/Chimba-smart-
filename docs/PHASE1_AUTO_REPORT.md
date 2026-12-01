# Phase 1 repository hygiene report

Verification date: 2026-12-01

## Confirmed baseline

- Repository root: `/workspaces/Chimba-smart-`.
- Working branch: `chimbasmart/rc4-phase1-source-cleanup`.
- Baseline commit: `e676d16e2e3829657c2c104f956df29d59bd8a0c`.
- The prior cleanup commit did not remove the application's `.venv-py312` from
  Git: 5,888 files (337 MB on disk) remained tracked.
- No `.env` secret file, database, PID file, or runtime log was tracked. The
  tracked environment files were `.env.example` templates only.

## Changes

- Added ignore coverage for `.venv` directories with versioned suffixes.
- Removed the tracked `.venv-py312` files from the Git index without deleting
  the local environment files.
- Added a Backend CI guard to reject tracked Python virtual environments and
  verify the `.venv-py312` ignore rule.
- Included both repository ignore files in Backend CI path filters.

## Verification

| Check | Result | Evidence |
|---|---|---|
| Virtual-environment hygiene | PASS | `git ls-files` reports zero tracked `.venv*` entries; `git check-ignore` matches `.venv-py312/bin/python`; local path remains present. |
| Python compilation | PASS | Backend app, migrations, and tests passed `compileall` with Python 3.12.11. |
| Shell syntax | PASS | `bash -n` passed for project shell scripts. |
| Diff whitespace | PASS | `git diff --check` passed. |
| Backend pytest suite | BLOCKED | Selected system interpreter has no `pytest` module; no test assertions ran. |
| Frontend JavaScript syntax | BLOCKED | Node.js is unavailable in this Codespace. |
| Docker Compose configuration | BLOCKED | Docker CLI is unavailable in this Codespace. |
| Dependency audit | NOT RUN | Not part of the focused repository-hygiene verification. |

The GitHub Actions workflows remain the available route for checks that require
pytest dependencies, Node.js, Docker, Redis, PostGIS, or browser tooling. A
successful local compilation is not evidence that those tests passed.
