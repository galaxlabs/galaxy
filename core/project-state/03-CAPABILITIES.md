# Current Capabilities

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** VERIFIED CURRENT STATE  
**Reconciled:** 2026-08-10  


## Verified / substantial

- PostgreSQL bootstrap and kernel upgrades;
- canonical metadata compiler and overlays;
- FieldType registry and safe condition handling;
- deterministic migration preview/apply/verification/drift;
- app discovery/manifest/dependency/install/upgrade/enable/disable;
- PostgreSQL lifecycle recovery with durable phase/artifact/action ledgers, deterministic read-only reconciliation, restart-safe resume, idempotent phase retry, exact-hash adopt/cleanup, explicit close and doctor/CLI diagnostics;
- fixture parsing/preview/sync/export;
- public asset and `www` route discovery safety;
- PostgreSQL aggregate document CRUD including child rows and revision conflicts;
- authenticated resource API and link search;
- metadata-driven Desk forms, child grids and responsive local Tailwind UI.
- explicit PostgreSQL `database_per_site` identity with fail-closed multi-site selection and pre-database Host mismatch rejection;
- identity-bound runtime connections, engines, services, metadata/cache, migration/fixture plans and site roots;
- restricted PostgreSQL roles and ownership/ACL enforcement with `PUBLIC CONNECT` revoked and cross-site connection denial;
- formal two-site negative coverage across API, Desk, overlapping documents, metadata/cache, migration/fixture plans, app/recovery, routes/assets and rate limiting;
- doctor identity, owner, role, ACL, root and service checks.

## Partial

- MySQL mapping/dialect unit behavior without live conformance;
- Website route registration without full Website runtime;
- signed-cookie identity/auth subset without persistent server-side Session records;
- Attach controls without full storage lifecycle;
- Desk without Studio, list filter/pagination UX and admin migration/app UIs;
- Lifecycle recovery without automatic reverse DDL or cleanup of unknown/changed files; schema compensation remains a fresh `MigrationService` preview/apply workflow with existing risk approvals.

## Not implemented / not proven

- `shared_tenant` mode and `tenant_id` enforcement;
- live MySQL/MariaDB conformance;
- jobs/events runtime and Website request runtime, so their isolation cases are not applicable to T03;
- platform site registry and managed-site classification for informational other-database visibility.
