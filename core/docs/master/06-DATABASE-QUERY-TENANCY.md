# Database, Query, Dialects and Tenancy

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Database role

SQLAlchemy Core provides engines, SQL construction and transaction tooling. Galaxy metadata remains schema authority.

## Database support policy

```text
PostgreSQL    reference database + live conformance baseline
MariaDB/MySQL secondary target; production support only after live conformance gate
```

Do not advertise generic multi-database readiness when only type-mapping/unit coverage exists.

## DatabaseEngineRegistry / GalaxyDialect

Dialects own identifier quoting, type mapping, introspection normalization, lock strategy and database-specific DDL/query behavior.

All dynamic identifiers come from validated metadata and strict identifier policy; values are bound parameters.

## QueryService

All supported query paths must pass through policy and tenant constraints. Raw app SQL is never allowed to become a bypass around framework authorization.

## Tenancy models

### `database_per_site` — default

Strong isolation, simple backup/restore, safest custom metadata/migrations.

### `shared_tenant` — explicit advanced mode

Shared physical tables contain framework-managed tenant scope. The tenant predicate is injected by framework query services—not remembered by application developers.

### `schema_per_tenant` — optional future mode

Middle-ground isolation with higher operational complexity.

## Isolation rule

Every path requires negative tests:

```text
resource CRUD
link search
reports
exports
files
jobs/events
cache/search
public/portal data sources
bulk operations
```

Tenant identity cannot be accepted from browser payload as authority.
