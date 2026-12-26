# Galaxy Master Glossary

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Core terms

**Application** — installable/versioned Galaxy package that owns domain metadata and behavior.  
**Module** — organizational namespace within an application.  
**DocType** — aggregate metadata definition for a document/entity/config/child/event/system/virtual type.  
**DocField** — ordered field metadata owned by a DocType.  
**FieldType** — registry definition describing storage/coercion/validation/rendering capabilities.  
**FieldRule** — constrained conditional behavior affecting visibility, required/read-only state, validation, dynamic options, computed/fetched values or masking.  
**CompiledMetaBundle** — immutable effective metadata output consumed by runtime services.  
**MetaService** — sole runtime gateway for effective metadata.  
**MigrationService** — sole DDL/schema-evolution authority.  
**DocumentService** — aggregate document CRUD/lifecycle authority.  
**QueryService** — authorized/tenant-aware query abstraction.  
**PermissionService** — authorization/policy authority.  
**RequestContext** — server-resolved site/tenant/principal/locale/security context.  
**Site** — Galaxy runtime installation boundary; default mode maps one site to one database.  
**Tenant** — logical tenant scope used only in tenancy modes that require it.  
**Planet** — optional UX/product metaphor for one product/site/business world; not a low-level identity.  
**Custom Field** — site-owned field overlay against standard metadata or part of a custom DocType.  
**Property Override** — allowlisted site metadata-property overlay.  
**Fixture** — deterministic versioned configuration synchronization record, not backup.  
**Managed Secret** — encrypted retrievable integration credential protected by step-up/reveal policy.  
**System User** — internal Desk/Studio/administrative identity.  
**Portal User** — authenticated external-user identity.  
**Guest** — anonymous/public identity.  
**Bootstrap UI** — zero-database installer surface; not Desk.  
**Galaxy Desk** — internal operational UI.  
**Galaxy Studio** — application/metadata authoring UI.  
**Galaxy Portal** — authenticated external-user UI.  
**Galaxy Website** — public WWW/content layer.  
**Platform Site Registry** — multi-site provisioning/operations registry outside ordinary site business data.  
**Capability** — logical optional feature resolved to an approved provider/package/infrastructure implementation.  
**App Profile** — curated recommended capability set.  
**Outbox** — transactionally persisted integration/event emission queue.  
**Drift** — mismatch between desired compiled schema, actual database state and/or last applied migration state.  
**Conformance** — executable tests proving an implementation obeys Galaxy contracts.

**Operational Document Projection** — effective subset of compiled DocType metadata used to render a normal document/form on Desk, Portal, Website or another operational surface; includes only selected view/layout fields allowed by rules and policy.  
**Metadata Authoring Projection** — complete DocType/DocField metadata property model used by Galaxy Studio/DocType Editor/Builder; properties may be inspectable while protected/immutable ones remain non-editable.

