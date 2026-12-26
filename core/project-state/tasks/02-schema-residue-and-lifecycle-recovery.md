# Task 02: Schema Residue and Lifecycle Recovery

**Status:** completed  
**Milestone:** F5/F6 hardening  
**Created:** 2026-08-10  
**Completed:** 2026-08-10

## Objective

Make failed app lifecycle operations diagnosable and safely recoverable when migration DDL succeeds but fixtures, asset publication, route registration, or activation later fails.

## Prerequisites

- Existing Migration Record and App Operation schemas understood.
- Preserve preview-before-apply and no browser-provided SQL.

## Scope

- Define persisted phase checkpoints and expected/actual state reconciliation.
- Detect schema, fixture, asset, route, generation, and filesystem residue.
- Add retry/resume where idempotent and explicit compensation/cleanup where safe.
- Add doctor output and CLI recovery/status operations.
- Make filesystem publication staging and activation recoverable.

## Explicit Non-Goals

- No automatic destructive schema rollback.
- No silent deletion of retained app data or operator-created files.
- No distributed workflow engine.
- No F7 tenant implementation.

## Actual Implementation

- `galaxy/app_runtime/service.py` persists lifecycle phase checkpoints, operation-owned artifact hashes, linked migration/fixture records, leases and final activation ordering.
- `galaxy/app_runtime/models.py` defines content-bound reconciliation reports, recovery action plans, approvals and results.
- `galaxy/app_runtime/recovery.py` implements read-only reconciliation plus privileged, audited, plan-bound `resume`, `retry-phase`, `adopt`, `cleanup-artifacts` and `close` actions.
- `galaxy/bootstrap/kernel.py` adds the durable recovery ledger in schema v7 and audited plan-bound recovery fields/indexes in schema v8.
- `galaxy/cli.py` provides grouped `app reconcile`, `app recover` preview/apply and `app recovery-history` commands with text/JSON output.
- `galaxy/commands/doctor.py` adds read-only lifecycle consistency, linked-record, residue, old-generation, incomplete-action and schema-residue checks.
- `tests/test_lifecycle_recovery.py`, `tests/test_app_lifecycle_live.py`, `tests/test_cli_f6.py` and `tests/test_bootstrap.py` cover the recovery contracts and PostgreSQL lifecycle behavior.

## Completed Behavior

1. Durable phase history and operation-owned artifact records preserve expected/actual hashes and lifecycle attempts.
2. Reconciliation deterministically compares source, migration, fixtures, candidate generation, routes and staged/published assets without mutation.
3. Restart-safe resume regenerates current source/candidate state, skips only introspection-verified migration work and activates last.
4. Retry is limited to declared idempotent phases; adopt requires exact hashes.
5. Cleanup requires an inactive exact-hash operation-owned target, reason and approval; changed and unknown files are preserved.
6. Close explicitly records accepted residue without activating the candidate.
7. Recovery apply requires an audited requested action, current reconciliation hash, current action-plan hash, authorization and risk-appropriate approval.
8. Failed upgrades preserve the old active generation, and doctor reconciliation remains read-only.

## Acceptance Evidence

- Targeted Ruff over T02 implementation and acceptance-test files: passed.
- `python -m compileall galaxy tests`: passed.
- Full suite: 360 passed in 169.41s.
- `live.local` bootstrap: kernel schema upgraded to v8 and recovery tables were present.
- `galaxy doctor` on `live.local`: `RESULT HEALTHY`.
- Doctor checks `lifecycle_phase_consistency`, `lifecycle_linked_records`, `lifecycle_residue`, `old_active_generation_preserved`, `incomplete_recovery_actions` and `lifecycle_schema_residue`: all OK.
- Live tests prove post-DDL restart/resume, idempotent phase retries, exact-hash adopt/cleanup, explicit close, authorization, stale-plan rejection, advisory-lock concurrency and read-only doctor behavior.

## Recorded Verification Scope

```bash
python -m compileall galaxy tests
python -m ruff check <T02 implementation and acceptance-test files>
python -m pytest
galaxy doctor --site live.local
```

## Security, Migration, and Deployment Impact

Security: recovery is privileged, audited, and plan-bound.  
Migration: additive idempotent kernel migrations upgraded the live schema to v8 and retain phase, artifact and recovery-action history.  
Deployment: operators need a pre-upgrade backup and a documented recovery command; no automatic cleanup on startup.

## Remaining Limitations

- Recovery is PostgreSQL-only.
- There is no automatic reverse DDL.
- Schema compensation remains a fresh `MigrationService` preview/apply with existing risk approvals, including the existing Class C evidence requirements.
- Unknown files and changed operation-owned files are never cleaned.
- Full-project unrelated Ruff debt remains; only the targeted T02 Ruff scope passed.

## Rollback Notes

Retain additive recovery records on rollback. Disable new recovery commands and return to manual reconciliation; never drop records or attempt reverse DDL automatically.
