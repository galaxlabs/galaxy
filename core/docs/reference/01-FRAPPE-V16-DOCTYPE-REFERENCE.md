# Reference — Frappe v16 DocType/DocField Baseline

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** REFERENCE  
**Reconciled:** 2026-08-10  


## Purpose

This document preserves the prior Frappe v16/develop comparison so Galaxy does not accidentally omit whole classes of metadata behavior. It is not a requirement to clone Frappe or match exact field counts.

## Observed reference lessons from the prior review

- Frappe exposes a broad selectable DocField type catalog (roughly mid-40s in the inspected snapshot).
- Normal documents receive framework system fields; child records receive additional parent-linkage fields.
- DocType and DocField themselves are large metadata contracts, not tiny tables.
- Layout fields are metadata even when they create no physical DB column.
- Effective Meta merges standard definition, Custom Fields, property overrides/setters, permissions, actions/links and valid-column/runtime caches.
- Special metadata DocTypes require protected bootstrap/synchronization to resolve circular self-description.
- Parent metadata delivery includes the metadata graph needed to render child tables.

## Galaxy conclusions

Galaxy therefore keeps:

```text
protected bootstrap kernel
rich DocType aggregate
explicit child envelope
one compiler/MetaService
overlay customization
layout-only FieldTypes
first-class relations/actions/permissions/states/views/indexes/constraints
```

Galaxy deliberately does **not** chase Frappe's exact table names, field counts, APIs or code structure.
