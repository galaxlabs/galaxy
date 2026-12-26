# DocType and DocField Feature Registry

This registry preserves Galaxy metadata ideas without commented schema or dead
runtime code. Removing a property from the initial creation dialog does not mean
the property is discarded. Implemented properties remain in metadata; partial
and future properties are introduced to ordinary users only when their complete
runtime contract is verified.

## Status Definitions

- **Implemented:** consumed by compiler, schema, document, API, policy, or UI.
- **Partial:** persisted or compiled, but its complete runtime behavior is absent.
- **Future:** researched or previously designed, but not an active contract.

## Active DocType Properties

| Feature | Status | Reason retained |
|---|---|---|
| `kind`, `storage_mode`, `is_child`, `is_single`, `is_tree` | Implemented | Controls storage and aggregate behavior. |
| `schema_version`, `metadata_version` | Implemented | Metadata and migration identity. |
| `business_name_mutable` | Implemented | Enforced by document updates. |
| `title_field`, `search_fields`, default sorting | Implemented | Link search and query presentation. |
| `track_changes`, `audit_mode` | Partial | Compiler contract exists; complete audit history remains future work. |
| `api_exposure`, guest read/create | Implemented | API policy input. |
| fields, permissions, actions, links, states, views, indexes, constraints | Implemented | First-class owned metadata collections. |

## Active DocField Properties

| Feature | Status | Reason retained |
|---|---|---|
| nullability, uniqueness, index, length, precision, scale, default | Implemented | Physical schema contract. |
| relation target, dynamic-link source, child DocType | Implemented | Explicit relationship model. |
| immutable, sensitive, searchable | Implemented | Write and search behavior. |
| visible/required/read-only conditions | Implemented | Controlled condition model without executable expressions. |
| component, placeholder, help, description, width, columns | Implemented/Partial | Compiled UI contract; custom component breadth is still limited. |
| permission level, masking policy | Partial | Full ordinary-user field authorization is not complete. |
| sortable, filterable, presentation options | Partial | Metadata transport exists; all consumers are not complete. |

## Future DocType Features

| Feature | Intended value | Activation gate |
|---|---|---|
| Track Seen / Track Views | Per-user seen state and aggregate view history | Privacy policy, retention, indexes, API, UI, audit, and scale tests. |
| Gridable | Declare that a DocType supports a grid-oriented workspace | Concrete list/grid renderer and accessibility contract. |
| Advanced naming strategies | Series, field, expression, provider and ULID names | Collision-safe naming service and migration tests. |
| Controlled/financial/immutable lifecycle | Strong state and posting semantics | Workflow, permissions, ledger rules, cancellation and audit. |
| Posting/cancellation/deletion/retention policies | Govern business-document lifecycle | Policy engine, recovery, operator controls and tests. |
| External storage connector | Provider-backed records | Provider protocol, transactions/compensation, permissions and observability. |
| Revision mode | Versioned business records | Immutable history, comparison UI and retention policy. |
| Semantic type and color token | Domain and presentation semantics | Registered vocabulary and theme consumers. |
| Portal exposure | Public/self-service record behavior | Portal permission and data-isolation completion. |

## Future Field Behaviors

- computed values and formulas;
- fetch/source rules;
- dynamic option providers;
- formatting and validation rule objects;
- permission-driven visibility and masking effects;
- registered custom components and presentation schemas.

These should generally become explicit FieldRule or component metadata rather
than accumulating nullable columns on DocField.

## Adoption Rule

A future feature becomes active only after metadata, compiler, persistence, API,
permissions, UI, audit, tests, migration, deployment, and rollback behavior are
defined. Until then, this registry is the authoritative preservation mechanism.
