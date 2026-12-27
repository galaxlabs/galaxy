"""Metadata Compiler (Foundation section 19).

Only this service merges the metadata layers into a
CompiledMetaBundle.  Consumers must not re-merge metadata.

CompiledMetaBundle carries four independently scoped hashes:

    effective_metadata_hash  - every property that affects runtime behavior
                               (UI, permissions, validation, presentation)
    schema_hash              - properties that affect physical schema only

    ui_hash                  - layout and presentation properties
    permission_hash          - authorization and field-access properties
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from dataclasses import field as dc_field
from types import MappingProxyType
from typing import Any

from galaxy.model.conditions import CompiledCondition, ConditionSyntaxError, compile_condition
from galaxy.model.field_type_registry import FieldTypeError, FieldTypeRegistry

# Common system fields present on every stored document (section 14).
COMMON_SYSTEM_FIELD_DEFS: dict[str, dict[str, Any]] = {
    "id": {"fieldname": "id", "label": "ID", "fieldtype": "Data",
           "is_system": True, "read_only": True, "nullable": False,
           "unique": True, "indexed": True},
    "name": {"fieldname": "name", "label": "Name", "fieldtype": "Data",
              "is_system": True, "nullable": False,
              "unique": True, "indexed": True},
    "owner": {"fieldname": "owner", "label": "Owner", "fieldtype": "Data",
              "is_system": True, "read_only": True},
    "created_at": {"fieldname": "created_at", "label": "Created At",
                   "fieldtype": "Datetime", "is_system": True,
                   "read_only": True},
    "created_by": {"fieldname": "created_by", "label": "Created By",
                   "fieldtype": "Data", "is_system": True, "read_only": True},
    "modified_at": {"fieldname": "modified_at", "label": "Modified At",
                    "fieldtype": "Datetime", "is_system": True,
                    "read_only": True},
    "modified_by": {"fieldname": "modified_by", "label": "Modified By",
                    "fieldtype": "Data", "is_system": True, "read_only": True},
    "revision": {"fieldname": "revision", "label": "Revision",
                 "fieldtype": "Int", "is_system": True, "read_only": True},
    "lifecycle_state": {"fieldname": "lifecycle_state", "label": "Lifecycle",
                        "fieldtype": "Data", "is_system": True},
    "docstatus": {"fieldname": "docstatus", "label": "DocStatus",
                  "fieldtype": "Int", "is_system": True},
    "is_archived": {"fieldname": "is_archived", "label": "Is Archived",
                    "fieldtype": "Check", "is_system": True},
}

# Parent-linkage system fields present only on child DocTypes (section 14).
CHILD_SYSTEM_FIELD_DEFS: dict[str, dict[str, Any]] = {
    "parent_id": {"fieldname": "parent_id", "label": "Parent ID",
                  "fieldtype": "Data", "is_system": True, "nullable": False,
                  "indexed": True},
    "parent_doctype": {"fieldname": "parent_doctype", "label": "Parent DocType",
                       "fieldtype": "Data", "is_system": True, "nullable": False},
    "parent_field": {"fieldname": "parent_field", "label": "Parent Field",
                      "fieldtype": "Data", "is_system": True, "nullable": False,
                      "indexed": True},
    "idx": {"fieldname": "idx", "label": "Idx", "fieldtype": "Int",
            "is_system": True, "nullable": False},
}

# All system field defs, for lookup.
SYSTEM_FIELD_DEFS: dict[str, dict[str, Any]] = {
    **COMMON_SYSTEM_FIELD_DEFS,
    **CHILD_SYSTEM_FIELD_DEFS,
}

CHILD_SYSTEM_FIELDNAMES = frozenset(CHILD_SYSTEM_FIELD_DEFS)

ALLOWED_PROPERTY_OVERRIDES = frozenset({
    "label",
    "description",
    "hidden",
    "in_list_view",
    "default",
    "component",
    "placeholder",
    "help_text",
    "width",
    "columns",
    "presentation_options",
    "read_only",
})


class MetadataOverlayError(ValueError):
    """Raised when site overlay rows are ambiguous or unsafe."""


class MetadataLayoutError(ValueError):
    """Raised when flat layout markers cannot form one valid layout tree."""


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, set):
        return frozenset(_freeze(item) for item in value)
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, dict) or isinstance(value, MappingProxyType):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_thaw(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted(_thaw(item) for item in value)
    return value


@dataclass(frozen=True)
class CompiledField:
    """Normalized field contract (section 10, 19).

    `creates_column` is False for layout fields AND child-table (Table)
    relationships: those represent relationships, not physical columns in
    the parent table (audit finding R1-3).
    """

    fieldname: str
    label: str
    fieldtype: str
    idx: int
    required: bool = False
    nullable: bool = True
    unique: bool = False
    indexed: bool = False
    default: Any = None
    length: int | None = None
    precision: int | None = None
    scale: int | None = None
    read_only: bool = False
    immutable: bool = False
    hidden: bool = False
    sensitive: bool = False
    searchable: bool = False
    sortable: bool = False
    filterable: bool = False
    in_list_view: bool = False
    options: str | None = None
    relation_target: str | None = None
    dynamic_link_source: str | None = None
    child_doctype: str | None = None
    depends_on: CompiledCondition | None = None
    visible_when: CompiledCondition | None = None
    required_when: CompiledCondition | None = None
    read_only_when: CompiledCondition | None = None
    permission_level: str = "read"
    masking_policy: str | None = None
    component: str | None = None
    form_component: str | None = None
    grid_component: str | None = None
    readonly_component: str | None = None
    placeholder: str | None = None
    help_text: str | None = None
    description: str | None = None
    width: str | None = None
    columns: int | None = None
    presentation_options: Any = None
    is_system: bool = False
    fetch_from: str | None = None
    fetch_if_empty: bool = False
    mandatory_depends_on: str | None = None
    read_only_depends_on: str | None = None
    ignore_user_permissions: bool = False
    allow_on_submit: bool = False
    translatable: bool = False
    set_only_once: bool = False
    no_copy: bool = False
    print_hide: bool = False
    report_hide: bool = False
    in_standard_filter: bool = False
    in_global_search: bool = False
    bold: bool = False
    allow_in_quick_entry: bool = False
    allow_bulk_edit: bool = False
    link_filters: str | None = None
    db_type: str | None = None
    category: str = ""
    storage_kind: str = "column"  # column | child_table | layout
    is_relation: bool = False
    is_child_table: bool = False
    creates_column: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "default", _freeze(self.default))
        object.__setattr__(
            self, "presentation_options", _freeze(self.presentation_options)
        )

    @property
    def is_layout(self) -> bool:
        return self.category == "layout"

    def to_dict(self) -> dict[str, Any]:
        """Full normalized dict (used for effective metadata hash)."""
        return {
            "fieldname": self.fieldname,
            "label": self.label,
            "fieldtype": self.fieldtype,
            "idx": self.idx,
            "required": self.required,
            "nullable": self.nullable,
            "unique": self.unique,
            "indexed": self.indexed,
            "default": _thaw(self.default),
            "length": self.length,
            "precision": self.precision,
            "scale": self.scale,
            "read_only": self.read_only,
            "immutable": self.immutable,
            "hidden": self.hidden,
            "sensitive": self.sensitive,
            "searchable": self.searchable,
            "sortable": self.sortable,
            "filterable": self.filterable,
            "in_list_view": self.in_list_view,
            "options": self.options,
            "relation_target": self.relation_target,
            "dynamic_link_source": self.dynamic_link_source,
            "child_doctype": self.child_doctype,
            "depends_on": self._condition_dict(self.depends_on),
            "visible_when": self._condition_dict(self.visible_when),
            "required_when": self._condition_dict(self.required_when),
            "read_only_when": self._condition_dict(self.read_only_when),
            "permission_level": self.permission_level,
            "masking_policy": self.masking_policy,
            "component": self.component,
            "form_component": self.form_component,
            "grid_component": self.grid_component,
            "readonly_component": self.readonly_component,
            "placeholder": self.placeholder,
            "help_text": self.help_text,
            "description": self.description,
            "width": self.width,
            "columns": self.columns,
            "presentation_options": _thaw(self.presentation_options),
            "fetch_from": self.fetch_from,
            "fetch_if_empty": self.fetch_if_empty,
            "mandatory_depends_on": self.mandatory_depends_on,
            "read_only_depends_on": self.read_only_depends_on,
            "ignore_user_permissions": self.ignore_user_permissions,
            "allow_on_submit": self.allow_on_submit,
            "translatable": self.translatable,
            "set_only_once": self.set_only_once,
            "no_copy": self.no_copy,
            "print_hide": self.print_hide,
            "report_hide": self.report_hide,
            "in_standard_filter": self.in_standard_filter,
            "in_global_search": self.in_global_search,
            "bold": self.bold,
            "allow_in_quick_entry": self.allow_in_quick_entry,
            "allow_bulk_edit": self.allow_bulk_edit,
            "link_filters": self.link_filters,
            "is_system": self.is_system,
            "storage_kind": self.storage_kind,
            "is_relation": self.is_relation,
            "is_child_table": self.is_child_table,
            "creates_column": self.creates_column,
            "db_type": self.db_type,
            "category": self.category,
        }

    def schema_dict(self) -> dict[str, Any]:
        """Properties that affect the physical schema (schema_hash)."""
        return {
            "fieldname": self.fieldname,
            "fieldtype": self.fieldtype,
            "required": self.required,
            "nullable": self.nullable,
            "unique": self.unique,
            "indexed": self.indexed,
            "length": self.length,
            "precision": self.precision,
            "scale": self.scale,
            "default": _thaw(self.default),
            "creates_column": self.creates_column,
            "storage_kind": self.storage_kind,
            "db_type": self.db_type,
            "child_doctype": self.child_doctype,
        }

    def ui_dict(self) -> dict[str, Any]:
        return {
            "fieldname": self.fieldname,
            "label": self.label,
            "fieldtype": self.fieldtype,
            "idx": self.idx,
            "hidden": self.hidden,
            "in_list_view": self.in_list_view,
            "options": self.options,
            "depends_on": self._condition_dict(self.depends_on),
            "visible_when": self._condition_dict(self.visible_when),
            "required_when": self._condition_dict(self.required_when),
            "read_only_when": self._condition_dict(self.read_only_when),
            "component": self.component,
            "form_component": self.form_component,
            "grid_component": self.grid_component,
            "readonly_component": self.readonly_component,
            "placeholder": self.placeholder,
            "help_text": self.help_text,
            "description": self.description,
            "width": self.width,
            "columns": self.columns,
            "presentation_options": _thaw(self.presentation_options),
            "fetch_from": self.fetch_from,
            "fetch_if_empty": self.fetch_if_empty,
            "mandatory_depends_on": self.mandatory_depends_on,
            "read_only_depends_on": self.read_only_depends_on,
            "ignore_user_permissions": self.ignore_user_permissions,
            "allow_on_submit": self.allow_on_submit,
            "translatable": self.translatable,
            "set_only_once": self.set_only_once,
            "no_copy": self.no_copy,
            "print_hide": self.print_hide,
            "report_hide": self.report_hide,
            "in_standard_filter": self.in_standard_filter,
            "in_global_search": self.in_global_search,
            "bold": self.bold,
            "allow_in_quick_entry": self.allow_in_quick_entry,
            "allow_bulk_edit": self.allow_bulk_edit,
            "link_filters": self.link_filters,
            "storage_kind": self.storage_kind,
        }

    @staticmethod
    def _condition_dict(condition: CompiledCondition | None) -> dict[str, Any] | None:
        return condition.to_dict() if condition is not None else None

    def permission_dict(self) -> dict[str, Any]:
        return {
            "fieldname": self.fieldname,
            "read_only": self.read_only,
            "immutable": self.immutable,
            "sensitive": self.sensitive,
            "permission_level": self.permission_level,
            "masking_policy": self.masking_policy,
        }


@dataclass(frozen=True)
class Field:
    fieldname: str
    label: str
    form_component: str
    grid_component: str | None
    readonly_component: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": "Field", "fieldname": self.fieldname,
            "label": self.label, "form_component": self.form_component,
            "grid_component": self.grid_component,
            "readonly_component": self.readonly_component,
        }


@dataclass(frozen=True)
class ChildGrid:
    fieldname: str
    label: str
    child_doctype: str
    selection_only: bool
    form_component: str
    grid_component: str | None
    readonly_component: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": "ChildGrid", "fieldname": self.fieldname,
            "label": self.label, "child_doctype": self.child_doctype,
            "selection_only": self.selection_only,
            "form_component": self.form_component,
            "grid_component": self.grid_component,
            "readonly_component": self.readonly_component,
        }


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    children: tuple[Field | ChildGrid, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "Column", "key": self.key, "label": self.label,
                "children": [child.to_dict() for child in self.children]}


@dataclass(frozen=True)
class Section:
    key: str
    label: str
    columns: tuple[Column, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "Section", "key": self.key, "label": self.label,
                "columns": [column.to_dict() for column in self.columns]}


@dataclass(frozen=True)
class Tab:
    key: str
    label: str
    sections: tuple[Section, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "Tab", "key": self.key, "label": self.label,
                "sections": [section.to_dict() for section in self.sections]}


@dataclass(frozen=True)
class FormLayout:
    tabs: tuple[Tab, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "FormLayout",
                "tabs": [tab.to_dict() for tab in self.tabs]}


@dataclass(frozen=True)
class CompiledMetaBundle:
    """Immutable normalized output consumed by runtime systems (section 19)."""

    doctype: str
    label: str
    application: str
    module: str | None
    kind: str
    storage_mode: str
    table_name: str | None
    is_child: bool
    is_single: bool
    is_tree: bool
    fields: tuple[CompiledField, ...] = dc_field(default_factory=tuple)
    layout: FormLayout = dc_field(default_factory=lambda: FormLayout(()))
    permissions: tuple[MappingProxyType, ...] = dc_field(default_factory=tuple)
    actions: tuple[MappingProxyType, ...] = dc_field(default_factory=tuple)
    links: tuple[MappingProxyType, ...] = dc_field(default_factory=tuple)
    states: tuple[MappingProxyType, ...] = dc_field(default_factory=tuple)
    views: tuple[MappingProxyType, ...] = dc_field(default_factory=tuple)
    indexes: tuple[MappingProxyType, ...] = dc_field(default_factory=tuple)
    constraints: tuple[MappingProxyType, ...] = dc_field(default_factory=tuple)
    metadata_hash: str = ""
    effective_metadata_hash: str = ""
    schema_hash: str = ""
    ui_hash: str = ""
    permission_hash: str = ""
    customization_version: int = 0
    schema_version: int = 1
    metadata_version: int = 1
    doctype_flags: dict[str, Any] = dc_field(default_factory=dict)
    doctype_properties: dict[str, Any] = dc_field(default_factory=dict)
    diagnostics: tuple[str, ...] = dc_field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "fields", tuple(self.fields))
        object.__setattr__(self, "doctype_flags", _freeze(self.doctype_flags))
        object.__setattr__(self, "doctype_properties", _freeze(self.doctype_properties))
        for collection in (
            "permissions", "actions", "links", "states", "views", "indexes",
            "constraints",
        ):
            object.__setattr__(self, collection, tuple(
                _freeze(dict(item)) for item in getattr(self, collection)
            ))
        object.__setattr__(self, "diagnostics", tuple(self.diagnostics))

    @property
    def field_map(self) -> MappingProxyType:
        return MappingProxyType({f.fieldname: f for f in self.fields})

    @property
    def field_type_map(self) -> MappingProxyType:
        return MappingProxyType({f.fieldname: f.fieldtype for f in self.fields})

    @property
    def storage_schema(self) -> MappingProxyType:
        columns = tuple(
            MappingProxyType(f.schema_dict()) for f in self.fields if f.creates_column
        )
        return MappingProxyType({
            "storage_mode": self.storage_mode,
            "table_name": self.table_name,
            "columns": columns,
        })

    @property
    def readable_fields(self) -> tuple[str, ...]:
        return tuple(
            f.fieldname for f in self.fields
            if not f.is_layout and not f.sensitive
        )

    @property
    def writable_fields(self) -> tuple[str, ...]:
        return tuple(
            f.fieldname for f in self.fields
            if not f.is_layout and not f.read_only and not f.immutable
        )

    def db_columns(self) -> list[CompiledField]:
        """Fields that create physical columns.

        Layout fields AND child-table (Table) relationships are excluded
        (audit finding R1-3).
        """
        return [f for f in self.fields if f.creates_column]

    def relations(self) -> list[CompiledField]:
        return [f for f in self.fields if f.is_relation]

    def hash(self) -> str:
        return self.effective_metadata_hash


def _hash(obj: Any) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, default=str).encode()
    ).hexdigest()


def compile_doctype(
    doctype: dict,
    *,
    fields: list[dict] | None = None,
    registry: FieldTypeRegistry | None = None,
    custom_fields: list[dict] | None = None,
    property_overrides: list[dict] | None = None,
    customization_version: int = 0,
    include_system_fields: bool = True,
) -> CompiledMetaBundle:
    """Merge canonical fields + overlays into a CompiledMetaBundle."""
    registry = registry or FieldTypeRegistry.instance()
    fields = fields if fields is not None else doctype.get("fields", [])
    custom_fields = custom_fields or []
    property_overrides = property_overrides or []

    compiled: list[CompiledField] = []
    used_fieldnames: set[str] = set()

    for definition in fields:
        _append_compiled(compiled, used_fieldnames, definition, registry,
                         is_system=False)

    active_custom_fields = [
        definition for definition in custom_fields
        if definition.get("enabled", True) is not False
    ]
    custom_names: set[str] = set()
    for definition in active_custom_fields:
        fieldname = definition["fieldname"]
        if fieldname in used_fieldnames or fieldname in custom_names:
            raise MetadataOverlayError(
                f"duplicate Custom Field overlay: {fieldname!r}"
            )
        custom_names.add(fieldname)

    for definition in sorted(
        active_custom_fields,
        key=lambda item: (int(item.get("idx", 0)), item["fieldname"]),
    ):
        _append_compiled(compiled, used_fieldnames, definition, registry,
                         is_system=False)
    compiled = _position_custom_fields(compiled, active_custom_fields)

    # Property Override: allow label/read_only/hidden/in_list_view changes
    # without touching standard metadata (section 17).
    overrides_by_field: dict[str, dict] = {}
    seen_overrides: set[tuple[str, str]] = set()
    for override in property_overrides:
        if override.get("enabled", True) is False:
            continue
        fieldname = override["fieldname"]
        properties = {
            key: value for key, value in override.items()
            if key in ALLOWED_PROPERTY_OVERRIDES
        }
        unsupported = set(override) - ALLOWED_PROPERTY_OVERRIDES - {
            "id", "name", "target_doctype", "fieldname", "enabled",
            "customization_version", "owner", "created_at", "modified_at",
        }
        if unsupported:
            names = ", ".join(sorted(unsupported))
            raise MetadataOverlayError(
                f"unsupported Property Override properties: {names}"
            )
        if fieldname not in used_fieldnames:
            raise MetadataOverlayError(
                f"Property Override targets unknown field: {fieldname!r}"
            )
        target = overrides_by_field.setdefault(fieldname, {})
        for property_name, value in properties.items():
            identity = (fieldname, property_name)
            if identity in seen_overrides:
                raise MetadataOverlayError(
                    "duplicate Property Override overlay: "
                    f"{fieldname!r}.{property_name}"
                )
            seen_overrides.add(identity)
            target[property_name] = value
    for index, compiled_field in enumerate(compiled):
        override = overrides_by_field.get(compiled_field.fieldname)
        if not override:
            continue
        if "label" in override:
            compiled_field = replace(compiled_field, label=override["label"])
        if "read_only" in override:
            compiled_field = replace(
                compiled_field, read_only=bool(override["read_only"])
            )
        if "hidden" in override:
            compiled_field = replace(compiled_field, hidden=bool(override["hidden"]))
        if "in_list_view" in override:
            compiled_field = replace(
                compiled_field, in_list_view=bool(override["in_list_view"])
            )
        for property_name in (
            "description", "default", "component", "placeholder",
            "help_text", "width", "columns", "presentation_options",
        ):
            if property_name in override:
                compiled_field = replace(
                    compiled_field, **{property_name: override[property_name]}
                )
        if "component" in override:
            compiled_field = replace(
                compiled_field, form_component=override["component"]
            )
        compiled[index] = compiled_field

    # System-field injection (audit finding R1-2):
    #   normal document  -> common system fields only
    #   child document   -> common system fields + parent linkage fields
    if include_system_fields:
        is_child = bool(doctype.get("is_child", False))
        for fieldname, definition in COMMON_SYSTEM_FIELD_DEFS.items():
            if fieldname in used_fieldnames:
                continue
            _append_compiled(compiled, used_fieldnames, definition, registry,
                             is_system=True)
        if is_child:
            for fieldname, definition in CHILD_SYSTEM_FIELD_DEFS.items():
                if fieldname in used_fieldnames:
                    continue
                _append_compiled(compiled, used_fieldnames, definition,
                                 registry, is_system=True)

    _validate_relational_config(compiled)
    compiled = _compile_conditions(compiled)
    layout = _build_layout(compiled)
    table_name = doctype.get("table_name")
    aggregate_names = (
        "permissions", "actions", "links", "states", "views", "indexes",
        "constraints",
    )
    aggregates = {
        name: tuple(doctype.get(name, ())) for name in aggregate_names
    }
    doctype_properties = {
        key: value for key, value in doctype.items()
        if key not in {"fields", *aggregate_names}
    }

    effective_payload = {
        "doctype": doctype.get("name"),
        "label": doctype.get("label"),
        "application": doctype.get("application"),
        "module": doctype.get("module"),
        "kind": doctype.get("kind"),
        "storage_mode": doctype.get("storage_mode", "table"),
        "table_name": table_name,
        "fields": [f.to_dict() for f in compiled],
        "layout": layout.to_dict(),
        "doctype_flags": {
            "track_changes": bool(doctype.get("track_changes", False)),
            "audit_mode": doctype.get("audit_mode", "disabled"),
            "api_exposure": doctype.get("api_exposure", "private"),
            "allow_guest_read": bool(doctype.get("allow_guest_read", False)),
            "allow_guest_create": bool(doctype.get("allow_guest_create", False)),
        },
        **{name: list(rows) for name, rows in aggregates.items()},
        "default_view": doctype.get("default_view"),
        "title_field": doctype.get("title_field"),
        "image_field": doctype.get("image_field"),
        "customization_version": customization_version,
        "schema_version": doctype.get("schema_version", 1),
        "metadata_version": doctype.get("metadata_version", 1),
    }
    schema_payload = {
        "doctype": doctype.get("name"),
        "storage_mode": doctype.get("storage_mode", "table"),
        "table_name": table_name,
        "fields": [f.schema_dict() for f in compiled if f.creates_column],
    }
    ui_payload = {
        "doctype": doctype.get("name"),
        "label": doctype.get("label"),
        "fields": [f.ui_dict() for f in compiled],
        "layout": layout.to_dict(),
        "actions": list(aggregates["actions"]),
        "links": list(aggregates["links"]),
        "states": list(aggregates["states"]),
        "views": list(aggregates["views"]),
        "default_view": doctype.get("default_view"),
        "title_field": doctype.get("title_field"),
        "image_field": doctype.get("image_field"),
    }
    permission_payload = {
        "doctype": doctype.get("name"),
        "fields": [f.permission_dict() for f in compiled],
        "permissions": list(aggregates["permissions"]),
        "api_exposure": doctype.get("api_exposure", "private"),
        "allow_guest_read": bool(doctype.get("allow_guest_read", False)),
        "allow_guest_create": bool(doctype.get("allow_guest_create", False)),
    }

    bundle = CompiledMetaBundle(
        doctype=doctype.get("name"),
        label=doctype.get("label", doctype.get("name")),
        application=doctype.get("application", ""),
        module=doctype.get("module"),
        kind=doctype.get("kind", "master"),
        storage_mode=doctype.get("storage_mode", "table"),
        table_name=table_name,
        is_child=bool(doctype.get("is_child", False)),
        is_single=bool(doctype.get("is_single", False)),
        is_tree=bool(doctype.get("is_tree", False)),
        fields=tuple(compiled),
        layout=layout,
        permissions=aggregates["permissions"],
        actions=aggregates["actions"],
        links=aggregates["links"],
        states=aggregates["states"],
        views=aggregates["views"],
        indexes=aggregates["indexes"],
        constraints=aggregates["constraints"],
        metadata_hash=_hash(effective_payload),
        effective_metadata_hash=_hash(effective_payload),
        schema_hash=_hash(schema_payload),
        ui_hash=_hash(ui_payload),
        permission_hash=_hash(permission_payload),
        customization_version=customization_version,
        schema_version=int(doctype.get("schema_version", 1)),
        metadata_version=int(doctype.get("metadata_version", 1)),
        doctype_flags={
            "track_changes": bool(doctype.get("track_changes", False)),
            "audit_mode": doctype.get("audit_mode", "disabled"),
            "api_exposure": doctype.get("api_exposure", "private"),
            "allow_guest_read": bool(doctype.get("allow_guest_read", False)),
        },
        doctype_properties=doctype_properties,
        diagnostics=(),
    )
    return bundle


def _position_custom_fields(
    compiled: list[CompiledField],
    custom_fields: list[dict],
) -> list[CompiledField]:
    """Place custom fields after anchors with stable sibling ordering."""
    if not custom_fields:
        return compiled
    custom_names = {definition["fieldname"] for definition in custom_fields}
    standard = [field for field in compiled if field.fieldname not in custom_names]
    compiled_by_name = {field.fieldname: field for field in compiled}
    children: dict[str, list[dict]] = {}
    trailing: list[dict] = []

    def sort_key(definition: dict) -> tuple[int, str]:
        return (int(definition.get("idx", 0)), definition["fieldname"])

    for definition in custom_fields:
        anchor = definition.get("insert_after")
        if not anchor:
            trailing.append(definition)
            continue
        if anchor not in compiled_by_name:
            raise MetadataOverlayError(
                f"Custom Field {definition['fieldname']!r} has unknown "
                f"insert_after anchor {anchor!r}"
            )
        children.setdefault(anchor, []).append(definition)

    ordered: list[CompiledField] = []
    visiting: set[str] = set()
    emitted: set[str] = set()

    def emit_children(anchor: str) -> None:
        if anchor in visiting:
            raise MetadataOverlayError("cyclic Custom Field insert_after ordering")
        visiting.add(anchor)
        for definition in sorted(children.get(anchor, []), key=sort_key):
            fieldname = definition["fieldname"]
            if fieldname in emitted:
                continue
            emitted.add(fieldname)
            ordered.append(compiled_by_name[fieldname])
            emit_children(fieldname)
        visiting.remove(anchor)

    for standard_field in standard:
        ordered.append(standard_field)
        emit_children(standard_field.fieldname)
    for definition in sorted(trailing, key=sort_key):
        fieldname = definition["fieldname"]
        if fieldname not in emitted:
            emitted.add(fieldname)
            ordered.append(compiled_by_name[fieldname])
            emit_children(fieldname)
    if len(emitted) != len(custom_fields):
        raise MetadataOverlayError("cyclic Custom Field insert_after ordering")

    return ordered


def _append_compiled(
    compiled: list[CompiledField],
    used: set[str],
    definition: dict,
    registry: FieldTypeRegistry,
    *,
    is_system: bool,
) -> None:
    definition = dict(definition)
    fieldname = definition["fieldname"]
    if fieldname in used:
        return
    fieldtype = definition["fieldtype"]
    if fieldtype in ("Table", "Table MultiSelect"):
        definition["child_doctype"] = (
            definition.get("child_doctype") or definition.get("options")
        )
        definition["options"] = None
    elif fieldtype == "Dynamic Link":
        definition["dynamic_link_source"] = (
            definition.get("dynamic_link_source") or definition.get("options")
        )
    ft = registry.get(fieldtype)
    registry.validate_field_config(definition)
    category = ft.category
    is_child_table = ft.is_child_table
    is_relation = ft.is_relation
    storage_kind = ft.default_storage_kind
    creates_column = ft.creates_column

    # sensitive: a field type's sensitive_default applies unless the
    # definition explicitly sets it (audit finding R1-4).
    sensitive = definition.get("sensitive")
    if sensitive is None:
        sensitive = ft.sensitive_default
    sensitive = ft.sensitive_default or bool(sensitive)

    is_required = bool(definition.get("required", False))
    raw_nullable = definition.get("nullable")
    if fieldname in ("id", "name"):
        nullable = False
        unique = True
        indexed = True
    else:
        # `None` from DB/JSON must default to `not is_required`, never bool(None) -> False!
        nullable = (not is_required) if raw_nullable is None else bool(raw_nullable)
        unique = bool(definition.get("unique", False))
        indexed = bool(definition.get("indexed", False))

    compiled.append(
        CompiledField(
            fieldname=fieldname,
            label=definition.get("label", fieldname),
            fieldtype=fieldtype,
            idx=int(definition.get("idx", 0)),
            required=is_required,
            nullable=nullable,
            unique=unique,
            indexed=indexed,
            default=definition.get("default"),
            length=definition.get("length"),
            precision=definition.get("precision"),
            scale=definition.get("scale"),
            read_only=bool(definition.get("read_only", False)),
            immutable=bool(definition.get("immutable", False)),
            hidden=bool(definition.get("hidden", False)),
            sensitive=sensitive,
            searchable=bool(definition.get("searchable", False)),
            sortable=bool(definition.get("sortable", False)),
            filterable=bool(definition.get("filterable", False)),
            in_list_view=bool(definition.get("in_list_view", False)),
            options=definition.get("options"),
            relation_target=definition.get("relation_target"),
            dynamic_link_source=definition.get("dynamic_link_source"),
            child_doctype=definition.get("child_doctype"),
            depends_on=definition.get("depends_on"),  # type: ignore[arg-type]
            visible_when=definition.get("visible_when"),  # type: ignore[arg-type]
            required_when=definition.get("required_when"),  # type: ignore[arg-type]
            read_only_when=definition.get("read_only_when"),  # type: ignore[arg-type]
            permission_level=definition.get("permission_level", "read"),
            masking_policy=definition.get("masking_policy"),
            component=definition.get("component"),
            form_component=definition.get("component") or ft.form_component,
            grid_component=ft.grid_component,
            readonly_component=ft.readonly_component,
            placeholder=definition.get("placeholder"),
            help_text=definition.get("help_text"),
            description=definition.get("description"),
            width=definition.get("width"),
            columns=definition.get("columns"),
            presentation_options=definition.get("presentation_options"),
            fetch_from=definition.get("fetch_from"),
            fetch_if_empty=bool(definition.get("fetch_if_empty", False)),
            mandatory_depends_on=definition.get("mandatory_depends_on"),
            read_only_depends_on=definition.get("read_only_depends_on"),
            ignore_user_permissions=bool(definition.get("ignore_user_permissions", False)),
            allow_on_submit=bool(definition.get("allow_on_submit", False)),
            translatable=bool(definition.get("translatable", False)),
            set_only_once=bool(definition.get("set_only_once", False)),
            no_copy=bool(definition.get("no_copy", False)),
            print_hide=bool(definition.get("print_hide", False)),
            report_hide=bool(definition.get("report_hide", False)),
            in_standard_filter=bool(definition.get("in_standard_filter", False)),
            in_global_search=bool(definition.get("in_global_search", False)),
            bold=bool(definition.get("bold", False)),
            allow_in_quick_entry=bool(definition.get("allow_in_quick_entry", False)),
            allow_bulk_edit=bool(definition.get("allow_bulk_edit", False)),
            link_filters=definition.get("link_filters"),
            is_system=is_system,
            db_type=registry.resolve_db_type(
                fieldtype,
                precision=definition.get("precision"),
                scale=definition.get("scale"),
            ),
            category=category,
            storage_kind=storage_kind,
            is_relation=is_relation,
            is_child_table=is_child_table,
            creates_column=creates_column,
        )
    )
    used.add(fieldname)


def _validate_relational_config(fields: list[CompiledField]) -> None:
    field_map = {field.fieldname: field for field in fields}
    for compiled_field in fields:
        if compiled_field.fieldtype == "Dynamic Link":
            source = compiled_field.dynamic_link_source
            if not source or source not in field_map:
                raise FieldTypeError(
                    f"field {compiled_field.fieldname!r} (Dynamic Link) has "
                    f"unknown source field {source!r}"
                )
            if field_map[source].is_layout or field_map[source].is_child_table:
                raise FieldTypeError(
                    f"field {compiled_field.fieldname!r} (Dynamic Link) source "
                    f"{source!r} must be a scalar field"
                )
        if compiled_field.fieldtype in ("Table", "Table MultiSelect") and not (
            compiled_field.child_doctype
        ):
            raise FieldTypeError(
                f"field {compiled_field.fieldname!r} "
                f"({compiled_field.fieldtype}) requires 'child_doctype'"
            )


def _compile_conditions(fields: list[CompiledField]) -> list[CompiledField]:
    fieldnames = {field.fieldname for field in fields}
    result = []
    for field in fields:
        changes: dict[str, CompiledCondition | None] = {}
        for property_name in (
            "depends_on", "visible_when", "required_when", "read_only_when"
        ):
            source = getattr(field, property_name)
            if source is None:
                changes[property_name] = None
                continue
            try:
                condition = compile_condition(source)  # type: ignore[arg-type]
            except ConditionSyntaxError as exc:
                raise FieldTypeError(
                    f"field {field.fieldname!r} has invalid {property_name}: {exc}"
                ) from exc
            unknown = condition.dependencies - fieldnames
            if unknown:
                raise FieldTypeError(
                    f"field {field.fieldname!r} {property_name} references unknown fields: "
                    f"{sorted(unknown)}"
                )
            changes[property_name] = condition
        result.append(replace(field, **changes))
    return result


def _build_layout(fields: list[CompiledField]) -> FormLayout:
    tabs: list[dict[str, Any]] = []
    current_tab: dict[str, Any] | None = None
    current_section: dict[str, Any] | None = None
    current_column: dict[str, Any] | None = None

    def add_tab(key: str, label: str) -> None:
        nonlocal current_tab, current_section, current_column
        current_tab = {"key": key, "label": label, "sections": []}
        tabs.append(current_tab)
        current_section = None
        current_column = None

    def add_section(key: str, label: str) -> None:
        nonlocal current_section, current_column
        if current_tab is None:
            add_tab("main", "Main")
        current_section = {"key": key, "label": label, "columns": []}
        current_tab["sections"].append(current_section)
        current_column = None

    def add_column(key: str, label: str) -> None:
        nonlocal current_column
        if current_section is None:
            raise MetadataLayoutError(
                f"Column Break {key!r} requires a preceding section"
            )
        current_column = {"key": key, "label": label, "children": []}
        current_section["columns"].append(current_column)

    def ensure_leaf_parent() -> None:
        if current_tab is None:
            add_tab("main", "Main")
        if current_section is None:
            add_section(f"{current_tab['key']}_main", current_tab["label"])
        if current_column is None:
            add_column(f"{current_section['key']}_main", "Main")

    for compiled_field in fields:
        if compiled_field.fieldtype == "Tab Break":
            add_tab(compiled_field.fieldname, compiled_field.label)
            continue
        if compiled_field.fieldtype == "Section Break":
            add_section(compiled_field.fieldname, compiled_field.label)
            continue
        if compiled_field.fieldtype == "Column Break":
            add_column(compiled_field.fieldname, compiled_field.label)
            continue
        ensure_leaf_parent()
        if compiled_field.is_child_table:
            leaf: Field | ChildGrid = ChildGrid(
                fieldname=compiled_field.fieldname,
                label=compiled_field.label,
                child_doctype=compiled_field.child_doctype or "",
                selection_only=compiled_field.fieldtype == "Table MultiSelect",
                form_component=compiled_field.form_component or "ChildTable",
                grid_component=compiled_field.grid_component,
                readonly_component=(
                    compiled_field.readonly_component or "ChildTableDisplay"
                ),
            )
        else:
            leaf = Field(
                fieldname=compiled_field.fieldname,
                label=compiled_field.label,
                form_component=compiled_field.form_component or "FieldInput",
                grid_component=compiled_field.grid_component,
                readonly_component=(
                    compiled_field.readonly_component or "FieldInput"
                ),
            )
        current_column["children"].append(leaf)

    frozen_tabs = []
    for tab in tabs:
        sections = []
        for section in tab["sections"]:
            columns = tuple(
                Column(column["key"], column["label"], tuple(column["children"]))
                for column in section["columns"]
            )
            sections.append(Section(section["key"], section["label"], columns))
        frozen_tabs.append(Tab(tab["key"], tab["label"], tuple(sections)))
    return FormLayout(tuple(frozen_tabs))
