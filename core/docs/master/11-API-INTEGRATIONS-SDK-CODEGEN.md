# API, Integrations, SDKs and Code Generation

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## API families

Keep APIs separated by concern:

```text
/api/v1/auth/*
/api/v1/meta/*
/api/v1/resource/{doctype}/*
/api/v1/action/{doctype}/{id}/{action}
/api/v1/admin/migrations/*
/api/v1/admin/apps/*
/api/v1/admin/fixtures/*
/api/v1/platform/*
/api/v1/portal/*
public website/form endpoints where explicitly enabled
```

Do not create one mega endpoint or one controller that interprets every subsystem.

## Resource API

Generic CRUD is driven by compiled metadata and DocumentService. It supports safe projection/filter/sort/pagination under PermissionService and tenant scope.

## Explicit actions

Business/state-changing operations are named actions rather than hidden raw RPC/database calls. Actions support permission, idempotency, audit and step-up requirements.

## Public API Engine metadata

Optional integration metadata can include:

```text
API App
API Scope
API Version
API Endpoint
API Rate Limit
API Access Log
Webhook Subscription
Webhook Delivery Log
SDK Export
```

These reuse the same auth, permissions, rate limit, audit and outbox contracts.

## OpenAPI and SDK generation

Generated outputs are projections of Galaxy metadata/API contracts:

```text
TypeScript types and client
Python client/types
React/Vite starter/forms
Next.js starter/routes
Vue/Svelte targets later
OpenAPI
validation schemas
test factories/stubs
```

### Source-of-truth rule

```text
Galaxy metadata = authority
Generated code = output/projection
```

Generated code must never silently become a second schema authority.

## Prisma

Prisma may be used in generated/external projects in controlled modes. For Galaxy-owned database schema, `MigrationService` remains authority; `schema.prisma` is a projection unless the generated project owns a separate private database.

## Vercel/deployment generation

The generator may create environment descriptors, public/server/secret variable manifests and deployable frontend projects. Secret values are never baked into generated source or public environment variables.

## Social Connections

Optional providers for Google/GitHub/social/community/chat integrations are adapters built on identity/API/webhook/Managed Secret services. Provider access tokens never live in ordinary DocFields.
