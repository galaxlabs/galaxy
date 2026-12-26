# Task 06: F8 Website/Public Runtime

**Status:** blocked-by-prerequisite  
**Milestone:** F8  
**Created:** 2026-08-10

## Objective

Extend safe asset and `www` discovery into a public request runtime with filesystem pages, dynamic Website metadata, declarative components, protected routes, and Guest/Portal-aware data access.

## Prerequisites

- F7 tenant context and query enforcement complete.
- Active app route/asset registries and lifecycle recovery stable.

## Scope

- Serve active content-hashed assets under `/assets` from the registry.
- Resolve public routes in the Master Pack order.
- Render installed `www` pages safely through Jinja.
- Add Website Page, Website Route, and Website Component metadata plus `ComponentService`.
- Implement declarative DocType list/detail components through authorized services.
- Add publish windows, access modes, cache keys, and route invalidation.

## Explicit Non-Goals

- No arbitrary Python, SQL, or template filesystem access from page metadata.
- No full CMS/page-builder Studio in this task.
- No Guest access to private DocTypes.
- No client SPA framework.

## Affected Paths

- `galaxy/website/`, `galaxy/assets/`
- `galaxy/core/metadata.py`, `galaxy/bootstrap/kernel.py`
- `galaxy/web/__init__.py` and new website handlers/templates
- `galaxy/app_runtime/service.py`
- `galaxy/document/` or a central QueryService boundary
- website, route, component, Guest, and asset tests under `tests/`

## Implementation Steps

1. Define active route and asset resolution from persisted registries.
2. Add public route dispatch after protected/API/Desk routes.
3. Verify file hashes and root confinement before rendering/serving.
4. Add dynamic page/route/component metadata and compilation.
5. Build a fixed component registry with validated prop schemas.
6. Route DocType data components through tenant/permission-aware services.
7. Add publish/access/cache behavior and invalidation on app/page change.
8. Test collisions, traversal, private files, Guest denial, and tenant scope.

## Acceptance Tests

- Multiple app `www` pages render from active registry entries.
- `/api`, `/desk`, `/studio`, `/platform`, `/assets`, and private paths cannot be shadowed.
- Dynamic pages/components render deterministically and reject unknown props/types.
- Guest cannot read a private or tenant-inaccessible DocType.
- App disable removes routes/assets from resolution without deleting retained source state.

## Verification Commands

```bash
python -m pytest tests/test_website_routes.py tests/test_assets.py tests/test_app_lifecycle_live.py
python -m pytest tests -k "website or component or guest or asset"
python -m compileall galaxy tests
python -m ruff check .
python -m pytest
```

## Security, Migration, and Deployment Impact

Security: public parsing/rendering surface; enforce route, template, prop, data, and cache isolation.  
Migration: new Core metadata/tables require versioned migration.  
Deployment: `/assets` storage must be durable/shared or externally adapted for multi-worker deployments.

## Rollback Notes

Disable public dispatch and dynamic publication while retaining metadata and hashed assets. Do not delete site-owned pages during rollback.
