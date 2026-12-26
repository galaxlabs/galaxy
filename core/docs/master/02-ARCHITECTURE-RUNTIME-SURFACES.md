# Architecture, Runtime Context and Product Surfaces

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Layers

```text
Bootstrap / Configuration
Database / Dialects / Transactions
Metadata / Compiler / MetaService
Migration / Schema State
Document / Query Runtime
Identity / Sessions
Permissions / Policy / Audit
Apps / Fixtures / Assets
Desk / Studio / Portal / Website
Files / Search / Jobs / Events / Notifications / Realtime
Automation / Bots / AI / Packs / Cloud
```

Higher layers may not bypass missing lower layers.

## RequestContext

Every request/job/action that can touch data carries server-resolved context:

```text
site_key
tenant_id when applicable
principal/user identity
roles/role profile
user world: System | Portal | Guest
locale/timezone
environment
request_id
permission_version
security/step-up state when needed
```

Browser payloads may never be authoritative for site/tenant/principal identity.

## Surface separation

### Bootstrap UI
Tiny installer. No site metadata DB is required to display it.

### Desk
Internal operator/business UI generated from compiled metadata.

### Studio
Controlled application/metadata authoring. Studio calls services; it does not write metadata tables directly.

### Portal
Authenticated external-user experience with its own policy boundary.

### Website
Public routing, pages, forms, SEO and safe components.

### Platform Manager
Bench/server/site/domain/proxy/backup/provisioning operations with a higher administrative permission domain than ordinary site administration.

## Shared-service rule

CLI, Web Installer, Desk/Studio administration and cloud provisioning invoke the same service layer. No surface gets a privileged parallel implementation.
