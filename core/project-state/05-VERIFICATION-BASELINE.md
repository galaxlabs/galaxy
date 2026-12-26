# Verification Baseline

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** VERIFIED CURRENT STATE  
**Reconciled:** 2026-08-10  


**Captured:** 2026-08-10  
**Python:** 3.14.4  
**Reference DB used by suite:** local PostgreSQL

| Check | Result |
|---|---|
| `python -m compileall galaxy tests` | PASS |
| targeted Ruff over T03 implementation and acceptance-test files | PASS |
| `npm run build:css` | PASS; Tailwind 4.3.3 |
| generated CSS hash reproducibility | PASS: `5440d2ae6b7468ffd49409821766d46018f2cea3f0e4a51a049d58625fc4240c` after the 2026-08-12 Studio creation rebuild |
| focused web/resource tests | PASS: 21 tests in 52.93s |
| focused T03 suite | PASS: 51 tests in 52.45s |
| full test suite | PASS: 412 tests in 234.52s |
| `live.local` configuration | PASS: explicitly rewritten/upgraded with `db_type=postgresql` and `tenancy_mode=database_per_site` |
| `live.local` database ACL | PASS: own-database ACL repaired; restricted-role checks healthy |
| `galaxy doctor` on `live.local` | PASS: `RESULT HEALTHY` |
| authenticated headless Chromium DocType page | PASS at 1440x1000 and 390x844; no document-level horizontal overflow |
| full-project Ruff | NOT GREEN: unrelated pre-existing debt remains |

The healthy live doctor reported these lifecycle checks OK:

- `lifecycle_phase_consistency`;
- `lifecycle_linked_records`;
- `lifecycle_residue`;
- `old_active_generation_preserved`;
- `incomplete_recovery_actions`;
- `lifecycle_schema_residue`.

The T03 acceptance evidence additionally proves:

- fail-closed selection with more than one site and Host mismatch 421 before database access;
- identity/fingerprint binding for connections, engines, services, metadata/cache, plans and site roots;
- restricted PostgreSQL ownership/role/ACL behavior, revoked `PUBLIC CONNECT` and cross-site connect denial;
- two-site negatives for API, Desk, overlapping documents, metadata/cache, migration/fixture plans, app/recovery, routes/assets and rate limiting;
- doctor identity, owner, role, ACL, root and service checks.

## Not proven by this baseline

- live MySQL/MariaDB;
- `shared_tenant` mode or `tenant_id` enforcement;
- jobs/events runtime and Website request runtime, which are not implemented and were not applicable to T03;
- a platform registry or managed-site classification for informational other-database visibility;
- distributed/multi-worker limits and sessions;
- attachment lifecycle;
- dynamic Website Page/Component rendering;
- MFA/passkey/Managed Secret/full PermissionService;
- committed visual-regression baseline;
- broad cross-browser coverage;
- lifecycle recovery on any database other than PostgreSQL;
- automatic reverse DDL or cleanup of unknown/changed files.
