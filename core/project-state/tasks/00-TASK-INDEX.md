# Next Work Task Index

**Created:** 2026-08-10  
**Framework version:** 0.1.0

| Order | Task | Status | Milestone | Depends on |
|---:|---|---|---|---|
| 1 | [UI readability and local Tailwind](01-ui-readability-and-local-tailwind.md) | completed | Immediate | Current green tests |
| 2 | [Schema residue and lifecycle recovery](02-schema-residue-and-lifecycle-recovery.md) | completed | F5/F6 hardening | None; Task 1 was independent |
| 3 | [`database_per_site` isolation proof](03-f7-database-per-site-proof.md) | completed | F7 | Task 2 completed |
| 4 | [MySQL live conformance](04-mysql-live-conformance.md) | immediate-next / ready | F3/F7 hardening | Task 3 completed |
| 5 | [`shared_tenant` isolation](05-f7-shared-tenant.md) | blocked-by-prerequisite | F7 | Tasks 3-4 |
| 6 | [Website/public runtime](06-f8-website-public-runtime.md) | blocked-by-prerequisite | F8 | Task 5 |
| 7 | [Attachments and storage](07-attachments-and-storage-hardening.md) | blocked-by-prerequisite | F8 hardening | Task 6 service boundaries |
| 8 | [Auth, sessions, settings, MFA, secrets](08-f9-auth-sessions-settings.md) | blocked-by-prerequisite | F9 | Task 5 |
| 9 | [Permissions, audit, distributed rate limits](09-f9-permissions-audit-rate-limits.md) | blocked-by-prerequisite | F9 | Task 8 |
| 10 | [Desk/Studio final integration](10-f10-desk-studio-integration.md) | blocked-by-prerequisite | F10 | Tasks 5-9 |

## Execution Rule

Complete one task and its acceptance tests before starting the next dependent task. Task 04 must preserve the verified Task 03 site-identity contracts and keep the full PostgreSQL suite green while adding live MySQL conformance.

Tasks 01, 02 and 03 completed on 2026-08-10. Begin Task 04 next; the explicit site identity prerequisite is satisfied.

## Common Verification

Every task must run:

```bash
python -m compileall galaxy tests
python -m ruff check .
python -m pytest
```

Database-specific tasks add their explicit live commands. Do not weaken or skip existing tests to obtain a green result.

## Design References

- [Foundation master spec](../../docs/master/00-MASTER-SPEC.md)
- [Conformance and release governance](../../docs/master/20-TESTING-RELEASE-GOVERNANCE.md)
- [Build order](../../docs/master/21-BUILD-ORDER-ROADMAP.md)
