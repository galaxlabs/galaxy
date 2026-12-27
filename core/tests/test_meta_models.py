"""Pydantic metadata authoring validation tests (Frappe-informed)."""

from __future__ import annotations

import pytest
from galaxy.model.meta_models import (
    LAYOUT_FIELDTYPES,
    RESERVED_FIELDNAMES,
    TABLE_FIELDTYPES,
    VALID_FIELDTYPES,
    DocFieldDraft,
    DocTypeDraft,
    validate_docfield_row,
    validate_docfield_rows,
)
from pydantic import ValidationError


def valid_doc():
    return {
        "name": "Customer",
        "label": "Customer",
        "application": "Test App",
        "module": "Test",
        "fields": [
            {"fieldname": "customer_name", "label": "Name", "fieldtype": "Data"},
            {"fieldname": "email", "label": "Email", "fieldtype": "Email"},
        ],
    }


def test_valid_doctype_passes():
    draft = DocTypeDraft.model_validate(valid_doc())
    assert draft.name == "Customer"
    assert draft.storage_mode == "table"
    assert len(draft.fields) == 2


def test_reserved_fieldname_rejected():
    doc = valid_doc()
    doc["fields"].append(
        {"fieldname": "owner", "label": "Owner", "fieldtype": "Data"}
    )
    with pytest.raises(ValidationError, match="reserved system field"):
        DocTypeDraft.model_validate(doc)


def test_child_reserved_fieldname_rejected_on_child_doctype():
    doc = valid_doc()
    doc["is_child"] = True
    doc["fields"].append(
        {"fieldname": "parent_id", "label": "Parent", "fieldtype": "Data"}
    )
    with pytest.raises(ValidationError, match="reserved child system field"):
        DocTypeDraft.model_validate(doc)


def test_name_is_app_declarable():
    # 'name' is the business identity and is NOT reserved (Frappe philosophy).
    doc = valid_doc()
    doc["fields"] = [{"fieldname": "name", "label": "Name", "fieldtype": "Data"}]
    draft = DocTypeDraft.model_validate(doc)
    assert draft.fields[0]["fieldname"] == "name"


def test_duplicate_fieldname_rejected():
    doc = valid_doc()
    doc["fields"] = [
        {"fieldname": "email", "label": "Email", "fieldtype": "Email"},
        {"fieldname": "email", "label": "Email 2", "fieldtype": "Email"},
    ]
    with pytest.raises(ValidationError, match="duplicate fieldname"):
        DocTypeDraft.model_validate(doc)


def test_unknown_fieldtype_rejected():
    doc = valid_doc()
    doc["fields"].append(
        {"fieldname": "bogus", "label": "Bogus", "fieldtype": "Totally Fake"}
    )
    with pytest.raises(ValidationError, match="unknown fieldtype"):
        DocTypeDraft.model_validate(doc)


def test_table_field_requires_child_doctype():
    doc = valid_doc()
    doc["fields"].append(
        {"fieldname": "items", "label": "Items", "fieldtype": "Table"}
    )
    with pytest.raises(ValidationError, match="requires 'child_doctype'"):
        DocTypeDraft.model_validate(doc)


def test_table_field_with_child_doctype_passes():
    doc = valid_doc()
    doc["fields"].append(
        {"fieldname": "items", "label": "Items", "fieldtype": "Table",
         "child_doctype": "Order Item"}
    )
    draft = DocTypeDraft.model_validate(doc)
    assert draft.fields[-1]["child_doctype"] == "Order Item"


def test_invalid_storage_mode_rejected():
    doc = valid_doc()
    doc["storage_mode"] = "nosql"
    with pytest.raises(ValidationError, match="invalid storage_mode"):
        DocTypeDraft.model_validate(doc)


def test_invalid_kind_rejected():
    doc = valid_doc()
    doc["kind"] = "bogus"
    with pytest.raises(ValidationError, match="invalid kind"):
        DocTypeDraft.model_validate(doc)


def test_invalid_fieldname_pattern_rejected():
    with pytest.raises(ValueError, match="invalid fieldname"):
        validate_docfield_row({"fieldname": "bad-name"}, 0)


def test_missing_fieldname_rejected():
    with pytest.raises(ValueError, match="missing 'fieldname'"):
        validate_docfield_row({"label": "No Name"}, 0)


def test_duplicate_rows_rejected_by_helper():
    rows = [
        {"fieldname": "a", "fieldtype": "Data"},
        {"fieldname": "a", "fieldtype": "Data"},
    ]
    with pytest.raises(ValueError, match="duplicate fieldname"):
        validate_docfield_rows(rows)


def test_docfield_draft_model():
    d = DocFieldDraft.model_validate(
        {"fieldname": "qty", "label": "Qty", "fieldtype": "Int", "idx": 1}
    )
    assert d.fieldname == "qty"
    assert d.fieldtype == "Int"


def test_docfield_reserved_name_rejected():
    with pytest.raises(ValidationError, match="reserved system field"):
        DocFieldDraft.model_validate({"fieldname": "created_at"})


def test_doctype_name_validation():
    with pytest.raises(ValidationError, match="doctype name"):
        DocTypeDraft.model_validate({"name": "bad name!"})
    # spaces are allowed
    d = DocTypeDraft.model_validate({"name": "Module Def"})
    assert d.name == "Module Def"


def test_field_type_catalog_complete():
    for ft in ("Data", "Link", "Table", "Tab Break", "Secret", "JSON"):
        assert ft in VALID_FIELDTYPES
    assert "Tab Break" in LAYOUT_FIELDTYPES
    assert "Table" in TABLE_FIELDTYPES
    assert "Table MultiSelect" in TABLE_FIELDTYPES


def test_reserved_names_nonempty():
    assert "id" in RESERVED_FIELDNAMES
    assert "owner" in RESERVED_FIELDNAMES
    assert "revision" in RESERVED_FIELDNAMES
