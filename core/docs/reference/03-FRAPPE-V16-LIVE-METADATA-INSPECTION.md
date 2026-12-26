# Frappe v16 Live Metadata Inspection

**Inspection date:** 2026-08-12  
**Mode:** read-only source and SQL inspection

## Environment

- Bench: Docker project `E:/Projects/galaxy/frappe-v16`
- Site: `study.local`
- Frappe: `16.24.3`, branch `version-16`, commit `b02d170`
- Installed applications: Frappe only
- Database: MariaDB `11.8.8`
- Database charset/collation: `utf8mb4` / `utf8mb4_unicode_ci`
- Developer mode: enabled

No migration, repair, metadata insert, or schema write was performed. Historical
MariaDB logs showed crash recovery and a damaged `__global_search` table, so the
inspection deliberately avoided that table.

## Live Database Evidence

Approximate row counts reported by MariaDB:

| Table | Rows |
|---|---:|
| `tabDocType` | 275 |
| `tabDocField` | 3118 |
| `tabDocPerm` | 290 |
| `tabRole` | 27 |
| `tabUser` | 3 |

`ToDo` demonstrates the storage split:

- 18 explicit metadata rows exist in `tabDocField`;
- its physical `tabToDo` table contains standard columns such as `name`,
  `creation`, `modified`, `owner`, `docstatus`, and `idx` in addition to authored
  value columns;
- those standard columns are not `DocField` rows for `ToDo`;
- optional `_user_tags`, `_comments`, `_assign`, `_liked_by`, and `_seen` columns
  are framework behavior, not ordinary authored fields.

`tabDocField` itself uses the standard child envelope:

```text
parent + parentfield + parenttype + idx
```

`tabDocPerm` is also a child table. The live `DocType` definition has both
`System Manager` and `Administrator` permission rows. `Administrator` has the
`System Manager` role among its default roles.

## Source Evidence

### Quick creation

`frappe/core/doctype/doctype/doctype_list.js`:

- opens a `Create New DocType` dialog;
- collects Name, Module, Submittable, Child Table, Editable Grid, Single, Tree,
  Custom, and developer-only Virtual flags;
- inserts a `System Manager` permission row;
- inserts one authored Section Break;
- routes to the complete DocType form after creation.

Galaxy follows the identity/options/dialog and default-permission pattern, but
intentionally does **not** insert the Section Break. Galaxy authored fields start
truly empty.

### Standard fields

`frappe/model/__init__.py` defines:

```text
doctype, name, owner, creation, modified, modified_by, docstatus, idx
```

Child rows additionally use:

```text
parent, parentfield, parenttype
```

`frappe/model/meta.py` merges these with authored data fields when calculating
valid physical columns. `frappe/database/schema.py` conditionally adds `_seen`
when Track Seen is enabled.

### Permissions

`frappe/core/doctype/doctype/doctype.js` adds `System Manager` when an ordinary
new DocType has no permissions. Child tables clear permission rows because they
are written through their parent.

### Feature costs

- Track Seen adds a per-document `_seen` text column and document read/write
  behavior.
- Track Views creates `View Log` records and associated cleanup/query behavior.
- Editable Grid is specifically a child-table rendering choice.
- Submittable adds lifecycle constraints and an authored `amended_from` field.

These are not harmless checkboxes. Galaxy should activate them only with the
complete persistence, permissions, UI, audit, and scale contract.

## Galaxy Decisions

1. Keep authored `DocField` rows separate from generated system fields.
2. Keep the initial authored field list empty.
3. Add `System Manager` permission server-side rather than trusting the browser.
4. Show generated system fields read-only in Studio.
5. Treat child rows as parent-owned aggregates and block direct CRUD.
6. Keep Track Seen, Track Views, Editable Grid, and advanced lifecycle behavior
   in the future registry until their complete contracts exist.
7. Verify every activation across metadata rows, permission rows, physical
   columns, and runtime form behavior.
