# Metadata Compiler, Customization, Fixtures and Settings

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Single compiler rule

The Metadata Compiler is the only place that merges effective metadata. Desk, API, DocumentService and migrations consume `CompiledMetaBundle`; they must not re-implement merge logic.

## Compile stages

Typical stages:

```text
load installed standard metadata
validate structural references
apply Custom Fields
apply allowed Property Overrides
apply Custom Permissions/policy overlays
resolve FieldType definitions
build child/relation graph
build immutable form layout tree
build storage/schema projection
build API/writeable/search/sort projections
compute hashes/version keys
diagnostics
```

Flat field lists remain compatibility projections; the compiler owns the canonical layout tree.

## Hash/version domains

Hashes must cover all behavior that can affect runtime, schema, permissions or rendering—not only columns. Cache keys include site, DocType, metadata hash, customization version and permission version where relevant.

## Standard vs custom ownership

Standard application metadata is source-owned. Normal site runtime may not rewrite it.

Site customization uses overlays:

```text
Custom Field
Property Override
Custom Permission
```

Custom DocTypes are site-owned and may have different export/application ownership rules.

## Fixtures

Fixtures are deterministic, versioned configuration synchronization—not backup.

Good fixture classes include roles, permissions, workflow definitions, numbering/reference configuration, templates, workspace/report/notification metadata and other deterministic configuration.

Never fixture:

```text
passwords
sessions
OTP challenges
secrets/tokens
audit/security events
business transactions
ledger entries
private file bytes
```

Sync modes are explicit and idempotent, such as merge/create-only/update-existing/protected-replace.

## Settings boundaries

Use separate single/config objects rather than a giant mixed settings record:

```text
System Settings       locale/timezone/general behavior
Security Settings     session/security limits, feature gates
Password Policy       password rules/generation constraints
Two Factor Settings   MFA/OTP policy
MFA Provider          transport/provider configuration
Managed Secret        encrypted retrievable credentials
```

Precedence:

```text
hard secure minimum
-> environment/site config
-> settings
-> policy/app requirement
-> stricter effective result
```
