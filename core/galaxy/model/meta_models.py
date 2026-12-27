"""Pydantic validation models for metadata authoring (Frappe-informed).

Philosophy (reference 04, 09, 19):
- Field names follow Frappe's reserved-name model: framework/system fields are
  reserved and cannot be declared by apps, while the business identity field
  ('name') is app-declarable.
- Field names and identifiers are validated against a strict regex plus a
  reserved-name set, mirroring Frappe's `default_fields` / `DEFAULT_FIELDS`.
- Validation is a contract boundary: Studio draft save rejects invalid
  definitions before the compiler runs. Runtime never re-parses these models;
  they are the authoring projection only.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from galaxy.core.loader import (
    ALWAYS_RESERVED,
    RESERVED_FIELDNAMES,
    SYSTEM_FIELDS,
)

# Same regex as core/loader: [a-zA-Z_][a-zA-Z0-9_]*
_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")

# Storage modes (matches compiler).  Layout fields never create columns.
STORAGE_MODES = frozenset({"table", "single", "virtual", "external"})
KINDS = frozenset({
    "master", "transaction", "configuration", "child", "event", "system",
    "external", "virtual",
})
VALID_FIELDTYPES = frozenset({
    "Data", "Small Text", "Long Text", "Text", "Markdown", "Code", "Email",
    "Phone", "URL", "Color", "Int", "BigInt", "Float", "Decimal", "Currency",
    "Percent", "Rating", "Duration", "Check", "Date", "Time", "Datetime",
    "Select", "Multi Select", "Link", "Dynamic Link", "Table",
    "Table MultiSelect", "JSON", "Attach", "Attach Image", "Secret",
    "Tab Break", "Section Break", "Column Break", "Heading", "HTML", "Button",
    "Fold", "Spacer", "Image Display",
})
LAYOUT_FIELDTYPES = frozenset({
    "Tab Break", "Section Break", "Column Break", "Heading", "HTML", "Button",
    "Fold", "Spacer", "Image Display",
})
TABLE_FIELDTYPES = frozenset({"Table", "Table MultiSelect"})

# NOTE: SQL keywords are intentionally NOT reserved as fieldnames.  Galaxy
# quotes every identifier through psycopg `sql.Identifier` in DDL and queries
# (06-DATABASE-QUERY-TENANCY), so fieldnames such as 'description', 'type' or
# 'value' are valid.  Frappe similarly only reserves framework system fields,
# not SQL keywords.


class ValidationIssue(BaseModel):
    """A single field-addressable validation issue."""

    path: str = Field(default="")
    message: str


class DocTypeDraft(BaseModel):
    """Validated DocType authoring payload.

    Mirrors Frappe's DocType record shape while keeping Galaxy's richer
    property set.  `name` is the business identity (app-declarable); all other
    system fields are reserved.
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    name: str
    label: str | None = None
    application: str | None = None
    module: str | None = None
    namespace: str | None = None
    kind: str = "master"
    semantic_type: str | None = None
    storage_mode: str = "table"
    table_name: str | None = None
    is_child: bool = False
    is_single: bool = False
    is_tree: bool = False
    fields: list[dict[str, Any]] = Field(default_factory=list)
    permissions: list[dict[str, Any]] = Field(default_factory=list)
    actions: list[dict[str, Any]] = Field(default_factory=list)
    links: list[dict[str, Any]] = Field(default_factory=list)
    states: list[dict[str, Any]] = Field(default_factory=list)
    views: list[dict[str, Any]] = Field(default_factory=list)
    indexes: list[dict[str, Any]] = Field(default_factory=list)
    constraints: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _validate_doctype_name(cls, value: str) -> str:
        if not value or not _IDENT_RE.match(value.replace(" ", "")):
            raise ValueError("doctype name must be alphanumeric/underscore/spaces")
        if len(value) > 140:
            raise ValueError("doctype name must be at most 140 characters")
        return value

    @field_validator("storage_mode")
    @classmethod
    def _validate_storage_mode(cls, value: str) -> str:
        if value not in STORAGE_MODES:
            raise ValueError(f"invalid storage_mode {value!r}")
        return value

    @field_validator("kind")
    @classmethod
    def _validate_kind(cls, value: str) -> str:
        if value not in KINDS:
            raise ValueError(f"invalid kind {value!r}")
        return value

    @field_validator("table_name")
    @classmethod
    def _validate_table_name(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if len(value) > 63:
            raise ValueError("table_name must be at most 63 characters")
        if not re.match(r"^[a-zA-Z_][a-zA-Z0-9_ ]*$", value):
            raise ValueError("invalid table_name")
        return value

    @field_validator("fields")
    @classmethod
    def _validate_fields(cls, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[str] = set()
        for index, row in enumerate(rows):
            row.setdefault("idx", index)
            _validate_docfield_row(row, index)
            fieldname = str(row.get("fieldname") or "").lower()
            if fieldname in seen:
                raise ValueError(f"duplicate fieldname {row.get('fieldname')!r} at index {index}")
            seen.add(fieldname)
        return rows

    @model_validator(mode="after")
    def _validate_cross_field(self) -> DocTypeDraft:
        fieldnames = {f.get("fieldname") for f in self.fields}
        if self.is_child:
            for f in self.fields:
                fn = str(f.get("fieldname") or "").lower()
                if fn in RESERVED_FIELDNAMES:
                    raise ValueError(f"field {f.get('fieldname')!r} collides with a reserved child system field")
        for key in ("title_field", "image_field", "default_sort_field"):
            value = getattr(self, key, None)
            if value and value not in fieldnames and value not in SYSTEM_FIELDS:
                raise ValueError(f"{key} {value!r} references a missing field")
        return self


def _validate_docfield_row(row: dict[str, Any], index: int, *, is_child: bool = False) -> None:
    fieldname = row.get("fieldname")
    if not fieldname or not isinstance(fieldname, str):
        raise ValueError(f"field at index {index} is missing 'fieldname'")
    if not _IDENT_RE.match(fieldname):
        raise ValueError(f"invalid fieldname {fieldname!r}")
    reserved = RESERVED_FIELDNAMES if is_child else ALWAYS_RESERVED
    if fieldname.lower() in reserved:
        raise ValueError(f"field {fieldname!r} collides with a reserved system field")

    fieldtype = row.get("fieldtype")
    if fieldtype not in VALID_FIELDTYPES:
        raise ValueError(f"field {fieldname!r} has unknown fieldtype {fieldtype!r}")
    if fieldname.lower() == "name":
        if fieldtype != "Data":
            raise ValueError("business identity field 'name' must have fieldtype 'Data'")
        if row.get("sensitive"):
            raise ValueError("business identity field 'name' cannot be marked sensitive")

    if fieldtype in TABLE_FIELDTYPES:
        child = row.get("child_doctype") or row.get("options")
        if not child:
            raise ValueError(
                f"field {fieldname!r} ({fieldtype}) requires 'child_doctype'"
            )

    if fieldtype == "Dynamic Link":
        source = row.get("dynamic_link_source") or row.get("options")
        if not source:
            raise ValueError(
                f"field {fieldname!r} (Dynamic Link) requires 'dynamic_link_source'"
            )

    options = row.get("options")
    if fieldtype == "Select" and options:
        _validate_select_options(fieldname, options)

    default = row.get("default")
    if default is not None and fieldtype == "JSON":
        if not isinstance(default, (dict, list)):
            raise ValueError(f"field {fieldname!r} JSON default must be object/array")


def _validate_select_options(fieldname: str, options: Any) -> None:
    if isinstance(options, str):
        items = [o.strip() for o in options.split("\n") if o.strip()]
        if not items:
            raise ValueError(f"field {fieldname!r} Select options are empty")
        return
    if isinstance(options, (list, tuple)):
        if not options:
            raise ValueError(f"field {fieldname!r} Select options are empty")
        return
    raise ValueError(f"field {fieldname!r} Select options must be text or list")


class DocFieldDraft(BaseModel):
    """Validated single DocField row (used by Studio field designer)."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    fieldname: str
    label: str | None = None
    fieldtype: str = "Data"
    idx: int = 0
    required: bool = False
    in_list_view: bool = False
    options: Any = None
    fetch_from: str | None = None
    fetch_if_empty: bool = False
    depends_on: str | None = None
    mandatory_depends_on: str | None = None
    read_only_depends_on: str | None = None
    placeholder: str | None = None
    ignore_user_permissions: bool = False
    allow_on_submit: bool = False

    @field_validator("fieldname")
    @classmethod
    def _validate_fieldname(cls, value: str) -> str:
        if not _IDENT_RE.match(value):
            raise ValueError(f"invalid fieldname {value!r}")
        if value.lower() in ALWAYS_RESERVED:
            raise ValueError(f"field {value!r} collides with a reserved system field")
        return value

    @field_validator("fieldtype")
    @classmethod
    def _validate_fieldtype(cls, value: str) -> str:
        if value not in VALID_FIELDTYPES:
            raise ValueError(f"unknown fieldtype {value!r}")
        return value


def validate_docfield_row(row: dict[str, Any], index: int) -> None:
    """Validate one DocField row, raising ValueError with a clear message."""
    _validate_docfield_row(row, index)


def validate_docfield_rows(rows: list[dict[str, Any]]) -> None:
    """Validate all DocField rows, checking duplicate fieldnames."""
    seen: set[str] = set()
    for index, row in enumerate(rows):
        _validate_docfield_row(row, index)
        fieldname = row.get("fieldname")
        if fieldname in seen:
            raise ValueError(f"duplicate fieldname {fieldname!r} at index {index}")
        seen.add(fieldname)


__all__ = [
    "LAYOUT_FIELDTYPES",
    "RESERVED_FIELDNAMES",
    "TABLE_FIELDTYPES",
    "VALID_FIELDTYPES",
    "DocFieldDraft",
    "DocTypeDraft",
    "ValidationIssue",
    "validate_docfield_row",
    "validate_docfield_rows",
]
