# Testing, Conformance, Release, Privacy and Documentation Governance

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Conformance principle

Framework behavior is a contract demonstrated by tests, not by architecture text alone.

Core gates include:

```text
bootstrap/idempotency
metadata/compiler/hash/overlay/layout
migration plan/apply/stale/lock/drift/recovery
document aggregate CRUD/concurrency/lifecycle
permission/tenant negative isolation
auth/session/MFA/secret boundaries
app install/upgrade/disable/recovery
website/public/portal security
files/storage
multi-database live suites before support claims
```

## Reference application

Maintain a small reference app containing normal master/transaction/child/relation/customization/workflow/report cases. It is a conformance fixture, not a business product.

## Release engineering

Framework and apps are standard versioned packages. CI builds/tests distributions, validates manifests and compatibility, checks migrations and produces changelog/upgrade notes.

## Version dimensions

Track separately:

```text
framework version
app version
metadata schema version
API version
database-dialect compatibility
SDK/generator template version
```

## Data governance

Classify data, define retention, privacy/anonymization behavior, audit retention conflicts, log minimization and backup retention. Security logs must not become a secret/password dumping ground.

## Documentation governance

The active authority model is defined in `../README.md`. Historical specs and audits do not override current master decisions or verified state.
