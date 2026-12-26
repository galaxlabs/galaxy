# Permissions, Policy, Audit and Rate Limits

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Authorization authority

Authentication answers “who are you?” PermissionService answers “may this principal perform this operation in this site/tenant/context?”

Default is deny.

## Policy dimensions

```text
user world
roles / role profiles
DocPerm-style create/read/write/delete/submit/etc.
record ownership/rules
field read/write/masking
explicit action permission
site/tenant scope
state/lifecycle constraints
API/public exposure
plan/capability policy where applicable
```

## Query enforcement

Permissions and tenant constraints must compile into the query before data is returned. Fetch-all-then-filter-in-Python is not an acceptable authorization strategy for normal data paths.

## Platform vs site administration

Keep separate permission worlds:

```text
Platform/Bench Administrator
Site/System Manager
Business/functional managers
Portal roles
Guest/public policy
```

A normal site System Manager cannot automatically manage server databases, domains, TLS, other sites or infrastructure secrets.

## Field protection

Sensitive fields can be hidden, masked, readable-but-not-writable, or inaccessible. Client UI metadata is convenience; server enforcement is authoritative.

## Persistent audit/security events

Record important operations such as:

```text
login/logout/session revocation
permission denials where security-relevant
sensitive reads/secret reveal
migration approval/apply
backup/restore
app install/upgrade/disable
administrative setting changes
public high-risk actions
```

Audit records must not contain passwords, plaintext OTP or plaintext secrets.

## Rate limiting

Login, OTP resend/verify, public forms, mutation APIs, sync endpoints and webhooks require policy limits. Production multi-worker/cloud mode must use shared/distributed enforcement rather than process-local counters.
