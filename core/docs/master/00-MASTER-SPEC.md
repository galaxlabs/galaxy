# Galaxy Framework — Master Specification

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Mission

Galaxy Framework is a metadata-driven application platform for internal business systems, SaaS products, public websites, authenticated portals, APIs, and future automation/AI products.

## Core formula

```text
Application
  -> Module
  -> DocType aggregate
  -> Fields / Relations / Permissions / Actions / Views / States
  -> Metadata Compiler
  -> CompiledMetaBundle
  -> Migration / Document Runtime / API / Desk / Studio / Portal / Website
```

## Architectural invariants

1. Metadata is the canonical application/schema contract.
2. `MetaService` is the only effective metadata gateway.
3. `MigrationService` is the only DDL authority.
4. `DocumentService` owns aggregate document writes.
5. `PermissionService` owns authorization and query constraints.
6. `RequestContext` carries site, tenant, principal, locale and security context.
7. SQLAlchemy Core is database infrastructure, never the source of schema truth.
8. PostgreSQL is the reference/live-conformance database; MariaDB/MySQL remains a secondary target until live gates pass.
9. Standard app metadata is source-owned and immutable to normal site runtime.
10. Site changes are overlays: Custom Field, Property Override, Custom Permission and related controlled customization records.
11. Developer Mode defaults OFF, including local installations.
12. Server Scripts default OFF independently and never become implicit because Developer Mode is ON.
13. User passwords are one-way hashed and never viewable.
14. Retrievable integration credentials use Managed Secret and step-up policies.
15. Core UI is HTML-first and progressively enhanced; React/Vue/etc. are optional generated/external clients.
16. Business domains stay outside the kernel.
17. Automation, bots and AI may call framework services but may not bypass permissions, tenancy, audit or migrations.
18. Go is a later measured optimization/runtime option, not the initial source of framework behavior.
19. DocType metadata has two explicit UI projections: an operational Document/Form projection that exposes only fields selected by the effective view/layout and policy, and a Studio/DocType-Builder metadata projection that exposes the full authoring contract, including system/meta properties subject to immutability and permissions.

## Product surfaces

```text
Galaxy CLI              installation/developer/operator command surface
Bootstrap UI            zero-database installer only
Galaxy Desk             internal operational UI
Galaxy Studio           metadata/app/page builder
Galaxy Portal           authenticated external-user UI
Galaxy Website          public WWW/content layer
Galaxy Platform Manager site/domain/proxy/backup/cloud operations
Galaxy APIs / SDKs      integration and generated client surface
```

## Runtime service map

```text
Config / Bootstrap
       ↓
DatabaseEngineRegistry + Dialects
       ↓
Bootstrap Kernel
       ↓
Metadata Loader + FieldTypeRegistry
       ↓
MetadataCompiler -> CompiledMetaBundle -> MetaService
       ↓                 ↓                 ↓
MigrationService   PermissionService   QueryService
       ↓                 ↓                 ↓
Schema             DocumentService / Resource API
       ↓                 ↓
Apps/Fixtures       Desk/Portal/Website
       ↓
Jobs/Events/Files/Search/Notifications/Automation
```

## Foundation completion definition

Foundation is complete only when a clean installation can securely initialize a site, install/upgrade an app, compile metadata, create a DocType with child/relation fields, preview/apply migrations, perform aggregate CRUD, enforce role/record/field/action/tenant permissions, apply upgrade-safe Custom Fields, render the same metadata in Desk, serve safe Website pages/assets, manage persistent sessions/security settings/MFA-secret foundations, and pass doctor/conformance gates.

## Installation target

```text
pip/uv install Galaxy
  -> galaxy start
  -> if no site: Zero-Database Bootstrap UI
  -> environment/database/site setup
  -> restricted site DB identity
  -> Core install
  -> optional domain/proxy/TLS
  -> Install Apps | Create an App | Start with Core
```

## Current implementation boundary

Do not infer implementation from this file. Current implementation truth is `../../project-state/01-CURRENT-STATE.md`.
