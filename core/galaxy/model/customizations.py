"""Non-destructive Custom Field and Property Setter customization layer.

Allows site-level extensions on Core or installed-app DocTypes without editing
source schemas directly. Exportable per app/module via `galaxy.fixtures`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

RESERVED_FIELDNAMES: frozenset[str] = frozenset({
    "id", "name", "owner", "created_at", "created_by",
    "modified_at", "modified_by", "updated_at", "updated_by", "docstatus",
})

ALLOWED_PROPERTY_SETTER_KEYS: frozenset[str] = frozenset({
    "label",
    "description",
    "help_text",
    "placeholder",
    "default",
    "hidden",
    "read_only",
    "required",
    "in_list_view",
    "in_standard_filter",
    "options",
    "depends_on",
    "mandatory_depends_on",
    "read_only_depends_on",
})


class CustomizationError(ValueError):
    """Raised when a Custom Field or Property Setter violates safety rules."""


@dataclass(frozen=True)
class CustomFieldSpec:
    doctype: str
    module: str
    fieldname: str
    label: str
    fieldtype: str = "Data"
    options: str = ""
    default: Any = None
    required: bool = False
    in_list_view: bool = False
    insert_after: str = ""


@dataclass(frozen=True)
class PropertySetterSpec:
    doctype: str
    module: str
    fieldname: str
    property: str
    value: Any


def apply_customizations(
    *,
    doctype: str,
    base_fields: Sequence[Mapping[str, Any]],
    custom_fields: Sequence[CustomFieldSpec] = (),
    property_setters: Sequence[PropertySetterSpec] = (),
) -> list[dict[str, Any]]:
    """Return a new field list with Custom Fields and Property Setters applied."""
    fields: list[dict[str, Any]] = [dict(f) for f in base_fields]
    by_name: dict[str, int] = {
        str(f.get("fieldname")): idx for idx, f in enumerate(fields)
    }

    # 1. Append/insert Custom Fields (never overwrite base fields or use reserved names)
    for cf in custom_fields:
        if cf.doctype != doctype:
            continue
        fname = cf.fieldname.strip()
        if not fname or fname.lower() in RESERVED_FIELDNAMES:
            raise CustomizationError(f"Custom Field name {fname!r} is reserved or empty")
        if fname in by_name:
            raise CustomizationError(f"Custom Field {fname!r} already exists on {doctype!r}")
        new_field = {
            "fieldname": fname,
            "label": cf.label,
            "fieldtype": cf.fieldtype,
            "options": cf.options,
            "default": cf.default,
            "required": cf.required,
            "in_list_view": cf.in_list_view,
            "is_custom": True,
            "module": cf.module,
        }
        if cf.insert_after and cf.insert_after in by_name:
            pos = by_name[cf.insert_after] + 1
            fields.insert(pos, new_field)
            by_name = {str(f.get("fieldname")): idx for idx, f in enumerate(fields)}
        else:
            fields.append(new_field)
            by_name[fname] = len(fields) - 1

    # 2. Apply allowlisted Property Setters (never mutate fieldtype or drop fields)
    for ps in property_setters:
        if ps.doctype != doctype:
            continue
        if ps.property not in ALLOWED_PROPERTY_SETTER_KEYS:
            raise CustomizationError(
                f"Property {ps.property!r} is not allowed in Property Setter"
            )
        if ps.fieldname not in by_name:
            raise CustomizationError(
                f"Field {ps.fieldname!r} not found on DocType {doctype!r}"
            )
        fields[by_name[ps.fieldname]][ps.property] = ps.value

    return fields
