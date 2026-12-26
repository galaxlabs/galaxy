# Migration, App Lifecycle, Data Integrity and Recovery

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Authority

Only `MigrationService` executes DDL.

```text
metadata change
-> compile desired schema
-> introspect actual schema
-> compare last applied state
-> deterministic logical plan
-> risk/policy/approval
-> apply under lock/transaction strategy
-> verify
-> Migration Record
```

Frontends never submit SQL for execution.

For new site-owned Studio definitions, an absent-base draft can be activated only
when the server regenerates the same previewed plan and the plan is additive Class
A. Source-owned definitions and Class B/C changes remain on their existing
governed paths. If Class A DDL completes but metadata synchronization fails, the
recorded migration and failed draft support retrying metadata activation without
reapplying or automatically reversing DDL.

## Risk classes

### Class A — safe candidates

Examples: create table, add nullable column, non-unique index where supported and bounded.

### Class B — review

Examples: NOT NULL with backfill, unique constraint, FK, precision/length change, rename requiring mapping.

### Class C — destructive/high impact

Examples: drop column/table, incompatible type rewrite, destructive data rewrite, dangerous constraint removal.

Class C requires explicit privilege, recent step-up authentication, reason, recovery/backup evidence and typed confirmation.

## Plan identity

A plan has deterministic content/hash, expiry, target metadata hashes, actual-schema fingerprint and approval identity. Apply regenerates/revalidates; stale plans fail closed.

## Drift

`galaxy doctor` reports schema/metadata drift. Galaxy does not silently repair unknown drift on read or normal startup.

## App lifecycle

```text
discover/validate package
-> resolve dependencies/capabilities
-> stage candidate metadata
-> compile
-> migration preview/apply
-> fixtures
-> assets/www route stage/publish
-> activate installed generation
```

## Required lifecycle recovery

Current implementation has identified a P0 risk: schema may commit before a later fixture/asset/activation phase fails.

V4 therefore requires a lifecycle state machine with:

```text
phase status
residue detection
reconcile/retry/compensate actions
operator-visible recovery state
idempotent replay rules
```

Do not build broader platform layers on unrecoverable partial app state.
