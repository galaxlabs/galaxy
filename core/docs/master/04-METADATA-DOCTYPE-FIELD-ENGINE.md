# Core Metadata, DocType and Master Field Engine

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Canonical metadata layers

```text
Layer 0  Bootstrap Kernel
Layer 1  Standard App Metadata (source-owned)
Layer 2  Installed Metadata Snapshot
Layer 3  Site Customization Overlays
Layer 4  Runtime/Policy Context
Layer 5  CompiledMetaBundle
```

Runtime code never reads source JSON as a hidden fallback after the installed snapshot is authoritative.

## Foundation metadata objects

At minimum:

```text
Application
Module Def
DocType
DocField
Field Type
DocRelation
DocIndex
DocConstraint
DocPerm
DocAction
DocView
DocState
Custom Field
Property Override
Custom Permission
Metadata Version
Installed App / Installed Metadata Snapshot
Migration Record
Fixture Set / Fixture Rule
System/Security/Auth metadata as their phases land
```

## DocType aggregate root

DocType owns ordered metadata children:

```text
Fields
Permissions
Actions
Links/Relations
States
Views
Indexes
Constraints
```

Aggregate child metadata uses protected parent linkage and transactional cascade/reorder semantics. Saving DocType metadata does not execute DDL.


## Dual DocType Projection — runtime document vs metadata editor

The same DocType definition is rendered through two different **projections**, never through one overloaded form.

### 1. Operational Document Projection

When a user opens a normal document/record in Desk, Portal, Website or another operational surface, Galaxy renders only fields selected by the effective compiled view/layout and allowed by policy.

```text
CompiledMetaBundle
  + selected DocView/layout
  + FieldRule state
  + field/record permissions
  + surface context
        ↓
Operational Document Projection
        ↓
visible/editable business fields only
```

Internal schema/meta properties, protected system fields and builder-only configuration are not shown merely because they exist in metadata. System values may be rendered only through explicit framework UI such as audit/read-only info panels when policy allows.

### 2. Metadata Authoring Projection

When that DocType definition is opened in Galaxy Studio, the DocType Editor or Builder, Galaxy renders the complete metadata-authoring contract:

```text
DocType properties
DocField properties
Field Type capabilities
relations / links
permissions
actions
states
views/layout
indexes / constraints
naming / lifecycle / storage
API/UI behavior
system/meta properties
customization/ownership/source information
compiler/migration diagnostics where appropriate
```

All properties may be **visible for inspection**, but not all are editable. Immutable kernel identity, source-owned standard metadata, protected parent linkage, installed snapshot fields and security-critical system values remain read-only or unavailable according to authority.

### Projection rule

```text
DocType as business/document runtime
    -> selected operational fields

DocType as metadata being designed
    -> complete metadata properties
```

Desk/Form renderer must never infer the Builder projection. Studio/Builder must never reuse the restricted operational projection as its authoring schema. Both projections originate from the same CompiledMetaBundle/MetaService so there is no second source of truth.

## Normalized metadata envelope

Every DocType is exposed through one normalized metadata envelope regardless of
whether its field definition contains explicit layout markers. The envelope
includes identity, ownership, kind/storage flags, child/single/tree flags,
versions and hashes, fields, the compiled layout tree, aggregate collections and
compiler diagnostics. Missing optional values are represented explicitly rather
than changing the shape of the contract.

Form metadata delivery separates authored `fields` from framework
`standard_fields`. Standard identity, ownership, timestamps, revision, lifecycle
and parent-linkage fields remain available to document/runtime services without
being appended to the authored field list. The operational layout may include an
explicit framework identity control such as `name`, but it does not expose other
standard fields as ghost layout leaves.

The parent form bundle includes direct child metadata keyed by child DocType.
This lets the server renderer and authorized browser inspection use the same
field/property/options contract for every Table and Table MultiSelect field.

A DocType without Tab/Section/Column markers receives the compiler-owned
deterministic `Main` tab, section and column shell. This normalizes rendering; it
does not copy the `DocType` authoring schema into ordinary DocTypes.

## System document identity

Managed documents use immutable internal identity (UUID/ULID style) plus human/business `name`. Common system fields include ownership, create/modify identity/time, revision, lifecycle/docstatus where applicable, and archive state.

## Child DocTypes

A child is a real DocType with the same metadata capabilities plus protected framework linkage:

```text
parent_id
parent_doctype
parent_field
idx
```

A parent `Table` field is relationship/layout metadata and creates no scalar parent database column.

Site-owned DocTypes may be introduced through Studio as absent-base metadata
drafts. New definitions are validated and compiled before persistence, schema
preview remains server-owned, and activation is limited to a current additive
Class A plan until the full approval/step-up lifecycle is implemented. A child
DocType must be activated before a parent draft may reference it. Generated child
linkage columns are non-null and parent lookup columns are indexed. Child records
cannot be created as standalone documents; all writes pass through the owning
parent aggregate.

## Relationship semantics

- `Link`: scalar reference with app-level validation by default; hard FK is opt-in.
- `Dynamic Link`: target type is resolved from another field under strict metadata policy.
- `Table`: editable owned child aggregate.
- `Table MultiSelect`: selection-child semantics, distinct from an ordinary Table.
- `Multi Select`: scalar/set-like choice semantics, not a child-table synonym.

## FieldType Registry

One stateless registry describes storage, coercion, validation, rendering and capabilities. Unknown types are rejected.

Categories cover text, numeric, boolean, date/time, choice/reference, structured/file, secret-reference, and layout/no-column fields.

Layout fields such as Tab/Section/Column/Heading/Button/HTML do not create database columns.

## Master Field Engine

The V4 contract explicitly distinguishes:

```text
Field Engine   = type, behavior, rendering, validation, rules
DocType Engine = document/schema aggregate
Export Engine  = generated code/schema projection
```

### FieldRule engine

`FieldDependency` evolves into a broader controlled `FieldRule` contract for:

```text
visible / hidden
required / optional
read-only / editable
disabled / enabled
validation
dynamic options
computed value
fetch/source value
formatting
masking
permission-driven UI effects
```

Rules use a constrained condition AST/operators and field references. Untrusted metadata must not execute arbitrary Python or JavaScript.

## Code-aware fields

Editors may support JSON, Markdown, HTML, CSS, JavaScript source, Python source, Go source, SQL source, YAML, XML and Shell source. **Editor support never implies execution permission.** Execution belongs to a separate trusted runtime/security subsystem.
