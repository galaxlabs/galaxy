# Metadata Origins, Bootstrap, and JSON

## Metadata Sources

Galaxy currently has three intentional metadata origins.

| Origin | Authoring source | Installed ownership |
|---|---|---|
| Galaxy Core | Python definitions in `galaxy/core/metadata.py` | source-owned |
| Packaged application | JSON under `modules/<module>/doctypes/<doctype>/` | source-owned |
| Studio | `__Metadata Draft.definition_json` in the site database | site-owned |

Studio activation does not automatically write a JSON file. A site-owned
definition stays in the site database unless a future explicit promotion/export
operation moves it into an application package.

Automatic source-file writes are deliberately avoided because package trees can
be shared by several sites, mounted read-only, or governed by source control.

## Bootstrap Behavior

`bootstrap_site()` installs Galaxy Core metadata from `CORE_METADATA` and records
the Core package snapshot. It does not scan Studio drafts and does not replace or
delete unrelated site-owned definitions.

Packaged application JSON is loaded through `AppMetadataLoader` and activated
through the application lifecycle. Application generations are tracked separately
from the Core bootstrap snapshot.

Studio drafts are not active metadata. Only a successful sequence of Draft,
Migration Preview, and Activate installs the definition and physical schema.

## Generated Fields

The compiler generates these common fields for stored documents:

```text
id
name
owner
created_at
created_by
modified_at
modified_by
revision
lifecycle_state
docstatus
is_archived
```

Child DocTypes additionally receive:

```text
parent_id
parent_doctype
parent_field
idx
```

Generated fields:

- participate in compiled metadata and physical schema;
- appear separately as system fields in Studio;
- are not stored as authored `__DocField` rows;
- are not written into application DocType JSON as authored fields.

## File Authoring Status

`FileAuthoringService` is experimental and is not part of bootstrap, Studio, or
application activation. Its historical singular `doctype/` layout also differs
from the supported application loader's plural `doctypes/` layout. It must not be
used as an automatic synchronization authority until it is routed through the
same validation, migration, ownership, and lifecycle services.

## Status Meaning

- **Draft:** durable candidate only; absent from Records.
- **Previewed:** schema plan exists; active metadata remains unchanged.
- **Activated:** metadata rows and schema were synchronized; operational parent
  table DocTypes appear in Records.
- **Source-owned:** changes activate through an application upgrade.
- **Site-owned:** created and governed within one site.
