# Task 05: F7 `shared_tenant` Isolation

**Status:** blocked-by-prerequisite  
**Milestone:** F7  
**Created:** 2026-08-10

## Objective

Implement framework-owned tenant scoping so tenant-aware apps cannot leak records across tenants in any supported read, write, search, report-like, fixture, Desk, API, or website data path.

## Prerequisites

- Tasks 03 and 04 complete.
- Immutable Request/Document/Meta context boundaries proven.
- Approved tenant-scope metadata contract from the F7 spec.

## Scope

- Add tenant registry/lifecycle and request tenant resolution.
- Add `tenant_scope` metadata and compiler-owned `tenant_id` storage injection.
- Apply tenant predicates centrally to create/get/list/update/delete/archive/link search and fixture operations.
- Restrict physical schema customization in shared mode.
- Validate app tenancy compatibility at install/upgrade.
- Add complete negative isolation tests and doctor checks.

## Explicit Non-Goals

- No developer-authored tenant filters.
- No schema-per-tenant mode.
- No cross-tenant administrator access without an explicit audited platform policy.
- No business organization model beyond the minimum tenant identity/lifecycle.

## Affected Paths

- `galaxy/config.py`, `galaxy/bootstrap/kernel.py`
- `galaxy/core/metadata.py`, `galaxy/model/compiler.py`, `galaxy/model/meta_service.py`
- `galaxy/document/`, `galaxy/fixtures/`, `galaxy/app_runtime/`
- `galaxy/web/`, `galaxy/commands/doctor.py`, `galaxy/cli.py`
- comprehensive tenant conformance tests under `tests/`

## Implementation Steps

1. Define global/site/tenant metadata semantics and immutable tenant identity.
2. Add tenant Core records and safe provisioning/status transitions.
3. Inject `tenant_id` only for tenant-scoped table DocTypes in shared mode.
4. Make document/query APIs require a tenant context where scope demands it.
5. Apply tenant scope before user filters and permissions.
6. Prevent tenant mutation, forged tenant IDs, and cross-tenant child/link operations.
7. Test all positive and negative paths with colliding IDs/names.
8. Add doctor checks for missing columns/indexes and context enforcement.

## Acceptance Tests

- Tenant A cannot list/get/search/link/update/archive/delete/export Tenant B data.
- Forged `tenant_id` input is rejected as system-controlled.
- Child rows and Link targets cannot cross tenant boundaries unless metadata explicitly permits a global target.
- Cache keys include tenant and permission versions.
- Missing tenant context fails closed.

## Verification Commands

```bash
python -m pytest tests -k tenant
python -m pytest tests/test_document_service_live.py tests/test_resource_api_live.py tests/test_fixtures_live.py
python -m compileall galaxy tests
python -m ruff check .
python -m pytest
```

## Security, Migration, and Deployment Impact

Security: highest-risk data isolation change; require human review and adversarial tests.  
Migration: adds tenant records, columns, indexes, and backfill policy; preview and explicit approval required.  
Deployment: existing sites remain `database_per_site` unless deliberately converted; no automatic mode switch.

## Rollback Notes

Do not drop `tenant_id` or merge tenant data. Disable shared-mode provisioning and retain tenant columns/records until a reviewed forward migration is available.
