# Task 03: F7 `database_per_site` Proof

**Status:** completed  
**Milestone:** F7  
**Created:** 2026-08-10  
**Completed:** 2026-08-10

## Objective

Turn the existing one-site/one-database convention into a verified isolation contract across configuration, engines, metadata caches, requests, documents, app lifecycle, and operations.

## Prerequisites

- Task 02 recovery invariants complete and verified on PostgreSQL.
- Two disposable PostgreSQL site databases and constrained runtime roles available.

## Scope

- Add explicit site database type and tenancy mode configuration.
- Resolve site before engine, metadata, document, cache, and filesystem state.
- Verify runtime roles cannot access the other site database.
- Add negative two-site tests for API, Desk, metadata, documents, apps, routes, assets, and cache invalidation.
- Add doctor checks for site identity, role/database ownership, and mode.

## Explicit Non-Goals

- No shared database or `tenant_id` yet.
- No schema-per-tenant mode.
- No platform-wide site registry or cloud provisioning UI.
- No cross-site superuser runtime connection.

## Affected Paths

- `galaxy/config.py`
- `galaxy/db/engine.py`, `galaxy/database/`
- `galaxy/model/meta_service.py`
- `galaxy/document/`, `galaxy/web/`
- `galaxy/app_runtime/`, `galaxy/assets/`, `galaxy/website/`
- `galaxy/commands/doctor.py`, `galaxy/cli.py`
- new multi-site conformance tests under `tests/`

## Implementation Steps

1. Add validated `db_type` and `tenancy_mode=database_per_site` to site config with safe upgrade handling for existing sites.
2. Centralize request-to-site resolution and engine acquisition.
3. Namespace all process caches and filesystem publication by site identity.
4. Assert metadata connection site identity against request context at each service boundary.
5. Provision two sites with different roles and overlapping DocType/document names.
6. Exercise every read/write/cache/invalidation path and prove no crossover.
7. Add doctor diagnostics and an acceptance fixture.

## Actual Implementation

- `SiteIdentity` validates explicit `db_type=postgresql` and `tenancy_mode=database_per_site`.
- Site selection fails closed when more than one site is available; Host/site mismatch returns 421 before database access.
- Runtime connection, engine, service, metadata/cache, migration/fixture plan and site-root fingerprints bind operations to the selected site identity.
- PostgreSQL site roles are restricted, ownership and ACLs are checked, `PUBLIC CONNECT` is revoked and cross-site connection is denied.
- Doctor verifies identity, database owner, runtime role, ACL, site root and service bindings.

## Completed Behavior

1. Formal two-site negative tests cover API, Desk, overlapping documents, metadata/cache, migration/fixture plans, app/recovery, routes/assets and rate limiting.
2. Ambiguous multi-site selection and Host/site mismatch fail closed without selecting or opening the first site's database.
3. Service, cache, plan, root, engine and connection fingerprints prevent selected-site state from being reused across identities.
4. Restricted runtime credentials cannot connect to the other site database.
5. `live.local` was explicitly rewritten/upgraded to the new site identity contract and its own-database ACL was repaired.

## Acceptance Tests

- Site A credentials cannot connect to or read Site B's database.
- Identical document names in both sites return only the selected site's data.
- Cache warmup/invalidation for one site does not change another site.
- App generation, assets, routes, fixtures, migration records, and doctor output remain site-local.
- Host/site mismatch fails closed rather than selecting the first site.

## Verification Commands

```bash
python -m pytest tests/test_config.py tests/test_db_live.py tests/test_meta_service_persistence.py
python -m pytest tests -k "site or isolation or resource or app_lifecycle"
python -m compileall galaxy tests
python -m ruff check .
python -m pytest
```

## Acceptance Evidence

- Focused T03 suite: 51 passed in 52.45s.
- Full suite: 412 passed in 234.52s.
- Targeted Ruff: passed.
- `python -m compileall galaxy tests`: passed.
- `live.local` config: explicitly rewritten/upgraded with `db_type=postgresql` and `tenancy_mode=database_per_site`.
- `live.local` own-database ACL: repaired.
- `galaxy doctor` on `live.local`: `RESULT HEALTHY`.

## Remaining Limitations

- `shared_tenant` mode and `tenant_id` enforcement are absent.
- MySQL live conformance is unproven.
- Jobs/events runtime and Website request runtime are not implemented; their runtime isolation tests were explicitly not applicable.
- A platform site registry is absent.
- Informational access to other databases does not classify whether those databases are managed Galaxy sites.

## Security, Migration, and Deployment Impact

Security: this is a primary isolation boundary; negative tests are mandatory.  
Migration: site config gains explicit mode/type; database data should not move.  
Deployment: every site needs validated config and its own constrained credentials before rollout.

## Rollback Notes

Preserve new config keys but allow the prior PostgreSQL default during rollback only for already validated sites. Do not merge databases or broaden role grants.
