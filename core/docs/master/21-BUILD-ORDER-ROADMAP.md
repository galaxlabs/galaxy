# Build Order and Roadmap

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Dependency order

```text
Configuration
-> Database Engine + Dialect
-> Bootstrap Kernel
-> App/Module metadata
-> FieldType Registry
-> Metadata Loader/Compiler/MetaService
-> Migration
-> Document/Query Runtime
-> Auth/Sessions
-> Permissions/Audit
-> Desk
-> Studio
-> Apps/Fixtures/Assets
-> Website/Portal
-> Files/Jobs/Events/Search/Realtime
-> Reports/Workflow/Import/Notifications
-> Automation/Bots/AI
-> Marketplace/Billing/Cloud
```

Never build a higher layer by creating a bypass around an incomplete lower layer.

## Verified position on 2026-08-10

```text
F3 Database abstraction         PostgreSQL proven; MySQL unit-only
F4 Metadata runtime             verified
F5 Migration engine             verified on PostgreSQL
F6 App system                   verified on PostgreSQL
Document/API/Desk               substantial pre-F7 implementation
F7 tenancy                      not complete
F8 website runtime              partial discovery/registration
F9 auth/security/permissions    partial
F10 Studio integration          not complete
```

## Immediate ordered work

1. **App/schema lifecycle residue recovery** — P0.
2. Prove `database_per_site` with negative cross-site tests.
3. Live MySQL/MariaDB conformance before claiming second-dialect support.
4. Implement/enforce `shared_tenant` only after query boundaries are proven.
5. Complete Website/public runtime and Guest policy.
6. Complete attachment/storage lifecycle.
7. Persistent sessions + settings + MFA/Managed Secret foundation.
8. Full role/query/record/field/action permissions, persistent audit, distributed rate limits.
9. Studio/Desk integration over stable services.

## Deferred during this sequence

Do not expand into business packs, GraphQL, marketplace, AI/bots, large workflow packs or generated frontends while the above foundation/security gates remain open.

## Milestone gate

Every milestone requires tests, docs/state update, migration impact review, security review and doctor/conformance checks where relevant.
