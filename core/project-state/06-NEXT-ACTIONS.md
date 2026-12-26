# Next Best Actions

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** VERIFIED CURRENT STATE / EXECUTION ORDER  
**Reconciled:** 2026-08-10  


## Immediate sequence

T03 `database_per_site` proof and the metadata/form parity repair passed their
acceptance gates. T04 MySQL live conformance is immediate-next.

| Order | Work | Exit signal |
|---:|---|---|
| 1 | MySQL live conformance | Same logical foundation suite passes on PostgreSQL and MySQL |
| 2 | F7 shared-tenant enforcement | Tenant A cannot observe Tenant B in any supported path |
| 3 | F8 Website/public runtime | filesystem/dynamic pages render with Guest/protected-route policy |
| 4 | Attachment/storage hardening | authorized upload/download/delete/private storage tests pass |
| 5 | F9 persistent sessions/settings/MFA-secret foundation | revocable sessions and secure settings/security services exist |
| 6 | F9 full permissions/audit/distributed limits | default-deny query/record/field/action policy and persistent audit pass |
| 7 | F10 Desk/Studio integration | Studio uses services for metadata save/migration/app/page work |

During this sequence, do not expand into marketplace, AI/bots, GraphQL or generated frontend runtime implementation.
