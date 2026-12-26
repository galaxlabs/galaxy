# Task 04: MySQL Live Conformance

**Status:** ready / immediate-next  
**Milestone:** F3/F7 hardening  
**Created:** 2026-08-10

## Objective

Prove that MySQL/MariaDB supports the same logical F3-F6 and document runtime behavior, or explicitly downgrade unsupported capabilities without hidden PostgreSQL branches.

## Prerequisites

- Task 03 explicit `db_type` and `database_per_site` identity contract completed and verified.
- Approved live MySQL/MariaDB test service.
- Driver added to declared dependencies before use.

## Scope

- Add a pinned MySQL driver through `pyproject.toml`.
- Route all services through dialect/query abstractions.
- Remove PostgreSQL-only SQL from shared document, fixture, app, doctor, and API paths.
- Add live bootstrap, migration, app, fixture, document, API, and doctor conformance tests.
- Validate non-transactional DDL failure/recovery behavior.

## Explicit Non-Goals

- No claim that PostgreSQL schemas equal MySQL schemas byte-for-byte.
- No schema-per-tenant emulation.
- No weakening of parameterization or identifier validation.
- No shared tenancy until the logical suite is green.

## Affected Paths

- `pyproject.toml`
- `galaxy/config.py`, `galaxy/db/`, `galaxy/database/`
- `galaxy/document/service.py`
- `galaxy/fixtures/service.py`
- `galaxy/app_runtime/service.py`
- `galaxy/commands/doctor.py`
- DB-aware fixtures and new MySQL live tests under `tests/`

## Implementation Steps

1. Define the supported MySQL/MariaDB version and driver.
2. Create DB-neutral query/introspection helpers for current psycopg-specific paths.
3. Implement safe role/grant provisioning for a site database.
4. Normalize type/default/index differences and verify drift stability.
5. Exercise migration failure after partial non-transactional DDL and Task 02 recovery.
6. Parameterize the logical foundation suite by backend.
7. Mark genuinely unsupported features through capabilities, never silent fallback.

## Acceptance Tests

- Fresh bootstrap and re-bootstrap pass on MySQL/MariaDB.
- Migration preview/apply/drift, app lifecycle, fixtures, CRUD, child tables, links, API, and doctor match logical PostgreSQL outcomes.
- A non-transactional DDL failure produces recoverable, truthful state.
- PostgreSQL remains fully green.

## Verification Commands

```bash
python -m pytest tests/test_db_unit.py tests/test_dialect_defaults.py
python -m pytest tests -m mysql_live
python -m pytest tests -m postgres_live
python -m compileall galaxy tests
python -m ruff check .
python -m pytest
```

## Security, Migration, and Deployment Impact

Security: least-privilege MySQL grants and escaped/validated identifiers are mandatory.  
Migration: no cross-engine in-place conversion; each site remains on its configured engine.  
Deployment: adds a driver and backend matrix; operators must provision and back up MySQL independently.

## Rollback Notes

Sites already created on MySQL cannot be rolled back to PostgreSQL by configuration change. Roll back code only after preserving a compatible release for those sites, or treat MySQL support as unreleased until the gate passes.
