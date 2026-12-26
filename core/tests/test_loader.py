"""Loader validation tests (spec sections 10, 15, 16)."""

from __future__ import annotations

import pytest

from galaxy.core.loader import (
    MetadataError,
    validate_field_definition,
    validate_fieldname,
)
from galaxy.model.field_type_registry import FieldTypeRegistry

REGISTRY = FieldTypeRegistry.instance()


def test_valid_field_definition():
    validate_field_definition(
        {"fieldname": "full_name", "fieldtype": "Data"}, REGISTRY)


def test_missing_fieldname():
    with pytest.raises(MetadataError):
        validate_field_definition({"fieldtype": "Data"}, REGISTRY)


def test_unknown_fieldtype():
    with pytest.raises(MetadataError):
        validate_field_definition(
            {"fieldname": "x", "fieldtype": "Bogus"}, REGISTRY)


def test_reserved_system_field_rejected():
    with pytest.raises(MetadataError):
        validate_field_definition(
            {"fieldname": "owner", "fieldtype": "Data"}, REGISTRY)


def test_child_parent_field_allowed_on_non_child():
    # parent_doctype is reserved only on child DocTypes
    validate_field_definition(
        {"fieldname": "parent_doctype", "fieldtype": "Data"}, REGISTRY)


def test_child_parent_field_rejected_on_child():
    with pytest.raises(MetadataError):
        validate_field_definition(
            {"fieldname": "parent_doctype", "fieldtype": "Data"}, REGISTRY,
            is_child=True)


def test_name_field_allowed():
    # 'name' is the business identity column, declarable.
    validate_field_definition(
        {"fieldname": "name", "fieldtype": "Data"}, REGISTRY)


def test_select_requires_options():
    with pytest.raises(MetadataError):
        validate_field_definition(
            {"fieldname": "kind", "fieldtype": "Select"}, REGISTRY)


def test_precision_validation():
    with pytest.raises(MetadataError):
        validate_field_definition(
            {"fieldname": "amount", "fieldtype": "Decimal", "precision": -1},
            REGISTRY)


def test_fieldname_format():
    with pytest.raises(MetadataError):
        validate_fieldname("bad name!")
    validate_fieldname("ok_name2")
