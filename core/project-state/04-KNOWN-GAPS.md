# Known Limitations and Risks

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** VERIFIED CURRENT STATE  
**Reconciled:** 2026-08-10  


## P0

1. **Shared-tenant isolation absent** — `shared_tenant` mode and framework-injected `tenant_id` enforcement do not exist. The verified boundary is PostgreSQL `database_per_site` only.
2. **Ordinary-user authorization missing** — Role/DocPerm, record, field, action and query constraints are incomplete.
3. **Persistent server-side sessions missing** — current signed-cookie identity is not a full revocable multi-worker Session subsystem.
4. **Persistent security/audit events missing** — current hook boundary exists but default behavior does not provide production audit history.

## P1

- MySQL/MariaDB not live-conformant;
- jobs/events runtime and Website request runtime are not implemented; T03 correctly records their runtime isolation as not applicable;
- platform site registry absent;
- informational other-database access does not distinguish managed Galaxy sites from unrelated databases;
- Attach/Attach Image are not full upload/storage controls;
- System/Security/Password/MFA/Passkey/Managed Secret settings/runtime incomplete;
- editable Studio apply absent; the universal DocType Builder renders all
  properties and child grids, and can save durable drafts and request server-owned
  migration previews, but activation requires durable approval records, persistent
  audit events, and complete authoring authorization;
- Frappe philosophy gaps partially closed: client-side metadata renderer,
  lifecycle hooks, controller classes, client-side model cache, and file-based
  DocType authoring are implemented; remaining gaps include full hook-based
  extensibility (doc_events), automatic JSON export on save, and complete
  self-referential bootstrap from files alone;
- Lifecycle recovery is PostgreSQL-only. It does not automatically reverse DDL; schema compensation remains a fresh `MigrationService` preview/apply with existing risk approvals.
- Recovery cleanup never deletes unknown or changed files.

## P2

- list filtering/pagination UI;
- theme/component system not fully implemented;
- committed visual-regression baseline absent;
- distributed rate limiting absent;
- broader cross-browser and multi-worker tests absent;
- full-project unrelated Ruff debt remains; the targeted T03 Ruff scope passes.
