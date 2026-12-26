# Task 09: F9 Permissions, Audit, and Distributed Rate Limits

**Status:** blocked-by-prerequisite  
**Milestone:** F9  
**Created:** 2026-08-10

## Objective

Implement default-deny role/DocType/record/field/action policy, persistent audit events, and a multi-worker rate-limit adapter used consistently by login, API, uploads, and dangerous operations.

## Prerequisites

- Task 08 persistent principal/session model complete.
- F7 tenant scoping complete and applied before permission filters.

## Scope

- Build PermissionService from roles, DocPerm, ownership, record rules, and field levels.
- Apply policy in query/document/API/Desk/Website paths, not only UI visibility.
- Replace no-op document audit with immutable records and request correlation.
- Define rate-limit adapter with atomic shared counters and a safe local test adapter.
- Audit privileged app, migration, fixture, secret, session, file, and Studio operations.

## Explicit Non-Goals

- No UI-only security.
- No policy expressions capable of arbitrary code/SQL.
- No process-memory limiter in multi-worker production mode.
- No normal site role automatically gaining platform/bench authority.

## Affected Paths

- `galaxy/document/policy.py`, `galaxy/document/audit.py`, `galaxy/document/service.py`
- `galaxy/model/meta_service.py`
- new permission/audit/rate-limit services under `galaxy/`
- `galaxy/web/auth.py`, `galaxy/web/resource_api.py`, Desk/Website handlers
- `galaxy/core/metadata.py`, `galaxy/bootstrap/kernel.py`
- permission/audit/rate tests under `tests/`

## Implementation Steps

1. Define deterministic permission evaluation and query-scope contracts.
2. Resolve roles from persistent session/principal state.
3. Apply tenant scope, then permission scope, then user filters.
4. Enforce readable/writable fields and action permissions server-side.
5. Persist append-only audit events with request/session/site/tenant/principal references and redaction.
6. Introduce an atomic rate-limit adapter and production fail-safe configuration.
7. Apply limits by operation risk, not only one generic bucket.
8. Add adversarial ordinary-user, owner, role, tenant, field, and multi-worker tests.

## Acceptance Tests

- Ordinary users see only authorized records and fields in API, Desk, link search, and Website components.
- Forbidden filters/sorts cannot infer unreadable fields.
- Audit events exist for privileged/mutating operations and contain no secrets.
- Two workers share rate-limit state and cannot double the configured allowance.
- Rate backend outage follows an explicit fail-open/fail-closed policy by operation risk.

## Verification Commands

```bash
python -m pytest tests -k "permission or audit or rate or role or owner"
python -m pytest tests/test_document_service_live.py tests/test_resource_api_live.py tests/test_web.py
python -m compileall galaxy tests
python -m ruff check .
python -m pytest
```

## Security, Migration, and Deployment Impact

Security: central authorization boundary; require adversarial review.  
Migration: adds role mapping, audit, and policy state as needed.  
Deployment: production needs a shared atomic rate backend and audit retention/backup policy.

## Rollback Notes

Fail closed for non-Administrator users if the new policy cannot be evaluated. Preserve audit records and tenant columns. Do not restore broad access merely to simplify rollback.
