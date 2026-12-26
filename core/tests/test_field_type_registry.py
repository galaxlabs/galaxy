"""Field Type Registry tests (spec sections 11-13)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from galaxy.db.dialects.mysql import MySQLDialect
from galaxy.db.dialects.postgres import PostgresDialect

from galaxy.model.field_type_registry import (
    LAYOUT_FIELD_TYPES,
    FieldTypeError,
    FieldTypeRegistry,
    ManagedSecretReference,
)


@pytest.fixture(scope="module")
def registry():
    return FieldTypeRegistry.instance()


def test_baseline_present(registry):
    for name in ("Data", "Text", "Int", "BigInt", "Decimal", "Check",
                 "Date", "Datetime", "Select", "Link", "Table", "JSON",
                 "Secret"):
        assert registry.has(name), name


def test_layout_types_no_db_column(registry):
    for name in LAYOUT_FIELD_TYPES:
        assert registry.get(name).is_layout
        assert registry.resolve_db_type(name) is None


def test_db_type_mapping(registry):
    assert registry.resolve_db_type("Data") == "TEXT"
    assert registry.resolve_db_type("BigInt") == "BIGINT"
    assert registry.resolve_db_type("Float") == "DOUBLE PRECISION"
    assert registry.resolve_db_type("Check") == "BOOLEAN"
    assert registry.resolve_db_type("Datetime") == "TIMESTAMPTZ"
    assert registry.resolve_db_type("JSON") == "JSONB"
    assert registry.resolve_db_type("Secret") == "TEXT"


def test_numeric_precision_scale(registry):
    assert registry.resolve_db_type("Decimal", precision=12, scale=2) == \
        "NUMERIC(12,2)"
    assert registry.resolve_db_type("Currency", precision=14, scale=4) == \
        "NUMERIC(14,4)"
    assert registry.resolve_db_type("Decimal") == "NUMERIC"


def test_unknown_field_type_rejected(registry):
    with pytest.raises(FieldTypeError):
        registry.get("Made Up Type")


def test_core_types_protected(registry):
    from galaxy.model.field_type_registry import FieldTypeDefinition
    with pytest.raises(FieldTypeError):
        registry.register(FieldTypeDefinition(
            name="Data", category="text", default_db_type="TEXT",
            is_data=True, is_layout=False))


def test_extension_registration(registry):
    from galaxy.model.field_type_registry import FieldTypeDefinition
    try:
        registry.register(FieldTypeDefinition(
            name="Geo Point", category="structured", default_db_type="JSONB",
            is_data=True, is_layout=False))
        assert registry.has("Geo Point")
    finally:
        # unregister to keep the singleton clean for other tests
        registry._defs.pop("Geo Point", None)


def test_select_requires_options_at_validation(registry):
    # registry construction is fine; validation requires options
    from galaxy.core.loader import MetadataError, validate_field_definition
    with pytest.raises(MetadataError):
        validate_field_definition(
            {"fieldname": "x", "fieldtype": "Select"}, registry)


def test_link_does_not_create_fk(registry):
    # Section 12.5: Link stores a reference, no automatic hard FK.
    assert registry.get("Link").default_db_type == "TEXT"
    assert not registry.get("Link").is_child_table


def test_coercion(registry):
    assert registry.get("Int").coerce(5) == 5
    with pytest.raises(FieldTypeError):
        registry.get("Int").coerce("abc")
    assert registry.get("Check").coerce("true") is True
    assert registry.get("Check").coerce(0) is False


def test_select_validation_is_stateless_and_field_aware(registry):
    field_a = {"fieldname": "a", "fieldtype": "Select", "options": "A\nB"}
    field_b = {"fieldname": "b", "fieldtype": "Select", "options": "X\nY"}

    registry.validate(field_a, "A")
    registry.validate(field_b, "X")
    registry.validate(field_a, "B")
    with pytest.raises(FieldTypeError):
        registry.validate(field_a, "X")
    with pytest.raises(FieldTypeError):
        registry.validate(field_b, "A")


@pytest.mark.parametrize("fieldtype", ["Decimal", "Currency", "Percent"])
def test_decimal_family_coercion_is_exact(registry, fieldtype):
    field = {"fieldname": "amount", "fieldtype": fieldtype}
    assert registry.coerce(field, "0.1") == Decimal("0.1")
    assert registry.coerce(field, 0.1) == Decimal("0.1")
    assert isinstance(registry.coerce(field, 1), Decimal)


def test_field_type_storage_and_ui_metadata_are_explicit(registry):
    assert registry.get("Data").creates_column is True
    assert registry.get("Data").default_storage_kind == "column"
    assert registry.get("Data").form_component == "TextInput"
    assert registry.get("Table").creates_column is False
    assert registry.get("Table").default_storage_kind == "child_table"
    assert registry.get("Section Break").creates_column is False


def test_secret_is_an_opaque_managed_reference(registry):
    field = {"fieldname": "credential", "fieldtype": "Secret"}
    value = registry.coerce(field, "managed-secret-123")
    assert value == ManagedSecretReference("managed-secret-123")
    assert repr(value) == "ManagedSecretReference(<opaque>)"
    assert registry.format(field, value) == "********"
    assert registry.get("Secret").default_storage_kind == \
        "managed_secret_reference"


def test_multi_select_is_immutable_field_aware_and_json_safe(registry):
    field = {
        "fieldname": "regions", "fieldtype": "Multi Select",
        "options": "North\nSouth\nWest",
    }
    value = registry.coerce(field, ["North", "West"])
    assert value == ("North", "West")
    assert isinstance(value, tuple)
    registry.validate(field, value)
    assert registry.format(field, value) == ["North", "West"]
    with pytest.raises(FieldTypeError, match="invalid option"):
        registry.validate(field, ("East",))
    with pytest.raises(FieldTypeError, match="duplicates"):
        registry.coerce(field, ["North", "North"])


def test_dynamic_link_config_and_target_validation(registry):
    field = {
        "fieldname": "reference_name", "fieldtype": "Dynamic Link",
        "dynamic_link_source": "reference_type",
    }
    registry.validate_field_config(field)
    registry.validate(
        field, "CUST-1",
        {"reference_type": "Customer", "target_exists": lambda dt, name: (
            dt, name
        ) == ("Customer", "CUST-1")},
    )
    with pytest.raises(FieldTypeError, match="dynamic_link_source"):
        registry.validate_field_config({
            "fieldname": "reference_name", "fieldtype": "Dynamic Link",
        })
    with pytest.raises(FieldTypeError, match="does not exist"):
        registry.validate(
            field, "MISSING",
            {"reference_type": "Customer", "target_exists": lambda *_: False},
        )


def test_table_multiselect_is_distinct_non_column_child_storage(registry):
    definition = registry.get("Table MultiSelect")
    assert definition.is_child_table
    assert definition.default_storage_kind == "child_selection"
    assert definition.name != registry.get("Table").name
    field = {
        "fieldname": "members", "fieldtype": "Table MultiSelect",
        "child_doctype": "Team Member",
    }
    assert registry.map_storage(field, PostgresDialect()) is None
    assert registry.map_storage(field, MySQLDialect()) is None
