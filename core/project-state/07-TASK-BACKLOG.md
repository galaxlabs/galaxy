# Foundation Task Backlog

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** VERIFIED CURRENT STATE / PLANNED TASKS  
**Reconciled:** 2026-08-10  


This file summarizes the detailed task records retained under `project-state/tasks/`.

## Completed

- UI readability and local Tailwind build/reproducibility.
- T02 schema residue and lifecycle recovery: durable reconciliation/action ledger, plan-bound
  audited actions, restart-safe resume and idempotent retry, exact-hash adopt/cleanup, close,
  recovery CLI, kernel schema v8, doctor checks and PostgreSQL acceptance coverage. Automatic DDL
  reversal remains prohibited; compensation is a fresh MigrationService preview/apply with existing
  risk approvals, and unknown/changed files are never cleaned.
- T03 F7 `database_per_site` proof: explicit PostgreSQL site identity, fail-closed selection and
  pre-database Host mismatch rejection, identity-bound runtime resources, restricted role/ACL
  enforcement, formal two-site negative coverage and doctor identity/binding checks. Jobs/events
  and Website request runtime were not applicable because those runtimes are not implemented.

## Open foundation tasks

### T04 — MySQL live conformance
**Immediate-next / ready.** Declare the driver/config path, remove/adapterize PostgreSQL-only SQL,
and run the equivalent live suite.

### T05 — F7 shared tenant
Implement framework-injected tenant predicates and negative isolation across all data paths.

### T06 — F8 Website runtime
Implement request-time route resolution, Guest policy, dynamic pages/components, cache invalidation and tests.

### T07 — Attachments/storage
Implement FileService-backed upload/download/delete/public-private policies.

### T08 — F9 sessions/settings/MFA/secrets
Persistent Session, devices/revocation, System/Security/Password/2FA settings, OTP/passkey/Managed Secret foundations.

### T09 — F9 permissions/audit/rate limits
Role/DocPerm/query/record/field/action policy, persistent events and distributed limits.

### T10 — F10 Desk/Studio integration
Controlled metadata authoring, migration preview/apply, app/page/component administration.
