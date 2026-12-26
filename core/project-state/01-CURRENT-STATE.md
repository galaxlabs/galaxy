# Current State

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** VERIFIED CURRENT STATE  
**Reconciled:** 2026-08-10  


**As of:** 2026-08-10  
**Version:** 0.1.0

## Executive state

Galaxy V1 has a tested PostgreSQL foundation through F6:

- F3: SQLAlchemy engine/dialect contracts, capabilities, normalized introspection, transactions, PostgreSQL live behavior and MySQL unit mappings.
- F4: canonical metadata loading/compilation/overlays/immutable bundles/MetaService.
- F5: logical migration planning and controlled execution with risk classes, plan hashes, expiry, approvals, locking, verification, records and drift detection.
- F6: strict app manifests, discovery/dependency resolution, install/upgrade/disable/enable, candidate metadata migration, fixtures, immutable assets and `www` route registration.
- T02 lifecycle recovery: deterministic reconciliation and action plans, audited resume/retry/adopt/cleanup/close actions, restart-safe replay, privilege checks, grouped CLI commands and read-only doctor residue checks.
- T03 `database_per_site`: explicit PostgreSQL site identity, fail-closed site selection, pre-database Host mismatch rejection, runtime resource binding, restricted per-site roles/ACLs, formal two-site negative isolation tests and expanded doctor checks.

Substantial pre-F7 work also exists:

- PostgreSQL `DocumentService` aggregate CRUD;
- authenticated `/api/v1/resource/...` CRUD and link search;
- metadata-driven Desk list/detail/new/edit forms, layout and child grids.
- normalized metadata detail envelopes and read-only `galaxy.cur_form` Desk
  inspection across explicit and compiler-generated form layouts.
- Frappe-informed document/meta separation: authored and standard fields are
  distinct, direct child metadata travels with the parent form bundle, and
  `galaxy.cur_form.doc` starts from the authorized server document.
- every operational form links to a universal DocType Builder that
  renders the same property/input/child-grid shell for every definition.
- kernel v9 governance tables (`__Metadata Draft`, `__Metadata Audit Event`,
  `__Migration Approval`) and a `MetadataAuthoringService` for draft save and
  server-owned migration preview; Builder controls save drafts and request
  previews, but apply remains disabled until approval and activation checks pass.
- the DocField child grid in the DocType Builder presents every selected field as
  an editable row with the full 42-type catalog and 37 editable properties;
  adding a field, saving a draft, and previewing its migration plan works
  end-to-end without DDL execution.
- the DocType Builder uses a Frappe-style grouped layout: 9 aligned tabs
  (Identity, Storage, Naming, Lifecycle, Behavior & API, Fields, Permissions,
  Relations, Views & Schema) with equal-width property grids, built with existing
  Tailwind + vanilla JS (no Vue dependency).
- the DocType Builder is reorganized to a Frappe-style 5-tab structure (Detail
  Settings, Fields, Permissions, Relations, Advanced). Fields appear as
  table-style line-item rows with gear/pencil actions and an on-demand detail
  editor panel, not a raw table grid.
- builder properties split: Detail Settings holds Frappe setup-style properties
  (Identity, Appearance, Naming, Sorting & Views, Lifecycle, Behavior); Advanced
  holds Galaxy version/storage/API properties and the views/indexes/constraints
  schema grids.
- the DocType Builder now mirrors Frappe's real 10-tab layout: Form (compiled
  layout preview), Permissions, Naming, Settings, Fields, Actions, Links, States,
  Web View, Connections. Fields use detail-card line-item rows with gear/pencil
  editors.
- Studio can create a new site-owned DocType from `/studio/doctypes/new`, save an
  absent-base draft, preview server-generated SQL/logical operations and activate
  a current additive Class A plan. Activation synchronizes the installed metadata
  aggregate and exposes the operational record list/new form immediately.
- parent/child authoring is proven by activating the child DocType first, then a
  parent Table field; MigrationService creates both physical schemas, the parent
  stores no Table scalar column, the child receives non-null parent linkage, and
  DocumentService persists/reloads ordered child rows atomically.
- the Fields designer now defaults new fields to Data and opens all DocField
  properties in a dedicated panel with fieldtype-specific guidance for Select,
  Link, Dynamic Link, Table, Table MultiSelect and JSON options.
- pydantic metadata authoring models (`DocTypeDraft`, `DocFieldDraft`) validate
  draft payloads: reserved system fieldnames (Frappe philosophy: framework fields
  reserved, `name` app-declarable), fieldtype catalog, storage mode, kind, table
  fields requiring child_doctype, duplicate detection and cross-field references.
  Validation runs in `MetadataAuthoringService.save_draft` before compilation.

## Current runtime stack

```text
Python
Starlette
Jinja2
Vanilla JavaScript
Tailwind CSS 4.3.3 local build
psycopg 3
SQLAlchemy Core
PostgreSQL
```

## Main runtime flow

```text
HTTP/Desk
-> resource_api
-> DocumentService
-> MetaService
-> CompiledMetaBundle
-> PostgreSQL table
```

## App lifecycle flow

```text
app.json + modules + fixtures + public + www
-> AppService validation/candidate metadata
-> MigrationService
-> FixtureService
-> AssetService / WebsiteRouteService
-> installed generation activation
```

Interrupted lifecycle operations retain phase checkpoints, operation-owned artifact hashes,
linked migration/fixture records and recovery-action history. Recovery regenerates source and
candidate state, skips only introspection-verified applied migration work, and activates only at
the final commit. Reconciliation is read-only; recovery actions are privileged, audited and bound
to reconciliation/action-plan hashes. Unknown or changed files are never cleaned. Schema
compensation is not automatic reverse DDL: operators must create a fresh `MigrationService`
preview/apply plan and satisfy its existing risk approvals.

## T02 verification

```text
python -m compileall galaxy tests                                      passed
python -m ruff check <T02 implementation and acceptance-test files>    passed
python -m pytest                                                       360 passed in 169.41s
live.local bootstrap                                                   upgraded kernel schema to v8
galaxy doctor --site live.local                                        RESULT HEALTHY
```

The live doctor found the recovery tables and reported
`lifecycle_phase_consistency`, `lifecycle_linked_records`, `lifecycle_residue`,
`old_active_generation_preserved`, `incomplete_recovery_actions` and
`lifecycle_schema_residue` all OK.

## T03 database-per-site contract

- `SiteIdentity` requires explicit `db_type=postgresql` and `tenancy_mode=database_per_site`.
- Site selection fails closed when more than one site is eligible; a Host/site mismatch returns 421 before database access.
- Runtime connection, engine, service, metadata/cache, migration/fixture plan and site-root fingerprints are bound to the selected identity.
- PostgreSQL runtime roles are restricted per site: ownership and ACLs are checked, `PUBLIC CONNECT` is revoked and cross-site connection is denied.
- Formal two-site negative tests cover API, Desk, overlapping documents, metadata/cache, migration/fixture plans, app/recovery, routes/assets and rate limiting.
- Doctor checks identity, owner, runtime role, database ACL, site root and service bindings.
- Jobs/events and Website request-runtime isolation are explicitly not applicable because those runtimes are not implemented.

## T03 verification

```text
focused T03 suite                                                    51 passed in 52.45s
python -m pytest                                                     412 passed in 234.52s
targeted Ruff                                                        passed
python -m compileall galaxy tests                                    passed
live.local config                                                    explicitly rewritten/upgraded
live.local own-database ACL                                          repaired
galaxy doctor --site live.local                                      RESULT HEALTHY
```

## Important non-claims

- `shared_tenant` mode and `tenant_id` enforcement are absent.
- MySQL/MariaDB is not live-conformant.
- jobs/events and Website request runtime are not implemented, so their runtime isolation is not proven.
- a platform site registry is absent.
- informational visibility of other databases does not classify whether they are managed Galaxy sites.
- persistent revocable server-side sessions, full RBAC/DocPerm, audit, settings/MFA/Managed Secret are not complete.
- Website runtime is partial; route discovery exists but full request-time dynamic serving/policy is incomplete.
- Existing/source-owned Studio apply and Class B/C approval remain unimplemented.
  Only brand-new site-owned additive Class A definitions can activate.
- T02 recovery is PostgreSQL-only and does not automatically reverse DDL or remove unknown/changed files.
- full-project Ruff still has unrelated pre-existing debt; the targeted T03 Ruff scope is green.

## Metadata parity verification

The read-only metadata detail API now projects identity, storage/type flags,
versions, hashes, fields, compiled layout, aggregate collections and diagnostics
for every supported DocType. `DocType` retains its explicit authoring layout;
`Module Def` retains its distinct field schema and uses the deterministic `Main`
fallback shell. Desk summary hooks and the frozen `galaxy.cur_form` inspection
interface use the same projection.

Authored fields are now separated from framework standard fields in Desk/API
projections. Parent metadata includes every direct child metadata bundle,
metadata detail is available for every advertised DocType, form documents are
server-backed and current inputs overlay that snapshot. Form assets carry a
deployment-derived version. Live browser verification proved `Module Def/Core`
with 9 authored and 11 standard fields, and `DocType/Module Def` with all eight
Galaxy metadata child models.

The `Open Builder` action navigates from `Module Def/Core/edit` to
`/studio/doctypes/Module Def`. Chromium verified the universal shell with 52
visible root properties, 8 child metadata grids, 395 concrete controls, working
tabs, and read-only source ownership. Module Def, Application and DocField use
identical property sets while loading their own definition rows.

```text
python -m pytest                                                     419 passed
python -m compileall galaxy tests                                    passed
targeted Ruff                                                        passed
node --check galaxy/static/desk-form.js                              passed
galaxy doctor --site live.local                                      RESULT HEALTHY
headless Chromium Module Def and DocType contract checks             passed
```

## Frappe philosophy adoption (Phases 1-5)

Five Frappe-inspired capability phases are implemented while preserving
Galaxy's architecture. Each phase contributes a new contract with its own
tests, all green in the full suite.

### Phase 1 - client-side metadata renderer

- `galaxy/static/galaxy-model.js`: `galaxy.withDocType`, `galaxy.withDoc`
  load and cache a `CompiledMetaBundle` and its document.
- `galaxy/static/galaxy-form.js`: `galaxy.FormRenderer` renders the
  metadata-driven form; `galaxy/static/galaxy-list.js`:
  `galaxy.ListRenderer` renders a metadata-driven list.
- `/api/v1/records/{doctype}[/{docname}]` returns the record JSON bundle;
  `/records/{doctype}/client`, `/records/{doctype}/{docname}/edit/client` and
  `/records/{doctype}/{docname}/client` serve the client-rendered pages with
  templates `desk/records_client.html` and `desk/record_client.html`.
- CSS additions live in `galaxy/static/site.css`.

### Phase 2 - lifecycle hooks

- `galaxy/model/lifecycle.py`: `LifecycleRegistry` and a module-level
  `lifecycle` with `@lifecycle.on("before_save", "Customer")` style
  registration; supports before/after insert/save/update/delete/submit/cancel,
  `validate`, and `on_update`.
- `DocumentService.create/update` run lifecycle hooks on every write path.
- `tests/test_lifecycle.py` covers registration, execution, context and
  invalid-event rejection.

### Phase 3 - controller classes

- `galaxy/model/controller.py`: `Controller` base class, `register`,
  `get_controller`, `clear_registry`; per-DocType classes bind their lifecycle
  methods automatically.
- `tests/test_controller.py` covers registration, lookup and lifecycle binding.

### Phase 4 - client-side model cache

- Folded into `galaxy-model.js`: `galaxy.model.locals` acts as the browser-side
  metadata/document cache; `getMeta`, `getDoc`, `setDocValue` and `clearCache`
  keep navigation instant after first load.

### Phase 5 - file-based DocType authoring

- `galaxy/model/file_authoring.py`: `FileAuthoringService` with `sync_all`,
  `sync_file`, `export`, `list_files`, `_create_doctype`, `_update_doctype`,
  `_sync_fields`, `_sync_collection` and `_build_definition`.
- JSON files are the authoring source of truth; the service can rebuild
  definitions from files and export definitions back to files, matching the
  Frappe pattern of "delete JSON and reload from files".
- `tests/test_file_authoring.py` covers file-only operations (constructor no
  longer requires a live connection for file-only work).

### Verification

```text
python -m pytest                                                     423 passed
python -m compileall galaxy tests                                    passed
targeted Ruff                                                        passed
```
