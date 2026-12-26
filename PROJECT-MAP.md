# Project Map

## Direction
1. `core/` is the kernel baseline (invariants: metadata canonical; MetaService sole metadata gateway; MigrationService sole DDL authority; DocumentService owns aggregate writes; PermissionService owns authorization).
2. Merge plan (needs approval before implementing): bring `services/platform-engine` capabilities (outbox, jobs, audit, sessions, feature flags, multi-site, app discovery) into the kernel behind V1 invariants; mine `archive/galaxy-legacy` for features.
3. Then: Studio/builder, local-first sync, plugin tiers, benchmarks.

## Known V1 gaps
ordinary-user authorization, persistent sessions, persistent audit, shared_tenant, jobs/events runtime, website runtime, file storage hardening, MySQL conformance, Studio apply.

## Path notes
Files in `core/` and `platform-services/` were rewritten to the new locations. Historical docs under `core/docs/archive` still mention the old `E:\Projects\galaxy` path on purpose.
Design document: "Galaxy Next - Framework Kernel Design" (Claude Doc).
