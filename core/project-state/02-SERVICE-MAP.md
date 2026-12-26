# Current Architecture and Service Map

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** VERIFIED CURRENT STATE  
**Reconciled:** 2026-08-10  


| Layer | Current implementation | Primary paths | State |
|---|---|---|---|
| Config/site identity | explicit `db_type`, tenancy mode, fail-closed site/Host resolution | `galaxy/config.py` | PostgreSQL `database_per_site` verified |
| Bootstrap | Versioned kernel migrations + metadata install | `galaxy/bootstrap/`, `galaxy/core/` | PostgreSQL proven |
| DB abstraction | registry/dialects/capabilities/introspection/transactions; identity-bound engines/connections | `galaxy/db/` | PostgreSQL live, MySQL unit |
| Metadata | registry/compiler/conditions/bundles/site-bound cache | `galaxy/model/` | two-site isolation verified |
| Migration | desired schema/diff/risk/preview/apply/verify/history | `galaxy/migration/` | PostgreSQL verified |
| Apps | manifest/catalog/resolver/lifecycle | `galaxy/app_runtime/` | PostgreSQL verified |
| Lifecycle recovery | read-only reconciliation, plan-bound resume/retry/adopt/cleanup/close, action history | `galaxy/app_runtime/recovery.py`, `galaxy/cli.py`, `galaxy/commands/doctor.py` | PostgreSQL verified |
| Fixtures | parse/preview/sync/export | `galaxy/fixtures/` | PostgreSQL verified |
| Assets | safe discovery/hash/stage/publish | `galaxy/assets/` | partial serving integration |
| Website | `www` discovery/route plans | `galaxy/website/` | runtime incomplete |
| Documents | aggregate CRUD/children/revisions | `galaxy/document/` | PostgreSQL partial |
| API/Desk | auth/resource/console/Desk rendering | `galaxy/web/` | Administrator path functional |
| Site isolation diagnostics | identity/owner/role/ACL/root/service checks | `galaxy/commands/doctor.py` | PostgreSQL live verified |

## Authorities currently present

```text
FieldTypeRegistry -> field coercion/storage capability
MetaService/Compiler -> effective metadata
MigrationService -> DDL
DocumentService -> document writes
AppService -> app lifecycle/compatibility
LifecycleRecoveryService -> interrupted lifecycle reconciliation and controlled recovery actions
WebsiteRouteService -> route claims
SiteIdentity -> selected-site runtime/database/root binding
```

`LifecycleRecoveryService` never performs automatic reverse DDL. Schema compensation returns
guidance for a fresh `MigrationService` preview/apply under existing risk approvals, and cleanup is
limited to inactive exact-hash operation-owned artifacts; unknown or changed files are preserved.

Current gaps: `shared_tenant`/`tenant_id`, MySQL live conformance, jobs/events runtime, Website request runtime and a platform site registry are absent. Informational other-database visibility does not classify managed sites. Authorization is not a full PermissionService/DocPerm implementation and the default audit hook is not persistent.
