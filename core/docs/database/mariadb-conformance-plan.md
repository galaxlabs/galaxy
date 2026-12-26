# MariaDB Conformance Plan

## Current Status

MariaDB is a recognized installer/CLI target, but site creation remains blocked.
The existing adapter can compile migration DDL; it does not yet make the Galaxy
runtime database-neutral.

This gate prevents publishing a site configuration that cannot bootstrap or run.

## Required Before Enablement

1. Safe database/user provisioning and cross-site grant verification.
2. Backend-owned kernel migrations with restart-safe non-transactional DDL.
3. Database-neutral connection identity and advisory locking.
4. Metadata loader upserts, JSON binding, list binding, and identifier quoting.
5. Document CRUD, child aggregates, search, fixtures, auth, Studio, lifecycle,
   recovery, and doctor support.
6. Type/default/index introspection normalization and drift tests.
7. Fresh install, re-bootstrap, upgrade, failure recovery, and two-site isolation
   tests against the pinned MariaDB image in `compose.database-tests.yml`.

## Deployment Impact

The PyMySQL driver is an optional `mariadb` dependency. PostgreSQL installations
remain unchanged. MariaDB must not be advertised as production-supported until
the complete shared logical test suite passes.

## Rollback

The current selection work changes no database and provisions no MariaDB site.
Rollback consists of removing the recognized CLI choice and optional dependency.
