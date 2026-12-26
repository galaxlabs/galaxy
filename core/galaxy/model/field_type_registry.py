"""Field Type Registry (Foundation sections 11-13).

One registry defines every field type's behavior: storage mapping,
coercion, validation, and layout classification.  No subsystem may
hardcode a parallel field-type list.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from typing import Any, ClassVar

# ---------------------------------------------------------------------------
# Field type categories
# ---------------------------------------------------------------------------

LAYOUT_CATEGORY = "layout"
TEXT_CATEGORY = "text"
NUMERIC_CATEGORY = "numeric"
BOOLEAN_CATEGORY = "boolean"
DATETIME_CATEGORY = "datetime"
CHOICE_CATEGORY = "choice"
STRUCTURED_CATEGORY = "structured"
SECRET_CATEGORY = "secret"

# Field types that create no database column (section 12.8).
LAYOUT_FIELD_TYPES: frozenset[str] = frozenset(
    {
        "Tab Break",
        "Section Break",
        "Column Break",
        "Heading",
        "HTML",
        "Button",
        "Fold",
        "Spacer",
        "Image Display",
    }
)


class FieldTypeError(ValueError):
    """Raised for unknown or misused field types."""


@dataclass(frozen=True)
class ManagedSecretReference:
    """Opaque identifier for a secret managed outside document storage."""

    reference: str

    def __post_init__(self) -> None:
        if not isinstance(self.reference, str) or not self.reference.strip():
            raise FieldTypeError("Secret requires a managed-secret reference")

    def __str__(self) -> str:
        return self.reference

    def __repr__(self) -> str:
        return "ManagedSecretReference(<opaque>)"


@dataclass(frozen=True)
class FieldTypeDefinition:
    """Metadata describing one field type (section 11)."""

    name: str
    category: str
    default_db_type: str | None
    is_data: bool
    is_layout: bool
    creates_column: bool = True
    default_storage_kind: str = "column"
    is_relation: bool = False
    is_child_table: bool = False
    supports_index: bool = True
    supports_unique: bool = True
    supports_default: bool = True
    supports_options: bool = False
    sensitive_default: bool = False
    coercer: Callable[[Any], Any] | None = None
    validator: Callable[[Any], None] | None = None
    formatter: Callable[[Any], Any] | None = None
    form_component: str | None = None
    grid_component: str | None = None
    readonly_component: str | None = None
    website_component: str | None = None
    portal_component: str | None = None

    def coerce(self, value: Any) -> Any:
        if self.coercer is None or value is None:
            return value
        return self.coercer(value)

    def validate(self, value: Any) -> None:
        if self.validator is None or value is None:
            return
        self.validator(value)


def _coerce_text(value: Any) -> str:
    if not isinstance(value, str):
        raise FieldTypeError(f"expected a string, got {type(value).__name__}")
    return value


def _coerce_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise FieldTypeError(f"expected an integer, got {type(value).__name__}")
    return value


def _coerce_float(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FieldTypeError(f"expected a number, got {type(value).__name__}")
    return float(value)


def _coerce_decimal(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (Decimal, int, float, str)):
        raise FieldTypeError(f"expected a decimal, got {type(value).__name__}")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except InvalidOperation as exc:
        raise FieldTypeError(f"expected a decimal, got {value!r}") from exc
    if not result.is_finite():
        raise FieldTypeError(f"expected a finite decimal, got {value!r}")
    return result


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("1", "true", "yes", "on"):
            return True
        if low in ("0", "false", "no", "off"):
            return False
    raise FieldTypeError(f"expected a boolean, got {value!r}")


def _coerce_json(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    raise FieldTypeError(f"expected JSON object/array, got {type(value).__name__}")


def _coerce_multi_select(value: Any) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        raise FieldTypeError(
            f"expected a list of options, got {type(value).__name__}"
        )
    normalized = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise FieldTypeError("Multi Select values must be non-empty strings")
        normalized.append(item.strip())
    if len(set(normalized)) != len(normalized):
        raise FieldTypeError("Multi Select values must not contain duplicates")
    return tuple(normalized)


def _format_multi_select(value: Any) -> list[str]:
    return list(value)


def _validator_link(doctype_hint: str | None):
    def validate(value: Any) -> None:
        if not isinstance(value, str) or not value.strip():
            raise FieldTypeError("Link field requires a target document name")
    return validate


def _coerce_secret_reference(value: Any) -> ManagedSecretReference:
    if isinstance(value, ManagedSecretReference):
        return value
    if not isinstance(value, str):
        raise FieldTypeError(
            f"expected a managed-secret reference, got {type(value).__name__}"
        )
    return ManagedSecretReference(value)


def _format_secret_reference(value: Any) -> str:
    return "********" if value is not None else ""


def _field_value(field: Any, name: str, default: Any = None) -> Any:
    if isinstance(field, dict):
        return field.get(name, default)
    return getattr(field, name, default)


class FieldTypeRegistry:
    """Protected platform-global registry for trusted extensions.

    Definitions are process-wide platform capabilities, never site-owned
    metadata. Unknown or untrusted field types fail validation.
    """

    _instance: ClassVar[FieldTypeRegistry | None] = None

    def __init__(self) -> None:
        self._defs: dict[str, FieldTypeDefinition] = {}
        self._generation = 0
        self._load_baseline()

    # -- construction -------------------------------------------------------
    @classmethod
    def instance(cls) -> FieldTypeRegistry:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _register(self, definition: FieldTypeDefinition) -> None:
        if definition.form_component is None:
            component = "LayoutElement" if definition.is_layout else "FieldInput"
            definition = replace(
                definition,
                form_component=component,
                grid_component=(None if definition.is_layout else "FieldCell"),
                readonly_component=component,
                website_component=component,
                portal_component=component,
            )
        self._defs[definition.name] = definition
        self._generation += 1

    def _load_baseline(self) -> None:
        """Baseline field types from section 12."""
        t = FieldTypeDefinition
        # --- text/string ---------------------------------------------------
        for name in (
            "Data", "Small Text", "Long Text", "Text", "Markdown",
            "Code", "Email", "Phone", "URL", "Color",
        ):
            self._register(t(name, TEXT_CATEGORY, "TEXT", True, False,
                             coercer=_coerce_text, form_component="TextInput",
                             grid_component="TextCell",
                             readonly_component="TextDisplay",
                             website_component="TextInput",
                             portal_component="TextInput"))
        # --- numeric -------------------------------------------------------
        self._register(t("Int", NUMERIC_CATEGORY, "INTEGER", True, False,
                         coercer=_coerce_int, form_component="NumberInput",
                         grid_component="NumberCell",
                         readonly_component="NumberDisplay",
                         website_component="NumberInput",
                         portal_component="NumberInput"))
        self._register(t("BigInt", NUMERIC_CATEGORY, "BIGINT", True, False,
                         coercer=_coerce_int))
        self._register(t("Float", NUMERIC_CATEGORY, "DOUBLE PRECISION", True,
                         False, coercer=_coerce_float))
        self._register(t("Decimal", NUMERIC_CATEGORY, "NUMERIC", True, False,
                         coercer=_coerce_decimal,
                         form_component="DecimalInput",
                         grid_component="NumberCell",
                         readonly_component="NumberDisplay",
                         website_component="DecimalInput",
                         portal_component="DecimalInput"))
        self._register(t("Currency", NUMERIC_CATEGORY, "NUMERIC", True, False,
                         coercer=_coerce_decimal,
                         form_component="CurrencyInput",
                         grid_component="CurrencyCell",
                         readonly_component="CurrencyDisplay",
                         website_component="CurrencyInput",
                         portal_component="CurrencyInput"))
        self._register(t("Percent", NUMERIC_CATEGORY, "NUMERIC", True, False,
                         coercer=_coerce_decimal,
                         form_component="PercentInput",
                         grid_component="PercentCell",
                         readonly_component="PercentDisplay",
                         website_component="PercentInput",
                         portal_component="PercentInput"))
        self._register(t("Rating", NUMERIC_CATEGORY, "SMALLINT", True, False,
                         coercer=_coerce_int))
        self._register(t("Duration", NUMERIC_CATEGORY, "BIGINT", True, False,
                         coercer=_coerce_int))
        # --- boolean -------------------------------------------------------
        self._register(t("Check", BOOLEAN_CATEGORY, "BOOLEAN", True, False,
                         coercer=_coerce_bool))
        # --- date/time -----------------------------------------------------
        self._register(t("Date", DATETIME_CATEGORY, "DATE", True, False))
        self._register(t("Time", DATETIME_CATEGORY, "TIME", True, False))
        self._register(t("Datetime", DATETIME_CATEGORY, "TIMESTAMPTZ", True,
                         False))
        # --- choice/reference ---------------------------------------------
        self._register(t("Select", CHOICE_CATEGORY, "TEXT", True, False,
                         supports_options=True, coercer=_coerce_text,
                         form_component="SelectInput",
                         grid_component="SelectCell",
                         readonly_component="TextDisplay",
                         website_component="SelectInput",
                         portal_component="SelectInput"))
        self._register(t("Multi Select", CHOICE_CATEGORY, "TEXT", True, False,
                         supports_options=True, coercer=_coerce_multi_select,
                         formatter=_format_multi_select,
                         form_component="MultiSelectInput",
                         grid_component="MultiSelectCell",
                         readonly_component="MultiSelectDisplay",
                         website_component="MultiSelectInput",
                         portal_component="MultiSelectInput"))
        self._register(t("Link", CHOICE_CATEGORY, "TEXT", True, False,
                         is_relation=True, supports_options=True,
                         validator=_validator_link(None)))
        self._register(t("Dynamic Link", CHOICE_CATEGORY, "TEXT", True, False,
                         is_relation=True, supports_options=True,
                         validator=_validator_link(None)))
        self._register(t("Table", CHOICE_CATEGORY, None, True, False,
                         creates_column=False,
                         default_storage_kind="child_table",
                         is_relation=True, is_child_table=True,
                         supports_index=False, supports_unique=False,
                         supports_default=False, supports_options=True,
                         form_component="ChildTable",
                         grid_component="ChildTableCell",
                         readonly_component="ChildTableDisplay",
                         website_component="ChildTable",
                         portal_component="ChildTable"))
        self._register(t("Table MultiSelect", CHOICE_CATEGORY, None, True,
                         False, creates_column=False,
                         default_storage_kind="child_selection",
                         is_relation=True, is_child_table=True,
                         supports_index=False, supports_unique=False,
                         supports_default=False, supports_options=True,
                         form_component="TableMultiSelect",
                         grid_component="TableMultiSelectCell",
                         readonly_component="TableMultiSelectDisplay",
                         website_component="TableMultiSelect",
                         portal_component="TableMultiSelect"))
        # --- structured/file ----------------------------------------------
        self._register(t("JSON", STRUCTURED_CATEGORY, "JSONB", True, False,
                         coercer=_coerce_json))
        self._register(t("Attach", STRUCTURED_CATEGORY, "TEXT", True, False,
                         coercer=_coerce_text))
        self._register(t("Attach Image", STRUCTURED_CATEGORY, "TEXT", True,
                         False, coercer=_coerce_text))
        # --- secret --------------------------------------------------------
        self._register(t("Secret", SECRET_CATEGORY, "TEXT", True, False,
                         default_storage_kind="managed_secret_reference",
                         sensitive_default=True,
                         coercer=_coerce_secret_reference,
                         formatter=_format_secret_reference,
                         form_component="ManagedSecretPicker",
                         grid_component="SecretReferenceCell",
                         readonly_component="SecretReferenceDisplay",
                         website_component="ManagedSecretPicker",
                         portal_component="ManagedSecretPicker"))
        # --- layout --------------------------------------------------------
        for name in LAYOUT_FIELD_TYPES:
            self._register(t(name, LAYOUT_CATEGORY, None, False, True,
                             creates_column=False,
                             default_storage_kind="layout",
                             supports_index=False, supports_unique=False,
                             supports_default=False))

    # -- public API ---------------------------------------------------------
    def get(self, name: str) -> FieldTypeDefinition:
        try:
            return self._defs[name]
        except KeyError:
            raise FieldTypeError(f"unknown field type: {name!r}") from None

    def has(self, name: str) -> bool:
        return name in self._defs

    def is_layout(self, name: str) -> bool:
        return self.get(name).is_layout

    def validate_field_config(self, field: Any) -> None:
        fieldtype = _field_value(field, "fieldtype")
        definition = self.get(fieldtype)
        fieldname = _field_value(field, "fieldname", "<unnamed>")
        if _field_value(field, "indexed", False) and not definition.supports_index:
            raise FieldTypeError(
                f"field {fieldname!r} ({fieldtype}): does not support indexing"
            )
        if _field_value(field, "unique", False) and not definition.supports_unique:
            raise FieldTypeError(
                f"field {fieldname!r} ({fieldtype}): does not support unique"
            )
        if _field_value(field, "default") is not None and not definition.supports_default:
            raise FieldTypeError(
                f"field {fieldname!r} ({fieldtype}): does not support defaults"
            )
        if fieldtype in ("Table", "Table MultiSelect"):
            if not (_field_value(field, "child_doctype") or
                    _field_value(field, "options")):
                raise FieldTypeError(
                    f"field {fieldname!r} ({fieldtype}) requires 'child_doctype'"
                )
        elif fieldtype == "Dynamic Link":
            source = (_field_value(field, "dynamic_link_source") or
                      _field_value(field, "options"))
            if not isinstance(source, str) or not source.strip():
                raise FieldTypeError(
                    f"field {fieldname!r} (Dynamic Link) requires "
                    "'dynamic_link_source'"
                )
        elif definition.supports_options and not _field_value(field, "options"):
            raise FieldTypeError(
                f"field {fieldname!r} ({fieldtype}) requires 'options'"
            )

    def coerce(self, field: Any, value: Any) -> Any:
        return self.get(_field_value(field, "fieldtype")).coerce(value)

    def validate(self, field: Any, value: Any, context: Any = None) -> None:
        definition = self.get(_field_value(field, "fieldtype"))
        if value is None:
            if _field_value(field, "required", False) or not _field_value(
                field, "nullable", True
            ):
                raise FieldTypeError(
                    f"field {_field_value(field, 'fieldname', '<unnamed>')!r} "
                    "does not allow null"
                )
            return
        definition.validate(value)
        if definition.name == "Select":
            options = _field_value(field, "options")
            if not options:
                raise FieldTypeError("Select field requires 'options'")
            allowed = {option.strip() for option in options.split("\n") if option.strip()}
            if value not in allowed:
                raise FieldTypeError(f"invalid option {value!r} for Select field")
        elif definition.name == "Multi Select":
            options = _field_value(field, "options")
            if not options:
                raise FieldTypeError("Multi Select field requires 'options'")
            allowed = {option.strip() for option in options.split("\n") if option.strip()}
            for item in value:
                if item not in allowed:
                    raise FieldTypeError(
                        f"invalid option {item!r} for Multi Select field"
                    )
        elif definition.name == "Dynamic Link" and context is not None:
            source = (_field_value(field, "dynamic_link_source") or
                      _field_value(field, "options"))
            source_value = (
                context.get(source) if isinstance(context, Mapping)
                else getattr(context, source, None)
            )
            if not isinstance(source_value, str) or not source_value.strip():
                raise FieldTypeError(
                    f"Dynamic Link source field {source!r} must contain a DocType"
                )
            target_exists = (
                context.get("target_exists") if isinstance(context, Mapping)
                else getattr(context, "target_exists", None)
            )
            if target_exists is not None and not target_exists(source_value, value):
                raise FieldTypeError(
                    f"Dynamic Link target {source_value}.{value} does not exist"
                )

    def format(self, field: Any, value: Any, context: Any = None) -> Any:
        del context
        definition = self.get(_field_value(field, "fieldtype"))
        if definition.formatter is not None:
            return definition.formatter(value)
        return value

    def map_storage(self, field: Any, dialect: Any = None) -> str | None:
        if dialect is not None and not isinstance(dialect, str):
            return dialect.map_field_type(field) if self.get(
                _field_value(field, "fieldtype")
            ).creates_column else None
        if dialect not in (None, "postgresql"):
            raise FieldTypeError(f"unsupported storage dialect: {dialect!r}")
        return self.resolve_db_type(
            _field_value(field, "fieldtype"),
            precision=_field_value(field, "precision"),
            scale=_field_value(field, "scale"),
        )

    def resolve_db_type(self, name: str, *, precision: int | None = None,
                        scale: int | None = None) -> str | None:
        """PostgreSQL type for a field type, applying precision/scale for
        NUMERIC-family types.  Layout types return None (no column)."""
        definition = self.get(name)
        base = definition.default_db_type
        if base is None:
            return None
        if base == "NUMERIC":
            if precision and precision > 0:
                return f"NUMERIC({int(precision)},{int(scale or 0)})"
            return "NUMERIC"
        return base

    def all(self) -> list[str]:
        return sorted(self._defs)

    @property
    def generation(self) -> int:
        """Monotonic cache generation for registry mutations."""
        return self._generation

    def register(self, definition: FieldTypeDefinition) -> None:
        if definition.name in self._defs:
            raise FieldTypeError(
                f"field type {definition.name!r} is a protected Core type"
            )
        self._defs[definition.name] = definition
        self._generation += 1
