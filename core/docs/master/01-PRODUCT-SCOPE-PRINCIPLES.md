# Product, Scope and Design Principles

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Product promise

Galaxy should make the common path feel like:

```text
Describe or create an application
  -> choose features
  -> define metadata
  -> preview change
  -> apply safely
  -> use Desk/Portal/API/generated client
```

## What Galaxy Core is

- a metadata kernel;
- a safe schema/migration layer;
- a generic document/query runtime;
- identity, permissions, audit and secrets foundation;
- app/package/capability runtime;
- Desk/Studio/Portal/Website infrastructure;
- integration, jobs, files and observability primitives.

## What Galaxy Core is not

Core must not contain accounting, CRM, inventory, HR, marketplace or country-specific business semantics. Those belong to applications or capability/feature packs built on Core services.

## Design values

- one source of application truth;
- services before controllers;
- safe defaults everywhere;
- metadata-first but code-friendly;
- UI-first for normal users and CLI-first for automation/operators;
- no hidden DDL or silent destructive upgrade;
- no frontend-framework lock-in;
- no provider lock-in for storage, notifications, proxy, TLS, icons or optional capabilities;
- operations must be inspectable and auditable.

## Galaxy Planet metaphor

The earlier product language is retained as a **UX metaphor only**:

```text
Galaxy Framework     = engine
Galaxy Studio        = builder
Galaxy Planet        = one app/site/business/product world
Galaxy Marketplace   = reusable apps/components/connectors/packs
Galaxy App Intelligence = analysis of ecosystem patterns and failures
```

`Planet` is never a replacement for technical identifiers such as `site_key`, `tenant_id`, database identity or app installation ID.

## Local, server and cloud

The same conceptual framework runs in all modes. Environment affects provisioning and operations, not metadata semantics, permission semantics or migration authority.
