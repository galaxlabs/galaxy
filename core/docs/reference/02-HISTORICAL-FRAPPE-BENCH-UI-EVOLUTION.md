# Historical Frappe and Bench UI Evolution

**Research date:** 2026-08-12  
**Sources:** full upstream histories under `E:/Projects/galaxy/ref-library/`

## Purpose

Galaxy will evolve incrementally from a small core. Frappe and Bench are used to
understand which abstractions survived years of production use, not as layouts or
code to copy.

## Early Frappe/WebNotes Core

The 2011 root already used a compact metadata pipeline:

```text
DocType + ordered DocFields
-> one form renderer
-> scalar controls and simple layout breaks
-> child-table rows
-> one parent/child document graph
-> one transactional save boundary
```

Evidence:

- root `cgi-bin/core/doctype/doctype/doctype.txt` and
  `cgi-bin/core/doctype/docfield/docfield.txt` define metadata about metadata;
- root `js/form.compressed.js` contains the client form runtime;
- root `cgi-bin/webnotes/widgets/form.py` loads metadata/documents and saves parent
  plus child documents;
- `v3.1.0:public/js/wn/form/layout.js` interprets ordered fields, Section Break and
  Column Break;
- `v3.1.0:public/js/wn/form/control.js` maps field types to controls;
- `v3.1.0:public/js/wn/form/grid.js` owns ordered child rows;
- `v3.1.0:public/js/wn/model/doclist.js` validates and saves the complete graph.

## Additions Over Time

| Era | Main addition | Cost |
|---|---|---|
| v3 | separate layout, control and grid modules | small, durable core |
| v5 | permissions, dependencies, workflow states, Desk side surfaces | form controller expands |
| v7 | quick entry and richer editable grids | second creation path |
| v10 | controls and grids split into files | better ownership, same coupling |
| v12 | modern promise-aware form controller | integration hub remains large |
| v14 | tabs, explicit layout objects, child pagination, undo | layout/grid become subsystems |
| v16 | mature Desk, workflow, realtime, preferences, tours and rich controls | thousands of lines around unchanged core |

The stable architecture is the metadata/control/layout/document-graph pipeline.
The accumulated complexity is mostly product surface around that pipeline.

## Frappe Patterns Galaxy Adopts

1. Ordered metadata drives both form layout and child-row order.
2. One explicit field-type registry creates controls.
3. Table fields represent owned aggregates, not scalar parent columns.
4. Parent and child values save through one document transaction.
5. A child row reuses scalar controls, but not the entire top-level workspace.
6. Creation may show fewer properties, but it must use the same validation and
   save service as the complete editor.

## Frappe Complexity Galaxy Rejects For Now

- reflective global `Control<FieldType>` lookup;
- arbitrary executable dependency expressions;
- global `cur_frm` as mutable authority;
- separate quick-entry persistence lifecycle;
- recursively embedding the complete form shell in child rows;
- combining routing, workflow, realtime, printing, sidebar and persistence in one
  form controller;
- user layout preferences, child pagination and alternate layouts before measured
  need.

## Early Bench Boundary

Bench began in 2014 as a thin CLI orchestrator:

```text
apps + sites + config + logs + environment
-> fetch/install app code
-> invoke Frappe site commands
-> generate process/proxy configuration
-> coordinate backup/update/restart
```

Evidence:

- commit `a395b155`: `bench/utils.py`, `bench/app.py`, `bench/config.py`;
- `v0.9:bench/cli.py` delegates site behavior to Frappe;
- `v1.0:bench/cli.py` discovers framework/app commands through
  `frappe.utils.bench_helper`;
- `v3.0:bench/config/templates/Procfile` defines process topology while Frappe
  implements web, scheduler and worker behavior;
- `v5.0:docs/bench_usage.md` explicitly states many `bench` commands live in
  Frappe, not Bench;
- current `develop:bench/cli.py` retains the same ownership split.

## Bench Patterns Galaxy Adopts

1. Runtime UI and operator control plane are separate authority domains.
2. The CLI and future operator UI call shared lifecycle services.
3. Backup, preview, confirmation, progress, recovery and final status are explicit.
4. Operator tooling owns process, database, app source, deployment and TLS mechanics.
5. Desk/Studio owns documents, metadata, forms, permissions and site-local behavior.

## Minimal Galaxy UI Generations

### Generation 1: Core authoring and documents

- new DocType: Setup, Fields, Form preview, Access;
- scalar controls from an explicit registry;
- Section and Column layout only;
- ordered child rows with add/edit/remove/reorder;
- one server-authoritative parent/child transaction;
- draft, migration preview and Class A activation remain separate steps.

### Generation 2: Operational efficiency

- list filters and pagination;
- constrained quick creation using the same save command;
- improved link search and validation feedback;
- reusable toolbar/activity composition points.

### Generation 3: Governance and scale

- Class B/C approval and step-up;
- source-owned app upgrade proposals;
- multi-candidate atomic parent/child activation;
- operation history/recovery and permission-complete Studio.

### Later, only from measured need

- alternate layouts, user layout preferences, grid pagination, workflow UI,
  realtime collaboration, tours and rich visual builders.

## Next Decision

New DocType creation should not initially expose the complete mature 10-tab
authoring surface. It should start with the four Generation-1 steps while the
complete Builder remains available for inspection and later editing.
