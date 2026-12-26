# Document Runtime, Lifecycle and Workflow

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## DocumentService

One service owns aggregate document behavior:

```text
load
validate
create
save/update
submit
cancel
amend
explicit actions
archive/delete policy
child aggregates
concurrency revision
permission/audit/events
```

No fixture/import/API/automation subsystem gets a private write path.

## Document read/edit projection

DocumentService returns document data under policy; UI rendering then uses the **Operational Document Projection** from the compiled metadata contract. Normal document forms expose only selected view/layout fields that are allowed for the principal and current state. Builder/meta properties are not part of the operational edit form.

Opening the DocType definition itself in Studio/DocType Builder uses the separate **Metadata Authoring Projection**, where the complete metadata property set is inspectable and permitted properties are editable. See `04-METADATA-DOCTYPE-FIELD-ENGINE.md`.

## Lifecycle modes

Galaxy distinguishes simple, controlled, financial and immutable-event style documents. `docstatus` compatibility may be exposed where useful, but internal lifecycle semantics remain explicit.

## Concurrency

Documents use revision/ETag-style optimistic concurrency. Stale writes return conflict instead of silently overwriting newer data.

## Deletion

- draft delete is policy-controlled;
- submitted/posted records are not casually hard-deleted in production;
- masters normally archive;
- privacy workflows anonymize where required while preserving legally required audit/tombstone evidence.

## Workflow engine

Workflow builds on DocumentService and PermissionService.

Concepts:

```text
Workflow Definition
State
Transition
Guard/condition
Required role/policy
Action/side effect
History
```

Workflow never becomes a parallel database mutation engine. Transition effects call explicit document actions/services.
