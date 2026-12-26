# Performance, Caching, Scaling and Go Future

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Correctness before optimization

Do not trade away metadata consistency, permission/tenant enforcement or migration safety for raw speed.

## Cache targets

Compiled metadata, permission matrices, reference/search results and static assets may be cached with explicit site/tenant/version/hash keys and deterministic invalidation.

Never cache cross-tenant data under ambiguous keys.

## Database performance

Use correct indexes, bounded pagination, query plans, bulk operations through services, streaming where appropriate and asynchronous jobs for long work.

## Horizontal scaling

Scale requires shared session/limiter/job/cache providers where the corresponding state cannot remain process-local.

## Go future

Python remains the reference framework behavior/control plane until architecture is proven. Go may later implement measured hot paths such as workers, realtime, bulk import/export, high-volume query execution or search/indexing.

A Go service must conform to the same metadata snapshot, permission/tenant contracts, API errors and conformance tests. It does not become an independent framework truth.
