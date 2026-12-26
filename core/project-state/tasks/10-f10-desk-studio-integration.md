# Task 10: F10 Desk/Studio Final Integration

**Status:** partial / prerequisite-limited  
**Milestone:** F10  
**Created:** 2026-08-10

## Objective

Complete Desk and introduce Studio as service clients for app/module/DocType/page/component authoring, migration preview/apply, and operational status without direct raw Core metadata writes or browser-provided SQL.

## Prerequisites

- Tasks 01 and 03-09 complete.
- Metadata, tenant, permission, audit, website, file, and session contracts stable.

## Scope

- Finish Desk list filtering, pagination, saved views, readable states, and permission-aware actions.
- Build Studio flows for App, Module, DocType, fields/layout, Website Page, and Component.
- Separate metadata save from schema preview/apply.
- Show plan hash, risk, warnings, approvals, recovery impact, operation status, and drift.
- Ensure every UI operation calls an existing or explicit new service/API boundary.

## Explicit Non-Goals

- No raw SQL, Python eval, shell, or filesystem browser.
- No direct `__DocType`/`__DocField` mutation from route handlers.
- No business application builders beyond foundation metadata/page contracts.
- No client framework rewrite.

## Affected Paths

- `galaxy/web/` routes, handlers, templates, and static JS/CSS
- new Studio service/API modules under `galaxy/`
- `galaxy/model/meta_service.py`, `galaxy/migration/service.py`, `galaxy/app_runtime/service.py`
- website/component/file/auth/permission integrations
- UI, API, lifecycle, migration, permission, and browser-level tests under `tests/`

## Implementation Steps

1. Define Studio command APIs that return validation reports and plans, never executable SQL input.
2. Add app/module/DocType draft and validation workflows.
3. Save candidate metadata with version/revision controls.
4. Present migration preview and approval according to risk and environment.
5. Add operation progress/history/recovery links and post-apply metadata invalidation.
6. Add page/component and attachment-aware authoring on F8 services.
7. Apply role/field/action policy and audit every privileged operation.
8. Run the Foundation V2 acceptance demo end-to-end.

## Acceptance Tests

- Studio creates a demo app/module/Customer DocType with Link and child Table fields.
- Metadata save does not execute DDL; migration preview/apply is explicit and plan-bound.
- Generic API and Desk render the same compiled fields immediately after apply.
- A Custom Field survives app upgrade and appears consistently in Desk/API.
- Studio cannot bypass tenant, permission, CSRF, step-up, audit, or migration approval controls.
- Direct raw Core metadata DB reads/writes are absent from Desk/Studio routes.

## Verification Commands

```bash
python -m pytest tests -k "desk or studio or migration or app_lifecycle or resource"
python -m compileall galaxy tests
python -m ruff check .
python -m pytest
# Run the documented Foundation V2 acceptance demo against a disposable site.
```

## Security, Migration, and Deployment Impact

Security: privileged metadata/schema UI requires permissions, CSRF, step-up for high risk, audit, and rate limits.  
Migration: Studio orchestrates existing migration contracts; any new draft/version tables require additive kernel migrations.  
Deployment: ship local compiled assets, invalidate caches after activation, and expose Studio only to authorized roles.

## Rollback Notes

Disable Studio routes and retain authored metadata, operation records, and applied schemas. Desk/API should continue consuming the same compiled metadata; never reverse applied schema automatically.

## 2026-08-12 Partial Implementation Evidence

- Added `/studio/doctypes/new` and collection-level new-definition draft save.
- Added absent-base validation, table/name collision checks, installed Link/child
  target validation and server SQL preview output.
- Added guarded activation for new site-owned additive Class A plans only.
- Added retry completion when DDL was recorded but metadata synchronization failed.
- Added dedicated field properties panel, default Data fieldtype, type-specific
  option guidance, zero-value preservation and child-row condition rendering.
- Added non-null/indexed child linkage and blocked direct orphan child CRUD.
- Live acceptance creates/activates a child and parent Table DocType, verifies
  generated columns, renders the new parent form/child grid, and persists ordered
  rows through the API.
- `python -m pytest -q`: 464 passed.

Remaining F10 work includes source-owned upgrade routing, Class B/C approval and
step-up, multi-candidate atomic parent/child activation, Studio operation history,
and full permission/rate-limit integration after prerequisite tasks.
