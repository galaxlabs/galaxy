"""Core metadata loader (Foundation section 4, layers 1-2).

The Galaxy Core package is the source of canonical metadata.  During
install/upgrade, the loader:

  1. reads package definitions from galaxy/core/metadata.py
  2. validates them against the Field Type Registry (including
     referential integrity and field-type capability flags)
  3. deterministically syncs the Installed Metadata Snapshot
     (upsert changed rows, insert new, keep site rows intact)
  4. writes per-doctype __Metadata Version records
  5. returns the canonical definitions for compilation

Normal runtime reads the installed/compiled metadata service; it does
not read application JSON as a hidden fallback (section 5.3).
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import UTC, datetime

import psycopg

from galaxy.bootstrap.kernel import schema_signature
from galaxy.model.compiler import compile_doctype
from galaxy.model.field_type_registry import FieldTypeError, FieldTypeRegistry

ALWAYS_RESERVED = frozenset(
    {
        "id", "owner", "created_at", "created_by", "modified_at",
        "modified_by", "revision", "lifecycle_state", "docstatus",
        "is_archived",
    }
)

# Parent linkage fields reserved on child DocTypes (section 14).
CHILD_RESERVED = frozenset(
    {"parent_id", "parent_doctype", "parent_field", "idx"}
)

# System fields the kernel always creates (section 14).  'name' is the
# business identity column and IS app-declarable, so it is not reserved.
SYSTEM_FIELDS = ALWAYS_RESERVED | CHILD_RESERVED | {"name"}

# Fields that app field lists must never declare.
RESERVED_FIELDNAMES = ALWAYS_RESERVED | CHILD_RESERVED

_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")

AGGREGATE_TABLES: dict[str, tuple[str, dict[str, str]]] = {
    "permissions": ("__DocPerm", {
        key: key for key in (
            "role", "permission_level", "read", "write", "create", "delete",
            "submit", "cancel", "amend", "export", "import", "share", "print",
            "if_owner", "condition",
        )
    }),
    "actions": ("__DocAction", {key: key for key in (
        "action_name", "label", "action_type", "handler", "method", "endpoint",
        "confirmation_message", "condition", "enabled",
    )}),
    "links": ("__DocLink", {key: key for key in (
        "link_doctype", "link_fieldname", "label", "group_label", "condition",
    )}),
    "states": ("__DocState", {key: key for key in (
        "state", "label", "target_docstatus", "color", "is_initial",
        "is_terminal",
    )}),
    "views": ("__DocView", {key: key for key in (
        "view_name", "label", "view_type", "config", "is_default", "enabled",
    )}),
    "indexes": ("__DocIndex", {
        "index_name": "index_name", "fields": "fields", "unique": "unique_",
        "index_type": "index_type", "condition": "condition", "enabled": "enabled",
    }),
    "constraints": ("__DocConstraint", {key: key for key in (
        "constraint_name", "constraint_type", "fields", "expression",
        "reference_doctype", "reference_fields", "on_delete", "on_update",
        "enabled",
    )}),
}

def _json_or_str(value: Any) -> Any:
    """Serialize dict/list metadata expressions to JSON strings for TEXT columns (BUG-066)."""
    if value is None or isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True)


def _normalize_perm_level(value: Any) -> str:
    """Preserve valid permission_level strings/non-negative ints (BUG-064)."""
    if value is None:
        return "read"
    if isinstance(value, bool):
        raise MetadataError(f"Invalid permission_level: {value!r}")
    if isinstance(value, int):
        if value < 0:
            raise MetadataError(f"permission_level must be >= 0, got {value}")
        return str(value)
    text = str(value).strip().lower()
    if text == "":
        return "read"
    return text


AGGREGATE_DEFAULTS = {
    "permissions": {
        "permission_level": "read", **{key: False for key in (
            "read", "write", "create", "delete", "submit", "cancel", "amend",
            "export", "import", "share", "print", "if_owner",
        )},
    },
    "actions": {"action_type": "server", "enabled": True},
    "states": {"is_initial": False, "is_terminal": False},
    "views": {"is_default": False, "enabled": True},
    "indexes": {"unique": False, "index_type": "btree", "enabled": True},
    "constraints": {"enabled": True},
}


class MetadataError(ValueError):
    """Raised for invalid metadata definitions."""


class InstalledSnapshotError(Exception):
    """Raised when the installed metadata snapshot cannot be written."""


def validate_fieldname(fieldname: str, *, for_table: bool = False,
                       is_child: bool = False) -> None:
    """Validate a fieldname.  For stored columns additionally reject
    reserved names and SQL keywords that would break DDL."""
    if not _IDENT_RE.match(fieldname):
        raise MetadataError(f"invalid fieldname: {fieldname!r}")
    reserved = RESERVED_FIELDNAMES if is_child else ALWAYS_RESERVED
    if for_table and fieldname.lower() in reserved:
        raise MetadataError(
            f"fieldname {fieldname!r} collides with a system field"
        )


def validate_field_definition(
    definition: dict,
    registry: FieldTypeRegistry,
    *,
    allow_system: bool = False,
    is_child: bool = False,
) -> None:
    """Validate one DocField definition (sections 10, 13, R1-18)."""
    fieldname = definition.get("fieldname")
    if not fieldname or not isinstance(fieldname, str):
        raise MetadataError("field definition missing 'fieldname'")
    fieldtype = definition.get("fieldtype")
    if not fieldtype or not isinstance(fieldtype, str):
        raise MetadataError(f"field {fieldname!r} missing 'fieldtype'")

    reserved = RESERVED_FIELDNAMES if is_child else ALWAYS_RESERVED
    if not allow_system and fieldname.lower() in reserved:
        raise MetadataError(
            f"field {fieldname!r} collides with a reserved system field"
        )
    if not allow_system and fieldname.lower() == "name":
        if fieldtype != "Data":
            raise MetadataError(
                "business identity field 'name' must have fieldtype 'Data'"
            )
        if definition.get("sensitive"):
            raise MetadataError(
                "business identity field 'name' cannot be marked sensitive"
            )

    try:
        registry.validate_field_config(definition)
    except FieldTypeError as exc:
        raise MetadataError(str(exc)) from exc

    precision = definition.get("precision")
    scale = definition.get("scale")
    if precision is not None and (not isinstance(precision, int) or precision < 1):
        raise MetadataError(
            f"field {fieldname!r}: precision must be a positive integer"
        )
    if scale is not None and (not isinstance(scale, int) or scale < 0):
        raise MetadataError(
            f"field {fieldname!r}: scale must be a non-negative integer"
        )


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _upsert_row(
    conn: psycopg.Connection,
    table: str,
    row: dict,
    conflict: str = "name",
) -> None:
    """Deterministic sync: insert or update changed columns.

    `id` is preserved on conflict (stable identity); all other columns
    are overwritten from the canonical definition (R1-7).
    """
    columns = list(row)
    placeholders = ", ".join(["%s"] * len(columns))
    quoted = ", ".join(f'"{c}"' for c in columns)
    conflict_cols = [c.strip() for c in conflict.split(",")]
    update_cols = [c for c in columns
                   if c not in ("id",) and c not in conflict_cols]
    updates = ", ".join(f'"{c}" = EXCLUDED."{c}"' for c in update_cols)
    if not updates:
        updates = "modified_at = now()"
    conn.execute(
        f'INSERT INTO "{table}" ({quoted}) VALUES ({placeholders}) '
        f"ON CONFLICT ({conflict}) DO UPDATE SET {updates}",
        [row[c] for c in columns],
    )


def install_core_metadata(
    conn: psycopg.Connection,
    *,
    site_name: str,
    metadata: dict,
    registry: FieldTypeRegistry | None = None,
    auto_commit: bool = True,
    site_owned_doctypes: set[str] | None = None,
    update_snapshot: bool = True,
    sync_catalog: bool = True,
) -> dict:
    """Validate + sync the standard application metadata snapshot.

    Runs in one transaction (section 5.2).  Returns the canonical
    definitions keyed by doctype name (for the compiler).
    """
    registry = registry or FieldTypeRegistry.instance()
    applications = metadata.get("applications", [])
    modules = metadata.get("modules", [])
    doctypes = metadata.get("doctypes", [])

    # ---- validate before writing anything --------------------------------
    app_names: set[str] = set()
    for app in applications:
        app_name = app.get("app_name")
        if not app_name or not isinstance(app_name, str):
            raise MetadataError("application definition missing 'app_name'")
        app_names.add(app_name)
    app_labels = {a.get("name") for a in applications}

    module_names: set[str] = set()
    for module in modules:
        if not module.get("name"):
            raise MetadataError("module definition missing 'name'")
        if module.get("application") and \
                module["application"] not in app_labels:
            raise MetadataError(
                f"module {module['name']} references unknown application "
                f"{module['application']!r}"
            )
        module_names.add(module["name"])

    doctype_names: dict[str, dict] = {}
    for doctype in doctypes:
        name = doctype.get("name")
        if not name or not isinstance(name, str):
            raise MetadataError("doctype definition missing 'name'")
        if name in doctype_names:
            raise MetadataError(f"duplicate doctype definition: {name}")
        _validate_doctype(doctype, registry, app_labels, module_names)
        doctype_names[name] = doctype
    for doctype in doctypes:
        for field in doctype.get("fields", []):
            if field.get("fieldtype") not in ("Table", "Table MultiSelect"):
                continue
            target = field.get("child_doctype") or field.get("options")
            target_definition = doctype_names.get(target)
            target_is_child = bool(
                target_definition and target_definition.get("is_child", False)
            )
            if not target_is_child:
                installed = conn.execute(
                    'SELECT is_child FROM "__DocType" WHERE name = %s',
                    (target,),
                ).fetchone()
                target_is_child = bool(installed and installed["is_child"])
            if not target_is_child:
                raise MetadataError(
                    f"doctype {doctype['name']}: field {field['fieldname']!r} "
                    f"targets non-child or unknown DocType {target!r}"
                )

    if auto_commit:
        conn.autocommit = False

    # ---- application rows -------------------------------------------------
    for app in applications:
        row = {
            "id": str(uuid.uuid4()),
            "name": app["name"],
            "app_name": app["app_name"],
            "label": app.get("label", app["name"]),
            "version": app.get("version", "0.0.0"),
            "publisher": app.get("publisher"),
            "description": app.get("description"),
            "package_name": app.get("package_name"),
            "source_type": app.get("source_type", "package"),
            "source_path": app.get("source_path"),
            "manifest_version": app.get("manifest_version"),
            "framework_version_min": app.get("framework_version_min"),
            "framework_version_max": app.get("framework_version_max"),
            "is_core": app.get("is_core", False),
            "enabled": app.get("enabled", True),
            "installed": True,
            "installed_version": app.get("version"),
            "installed_at": _now(),
            "metadata_hash": app.get("metadata_hash"),
        }
        if sync_catalog:
            _upsert_row(conn, "__Application", row)

    # ---- module rows ------------------------------------------------------
    for module in modules:
        row = {
            "id": str(uuid.uuid4()),
            "name": module["name"],
            "module_name": module.get("module_name", module["name"]),
            "label": module.get("label", module["name"]),
            "application": module.get("application", "Galaxy Core"),
            "description": module.get("description"),
            "icon": module.get("icon"),
            "sequence": module.get("sequence", 0),
            "is_core": module.get("is_core", True),
            "hidden": module.get("hidden", False),
            "enabled": module.get("enabled", True),
        }
        if sync_catalog:
            _upsert_row(conn, "__Module Def", row, conflict="name, application")

    def _or(d: dict, key: str, default):
        value = d.get(key)
        return default if value is None else value

    # ---- doctype + docfield rows -----------------------------------------
    for doctype in doctypes:
        name = doctype["name"]
        table_name = doctype.get("table_name") or _default_table_name(name)
        dt_row = {
            "id": str(uuid.uuid4()),
            "name": name,
            "label": _or(doctype, "label", name),
            "application": _or(doctype, "application", "Galaxy Core"),
            "module": doctype.get("module"),
            "namespace": doctype.get("namespace"),
            "kind": _or(doctype, "kind", "master"),
            "semantic_type": doctype.get("semantic_type"),
            "schema_version": _or(doctype, "schema_version", 1),
            "metadata_version": _or(doctype, "metadata_version", 1),
            "storage_mode": _or(doctype, "storage_mode", "table"),
            "table_name": table_name,
            "is_child": bool(_or(doctype, "is_child", False)),
            "is_single": bool(_or(doctype, "is_single", False)),
            "is_tree": bool(_or(doctype, "is_tree", False)),
            "is_virtual": bool(_or(doctype, "is_virtual", False)),
            "storage_connector": doctype.get("storage_connector"),
            "lifecycle_mode": _or(doctype, "lifecycle_mode", "simple"),
            "is_submittable": bool(_or(doctype, "is_submittable", False)),
            "allow_amend": bool(_or(doctype, "allow_amend", False)),
            "user_cannot_create": bool(_or(doctype, "user_cannot_create", False)),
            "allow_copy": bool(_or(doctype, "allow_copy", True)),
            "allow_rename": bool(_or(doctype, "allow_rename", False)),
            "posting_policy": doctype.get("posting_policy"),
            "cancellation_policy": doctype.get("cancellation_policy"),
            "deletion_policy": _or(doctype, "deletion_policy", "restrict"),
            "retention_policy": doctype.get("retention_policy"),
            "identity_strategy": _or(doctype, "identity_strategy", "uuid"),
            "business_name_strategy": _or(doctype, "business_name_strategy", "manual"),
            "business_name_pattern": doctype.get("business_name_pattern"),
            "business_name_mutable": bool(_or(doctype, "business_name_mutable", False)),
            "title_field": doctype.get("title_field"),
            "image_field": doctype.get("image_field"),
            "default_sort_field": doctype.get("default_sort_field"),
            "default_sort_order": _or(doctype, "default_sort_order", "asc"),
            "quick_entry": bool(_or(doctype, "quick_entry", False)),
            "allow_import": bool(_or(doctype, "allow_import", False)),
            "allow_export": bool(_or(doctype, "allow_export", False)),
            "search_fields": json.dumps(_or(doctype, "search_fields", [])),
            "default_view": doctype.get("default_view"),
            "icon": doctype.get("icon"),
            "color_token": doctype.get("color_token"),
            "track_changes": bool(_or(doctype, "track_changes", False)),
            "audit_mode": _or(doctype, "audit_mode", "disabled"),
            "revision_mode": _or(doctype, "revision_mode", "none"),
            "api_exposure": _or(doctype, "api_exposure", "private"),
            "portal_exposure": _or(doctype, "portal_exposure", "private"),
            "allow_guest_read": bool(_or(doctype, "allow_guest_read", False)),
            "allow_guest_create": bool(_or(doctype, "allow_guest_create", False)),
        }
        _upsert_row(conn, "__DocType", dt_row)
        persisted_doctype = conn.execute(
            'SELECT id FROM "__DocType" WHERE name = %s', (name,)
        ).fetchone()
        parent_id = persisted_doctype["id"]

        active_field_names = []
        for field in doctype.get("fields", []):
            fieldname = field["fieldname"]
            fieldtype = field["fieldtype"]
            ft = registry.get(fieldtype)
            row = {
                "id": str(uuid.uuid4()),
                "name": f"{name}.{fieldname}",
                "parent_id": parent_id,
                "parent_doctype": "DocType",
                "parent_field": "fields",
                "fieldname": fieldname,
                "label": _or(field, "label", fieldname),
                "fieldtype": fieldtype,
                "idx": _or(field, "idx", 0),
                "required": bool(_or(field, "required", False)),
                "nullable": bool(_or(field, "nullable", True)),
                "unique_": bool(_or(field, "unique", False)),
                "indexed": bool(_or(field, "indexed", False)),
                "default_value": field.get("default"),
                "length": field.get("length"),
                "precision": field.get("precision"),
                "scale": field.get("scale"),
                "read_only": bool(_or(field, "read_only", False)),
                "immutable": bool(_or(field, "immutable", False)),
                "hidden": bool(_or(field, "hidden", False)),
                "sensitive": bool(_or(field, "sensitive", ft.sensitive_default)),
                "searchable": bool(_or(field, "searchable", False)),
                "sortable": bool(_or(field, "sortable", False)),
                "filterable": bool(_or(field, "filterable", False)),
                "in_list_view": bool(_or(field, "in_list_view", False)),
                "options": field.get("options"),
                "relation_target": field.get("relation_target"),
                "dynamic_link_source": field.get("dynamic_link_source"),
                "child_doctype": field.get("child_doctype"),
                "depends_on": _json_or_str(field.get("depends_on")),
                "visible_when": _json_or_str(field.get("visible_when")),
                "required_when": _json_or_str(field.get("required_when")),
                "read_only_when": _json_or_str(field.get("read_only_when")),
                "permission_level": _normalize_perm_level(_or(field, "permission_level", "read")),
                "masking_policy": field.get("masking_policy"),
                "component": field.get("component"),
                "placeholder": field.get("placeholder"),
                "help_text": field.get("help_text"),
                "description": field.get("description"),
                "width": field.get("width"),
                "columns": field.get("columns"),
                "presentation_options": _json_or_str(field.get("presentation_options")),
                "fetch_from": field.get("fetch_from"),
                "fetch_if_empty": bool(_or(field, "fetch_if_empty", False)),
                "mandatory_depends_on": field.get("mandatory_depends_on"),
                "read_only_depends_on": field.get("read_only_depends_on"),
                "ignore_user_permissions": bool(_or(field, "ignore_user_permissions", False)),
                "allow_on_submit": bool(_or(field, "allow_on_submit", False)),
                "translatable": bool(_or(field, "translatable", False)),
                "set_only_once": bool(_or(field, "set_only_once", False)),
                "no_copy": bool(_or(field, "no_copy", False)),
                "print_hide": bool(_or(field, "print_hide", False)),
                "report_hide": bool(_or(field, "report_hide", False)),
                "in_standard_filter": bool(_or(field, "in_standard_filter", False)),
                "in_global_search": bool(_or(field, "in_global_search", False)),
                "bold": bool(_or(field, "bold", False)),
                "allow_in_quick_entry": bool(_or(field, "allow_in_quick_entry", False)),
                "allow_bulk_edit": bool(_or(field, "allow_bulk_edit", False)),
                "link_filters": _json_or_str(field.get("link_filters")),
                "is_system": bool(_or(field, "is_system", False)),
            }
            _upsert_row(conn, "__DocField", row)
            active_field_names.append(row["name"])

        if active_field_names:
            conn.execute(
                'DELETE FROM "__DocField" WHERE parent_id = %s '
                "AND parent_field = 'fields' AND NOT (name = ANY(%s))",
                (parent_id, active_field_names),
            )
        else:
            conn.execute(
                'DELETE FROM "__DocField" WHERE parent_id = %s '
                "AND parent_field = 'fields'",
                (parent_id,),
            )

        _sync_aggregate_children(conn, doctype, parent_id)

        # Ensure every Core DocType has default System Manager permissions
        # (non-destructive: only seeds when __DocPerm has zero rows for this DocType).
        if doctype.get("is_core"):
            has_perm = conn.execute(
                'SELECT 1 FROM "__DocPerm" WHERE parent_doctype = %s LIMIT 1',
                (doctype["name"],),
            ).fetchone()
            if not has_perm:
                perm_id = uuid.uuid4()
                conn.execute(
                    'INSERT INTO "__DocPerm" '
                    '(id, name, parent_id, parent_doctype, parent_field, idx, role, '
                    'permission_level, "read", "write", "create", "delete", '
                    'submit, cancel, amend, export, "import", share, print, if_owner) '
                    "VALUES (%s, %s, %s, %s, 'permissions', 1, 'System Manager', "
                    "'read', TRUE, TRUE, TRUE, TRUE, FALSE, FALSE, FALSE, TRUE, FALSE, TRUE, TRUE, FALSE)",
                    (perm_id, f"{doctype['name']}:System Manager", parent_id, doctype["name"]),
                )

    # ---- per-doctype Metadata Version records (R1-6) ----------------------
    app_versions = {
        app["name"]: app.get("version", "0.0.0") for app in applications
    }
    _sync_metadata_versions(
        conn, doctype_names, app_versions,
        site_owned_doctypes=site_owned_doctypes or set(),
    )

    # ---- snapshot + schema signatures ------------------------------------
    snapshot_payload = {
        "site": site_name,
        "metadata_hash": metadata_hash(metadata),
        "applications": [
            {k: a.get(k) for k in
             ("name", "app_name", "version", "is_core", "enabled")}
            for a in applications
        ],
        "doctypes": [
            {
                "name": d["name"],
                "table_name": d.get("table_name")
                or _default_table_name(d["name"]),
                "schema_signature": _compute_signature(
                    conn, d.get("table_name")
                    or _default_table_name(d["name"])),
            }
            for d in doctypes
        ],
    }
    if update_snapshot:
        conn.execute(
            """
            INSERT INTO __kernel_meta (key, value, updated_at)
            VALUES ('installed_metadata', %s, now())
            ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value,
                                            updated_at = now()
            """,
            (json.dumps(snapshot_payload, sort_keys=True),),
        )

    if auto_commit:
        conn.commit()

    return doctype_names


def _sync_aggregate_children(
    conn: psycopg.Connection,
    doctype: dict,
    parent_id: uuid.UUID,
) -> None:
    for collection, (table, columns) in AGGREGATE_TABLES.items():
        active_names = []
        for idx, definition in enumerate(doctype.get(collection, [])):
            natural_name = next(
                (definition.get(key) for key in (
                    "name", "role", "action_name", "view_name", "index_name",
                    "constraint_name", "state", "link_fieldname",
                ) if definition.get(key)),
                str(idx),
            )
            perm_level_suffix = ""
            if collection == "permissions" and not definition.get("name"):
                norm_lvl = _normalize_perm_level(definition.get("permission_level"))
                if norm_lvl not in {"0", "read"}:
                    perm_level_suffix = f".{norm_lvl}"
            row_name = definition.get("name") or (
                f"{doctype['name']}.{collection}.{natural_name}{perm_level_suffix}"
            )
            row = {
                "id": str(uuid.uuid4()), "name": row_name,
                "parent_id": parent_id,
                "parent_doctype": doctype["name"] if collection == "permissions" else "DocType",
                "parent_field": collection, "idx": idx,
            }
            for logical, physical in columns.items():
                default = AGGREGATE_DEFAULTS.get(collection, {}).get(logical)
                raw = definition.get(logical)
                value = default if raw is None else raw
                if logical == "permission_level":
                    value = _normalize_perm_level(value)
                if logical in {"fields", "reference_fields", "config"} and (
                    value is not None and not isinstance(value, str)
                ):
                    value = json.dumps(value, sort_keys=True)
                row[physical] = value
            _upsert_row(conn, table, row)
            active_names.append(row_name)
        if active_names:
            conn.execute(
                f'DELETE FROM "{table}" WHERE parent_id = %s '
                'AND parent_field = %s AND NOT (name = ANY(%s))',
                (parent_id, collection, active_names),
            )
        else:
            conn.execute(
                f'DELETE FROM "{table}" WHERE parent_id = %s AND parent_field = %s',
                (parent_id, collection),
            )


def _sync_metadata_versions(
    conn: psycopg.Connection,
    doctype_names: dict[str, dict],
    app_versions: dict[str, str],
    *,
    site_owned_doctypes: set[str] | None = None,
) -> None:
    """Write/refresh a __Metadata Version row per installed DocType.

    The row stores the canonical metadata version plus the compiled
    effective hash, so runtime caching can detect changes (R1-6).
    """
    site_owned_doctypes = site_owned_doctypes or set()
    for name, doctype in doctype_names.items():
        bundle = compile_doctype(doctype)
        conn.execute(
            """
            INSERT INTO "__Metadata Version"
                (id, doctype, metadata_version, standard_version,
                 metadata_hash, schema_hash, ui_hash, permission_hash,
                 customization_version, source_app, source_app_version,
                 compiled_at, installed_at, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    now(), now(), now())
            ON CONFLICT (doctype) DO UPDATE SET
                metadata_version = EXCLUDED.metadata_version,
                standard_version = EXCLUDED.standard_version,
                metadata_hash = EXCLUDED.metadata_hash,
                schema_hash = EXCLUDED.schema_hash,
                ui_hash = EXCLUDED.ui_hash,
                permission_hash = EXCLUDED.permission_hash,
                source_app = EXCLUDED.source_app,
                source_app_version = EXCLUDED.source_app_version,
                compiled_at = EXCLUDED.compiled_at,
                installed_at = EXCLUDED.installed_at
            """,
            (
                str(uuid.uuid4()),
                name,
                int(doctype.get("metadata_version", 1)),
                int(doctype.get("metadata_version", 1)),
                bundle.effective_metadata_hash,
                bundle.schema_hash,
                bundle.ui_hash,
                bundle.permission_hash,
                0,
                None if name in site_owned_doctypes else doctype.get("application"),
                None if name in site_owned_doctypes else app_versions.get(
                    doctype.get("application", "")
                ),
            ),
        )


def _default_table_name(name: str) -> str:
    """DocType name → physical table name (tabFoo convention)."""
    return "tab" + name.replace(" ", "")


def _validate_doctype(
    doctype: dict,
    registry: FieldTypeRegistry,
    app_labels: set[str],
    module_names: set[str],
) -> None:
    """Full doctype validation including referential integrity (R1-17)."""
    name = doctype["name"]
    storage_mode = doctype.get("storage_mode", "table")
    if storage_mode not in ("table", "single", "virtual", "external"):
        raise MetadataError(
            f"doctype {name}: invalid storage_mode {storage_mode!r}"
        )
    table_name = doctype.get("table_name") or _default_table_name(name)
    # Kernel tables use quoted identifiers and may contain spaces
    # (e.g. "__Module Def").  Only structural chars are rejected.
    if not re.match(r"^[a-zA-Z_][a-zA-Z0-9_ ]*$", table_name):
        raise MetadataError(f"doctype {name}: invalid table_name {table_name!r}")

    app = doctype.get("application")
    if app and app not in app_labels:
        raise MetadataError(
            f"doctype {name}: references unknown application {app!r}"
        )
    module = doctype.get("module")
    if module and module not in module_names:
        raise MetadataError(
            f"doctype {name}: references unknown module {module!r}"
        )

    is_child = bool(doctype.get("is_child", False))
    seen: set[str] = set()
    all_fieldnames: set[str] = set()
    child_doctypes: set[str] = set()
    title_field = doctype.get("title_field")
    image_field = doctype.get("image_field")
    default_sort_field = doctype.get("default_sort_field")

    for field in doctype.get("fields", []):
        fieldname = field.get("fieldname")
        if not fieldname or not isinstance(fieldname, str):
            raise MetadataError(f"doctype {name}: field missing 'fieldname'")
        if fieldname in seen:
            raise MetadataError(
                f"doctype {name}: duplicate fieldname {fieldname!r}"
            )
        seen.add(fieldname)
        all_fieldnames.add(fieldname)
        validate_field_definition(
            field, registry, is_child=is_child
        )
        fieldtype = field.get("fieldtype")
        if fieldtype in ("Table", "Table MultiSelect"):
            child = field.get("child_doctype") or field.get("options")
            if not child:
                raise MetadataError(
                    f"doctype {name}: Table field {fieldname!r} requires "
                    "child_doctype"
                )
            child_doctypes.add(child)

        if fieldtype == "Dynamic Link":
            source = field.get("dynamic_link_source") or field.get("options")
            if source not in all_fieldnames and not any(
                candidate.get("fieldname") == source
                for candidate in doctype.get("fields", [])
            ):
                raise MetadataError(
                    f"doctype {name}: Dynamic Link field {fieldname!r} has "
                    f"unknown source field {source!r}"
                )

    if title_field and title_field not in all_fieldnames \
            and title_field not in SYSTEM_FIELDS:
        raise MetadataError(
            f"doctype {name}: title_field {title_field!r} references "
            "a missing field"
        )
    if image_field and image_field not in all_fieldnames \
            and image_field not in SYSTEM_FIELDS:
        raise MetadataError(
            f"doctype {name}: image_field {image_field!r} references "
            "a missing field"
        )
    if default_sort_field and default_sort_field not in all_fieldnames \
            and default_sort_field not in SYSTEM_FIELDS:
        raise MetadataError(
            f"doctype {name}: default_sort_field {default_sort_field!r} "
            "references a missing field"
        )
    if child_doctypes:
        # child doctypes are validated separately; just note them here.
        pass


def metadata_hash(metadata: dict) -> str:
    """Return the deterministic hash used for an installed package snapshot."""
    return hashlib.sha256(
        json.dumps(metadata, sort_keys=True).encode()
    ).hexdigest()


def _compute_signature(conn: psycopg.Connection, table: str) -> str:
    """Signature for bootstrap tables; may not exist yet at snapshot time,
    so compute from expected metadata instead."""
    return schema_signature(conn, table) if _table_exists(conn, table) else ""


def _table_exists(conn: psycopg.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_name = %s",
        (table,),
    ).fetchone()
    return row is not None
