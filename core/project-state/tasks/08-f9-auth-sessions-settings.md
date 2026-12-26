# Task 08: F9 Auth, Sessions, Settings, MFA, and Secrets

**Status:** blocked-by-prerequisite  
**Milestone:** F9  
**Created:** 2026-08-10

## Objective

Replace minimal signed-cookie identity with persistent, revocable authentication and foundational settings, MFA, device, password-policy, and managed-secret services.

## Prerequisites

- Tenant/site context stable.
- Recovery and audit record strategy agreed.

## Scope

- Add System Settings, Security Settings, Password Policy, Session, Device, MFA Challenge, Passkey, recovery-code, and Managed Secret metadata/services in phased slices.
- Store only opaque session identifiers in secure cookies.
- Add rotation, idle/absolute expiry, revocation, per-user limits, and logout-all.
- Rate-limit login/challenges and bind CSRF to the session lifecycle.
- Encrypt managed credentials and audit reveal/rotation/revocation.

## Explicit Non-Goals

- No password retrieval.
- No arbitrary secret reveal without step-up and audit.
- No provider-specific OTP authority; providers transport codes only.
- No social login unless separately scoped.

## Affected Paths

- `galaxy/web/auth.py`, `galaxy/web/context.py`, `galaxy/web/__init__.py`
- new auth/security/settings services under `galaxy/`
- `galaxy/core/metadata.py`, `galaxy/bootstrap/kernel.py`
- `galaxy/config.py`, `galaxy/commands/doctor.py`, `galaxy/cli.py`
- auth/session/MFA/secret tests under `tests/`

## Implementation Steps

1. Define settings precedence and secure defaults.
2. Add server-side Session and Device records with hashed tokens and expiry indexes.
3. Rotate sessions on login/privilege change and revoke on password reset/logout.
4. Enforce cookie Secure/HttpOnly/SameSite settings by environment and remove weak secret defaults.
5. Add password policy and bounded login/challenge attempts.
6. Implement Galaxy-owned MFA challenge state, then TOTP/passkey/recovery in reviewable slices.
7. Implement envelope-encrypted Managed Secrets with key references and step-up reveal.
8. Add doctor checks, audit events, and migration/deployment guidance.

## Acceptance Tests

- Stolen/expired/revoked session identifiers fail.
- Password reset revokes configured sessions.
- Session fixation is prevented by rotation.
- MFA challenge is purpose-bound, attempt-limited, expiring, and one-time.
- Managed-secret plaintext never appears in DB fields, logs, errors, or fixtures.
- Production startup fails on unsafe cookie/secret configuration.

## Verification Commands

```bash
python -m pytest tests -k "auth or session or password or mfa or passkey or secret"
python -m pytest tests/test_web.py tests/test_resource_api_live.py tests/test_repair_r2.py
python -m compileall galaxy tests
python -m ruff check .
python -m pytest
```

## Security, Migration, and Deployment Impact

Security: security-sensitive; human review and key-management review required.  
Migration: adds settings/auth tables and migrates active users, not existing cookie sessions.  
Deployment: invalidates old sessions, requires TLS/Secure cookies in production, and requires encryption/signing key provisioning and rotation procedures.

## Rollback Notes

Do not revert to accepting old client-side identity cookies after rollout. Roll back application code only with a compatibility path for server-side sessions, or require re-login; retain encrypted secrets and auth audit records.
