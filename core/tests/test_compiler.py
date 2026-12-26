"""Metadata compiler tests (spec sections 19-20)."""

from __future__ import annotations

import copy
from dataclasses import FrozenInstanceError

import pytest
from galaxy.core.metadata import CORE_METADATA
from galaxy.model.compiler import (
    ChildGrid,
    MetadataLayoutError,
    MetadataOverlayError,
    compile_doctype,
)

from galaxy.model.field_type_registry import FieldTypeError


def _doctype(name: str) -> dict:
    for dt in CORE_METADATA["doctypes"]:
        if dt["name"] == name:
            return dt
    raise KeyError(name)


def test_each_core_doctype_compiles():
    for dt in CORE_METADATA["doctypes"]:
        bundle = compile_doctype(dt)
        assert bundle.doctype == dt["name"]
        assert bundle.metadata_hash
        assert bundle.db_columns()
        assert not bundle.diagnostics, bundle.diagnostics


def test_docfield_compiles_with_child_parent_fields():
    bundle = compile_doctype(_doctype("DocField"))
    fmap = bundle.field_map
    assert "parent_doctype" in fmap
    assert "fieldname" in fmap
    assert "fieldtype" in fmap


def test_system_fields_injected():
    bundle = compile_doctype(_doctype("Application"))
    fmap = bundle.field_map
    for sys_field in ("id", "owner", "created_at", "modified_at", "revision",
                      "docstatus", "is_archived"):
        assert sys_field in fmap, sys_field
        assert fmap[sys_field].is_system


def test_name_is_business_identity_not_system():
    # 'name' is the business identity column; declared via kernel, and the
    # compiler treats it as a normal field for DocType records.
    bundle = compile_doctype(_doctype("DocType"))
    assert "name" in bundle.field_map


def test_layout_fields_no_db_columns():
    dt = _doctype("DocType")
    # add a Section Break + Heading to a copy
    dt2 = copy.deepcopy(dt)
    dt2["fields"] = [
        *dt2["fields"],
        {"fieldname": "sb_main", "label": "Main", "fieldtype": "Section Break",
         "idx": 99},
        {"fieldname": "hd_title", "label": "Title", "fieldtype": "Heading",
         "idx": 100},
    ]
    bundle = compile_doctype(dt2)
    assert "sb_main" in bundle.field_map
    assert bundle.field_map["sb_main"].is_layout
    assert bundle.field_map["sb_main"].db_type is None
    names = {f.fieldname for f in bundle.db_columns()}
    assert "sb_main" not in names
    assert "hd_title" not in names


def test_custom_field_overlay():
    dt = _doctype("Application")
    bundle = compile_doctype(
        dt,
        custom_fields=[{
            "fieldname": "custom_note",
            "label": "Custom Note",
            "fieldtype": "Text",
            "idx": 999,
        }],
    )
    assert "custom_note" in bundle.field_map
    # overlay doesn't change standard fields
    assert "app_name" in bundle.field_map


def test_property_override_changes_label():
    dt = _doctype("DocType")
    bundle = compile_doctype(
        dt,
        property_overrides=[{
            "fieldname": "label",
            "label": "DocType Label (overridden)",
        }],
    )
    assert bundle.field_map["label"].label == "DocType Label (overridden)"


def test_custom_field_insert_after_is_deterministic():
    bundle = compile_doctype(
        _doctype("Application"),
        custom_fields=[
            {"fieldname": "second", "fieldtype": "Data", "idx": 2,
             "insert_after": "app_name"},
            {"fieldname": "first", "fieldtype": "Data", "idx": 1,
             "insert_after": "app_name"},
            {"fieldname": "nested", "fieldtype": "Data",
             "insert_after": "first"},
        ],
    )
    names = [field.fieldname for field in bundle.fields]
    anchor = names.index("app_name")
    assert names[anchor:anchor + 4] == ["app_name", "first", "nested", "second"]


def test_duplicate_and_unsupported_overlays_are_rejected():
    with pytest.raises(MetadataOverlayError, match="duplicate Custom Field"):
        compile_doctype(
            _doctype("Application"),
            custom_fields=[
                {"fieldname": "duplicate", "fieldtype": "Data"},
                {"fieldname": "duplicate", "fieldtype": "Text"},
            ],
        )
    with pytest.raises(MetadataOverlayError, match="unsupported"):
        compile_doctype(
            _doctype("Application"),
            property_overrides=[
                {"fieldname": "label", "fieldtype": "Text"},
            ],
        )
    with pytest.raises(MetadataOverlayError, match="duplicate Property Override"):
        compile_doctype(
            _doctype("Application"),
            property_overrides=[
                {"fieldname": "label", "label": "One"},
                {"fieldname": "label", "label": "Two"},
            ],
        )


def test_metadata_hash_changes_with_overlay():
    dt = _doctype("DocType")
    plain = compile_doctype(dt)
    overlaid = compile_doctype(
        dt,
        custom_fields=[{
            "fieldname": "zz_custom",
            "label": "Custom",
            "fieldtype": "Data",
        }],
    )
    assert plain.metadata_hash != overlaid.metadata_hash


def test_hash_stable():
    dt = _doctype("DocType")
    a = compile_doctype(dt)
    b = compile_doctype(dt)
    assert a.metadata_hash == b.metadata_hash


def test_unknown_field_type_fails_compilation():
    dt = copy.deepcopy(_doctype("Application"))
    dt["fields"] = [
        *dt["fields"],
        {"fieldname": "bogus", "label": "Bogus", "fieldtype": "Totally Fake"}
    ]
    with pytest.raises(FieldTypeError, match="Totally Fake"):
        compile_doctype(dt)


def test_compiled_contract_is_immutable():
    bundle = compile_doctype(_doctype("Application"))
    with pytest.raises(FrozenInstanceError):
        bundle.label = "Changed"
    with pytest.raises(FrozenInstanceError):
        bundle.fields[0].label = "Changed"
    with pytest.raises(TypeError):
        bundle.field_map["new"] = bundle.fields[0]
    with pytest.raises(TypeError):
        bundle.doctype_flags["track_changes"] = True


def test_four_hashes_have_independent_scopes():
    baseline = _doctype("DocType")
    plain = compile_doctype(baseline)

    ui_changed = copy.deepcopy(baseline)
    ui_changed["fields"][0]["label"] = "UI label"
    ui_bundle = compile_doctype(ui_changed)
    assert ui_bundle.effective_metadata_hash != plain.effective_metadata_hash
    assert ui_bundle.ui_hash != plain.ui_hash
    assert ui_bundle.schema_hash == plain.schema_hash
    assert ui_bundle.permission_hash == plain.permission_hash

    schema_changed = copy.deepcopy(baseline)
    for field in schema_changed["fields"]:
        if field["fieldname"] == "namespace":
            field["required"] = True
            break
    schema_bundle = compile_doctype(schema_changed)
    assert schema_bundle.effective_metadata_hash != plain.effective_metadata_hash
    assert schema_bundle.schema_hash != plain.schema_hash
    assert schema_bundle.ui_hash == plain.ui_hash
    assert schema_bundle.permission_hash == plain.permission_hash

    permission_changed = copy.deepcopy(baseline)
    permission_changed["fields"][0]["permission_level"] = "restricted"
    permission_bundle = compile_doctype(permission_changed)
    assert permission_bundle.effective_metadata_hash != plain.effective_metadata_hash
    assert permission_bundle.permission_hash != plain.permission_hash
    assert permission_bundle.schema_hash == plain.schema_hash
    assert permission_bundle.ui_hash == plain.ui_hash


def test_compiler_projections_are_complete():
    bundle = compile_doctype(_doctype("Application"))
    assert bundle.field_type_map["app_name"] == "Data"
    assert bundle.storage_schema["table_name"] == bundle.table_name
    column_names = {
        column["fieldname"] for column in bundle.storage_schema["columns"]
    }
    assert column_names == {field.fieldname for field in bundle.db_columns()}
    assert "app_name" in bundle.readable_fields
    assert "label" in bundle.writable_fields
    assert "app_name" not in bundle.writable_fields
    assert "created_at" in bundle.readable_fields
    assert "created_at" not in bundle.writable_fields


def test_core_doctype_owns_all_metadata_child_collections():
    bundle = compile_doctype(_doctype("DocType"))
    targets = {
        name: bundle.field_map[name].child_doctype for name in (
            "fields", "permissions", "actions", "links", "states", "views",
            "indexes", "constraints",
        )
    }
    assert targets == {
        "fields": "DocField", "permissions": "DocPerm",
        "actions": "DocAction", "links": "DocLink", "states": "DocState",
        "views": "DocView", "indexes": "DocIndex",
        "constraints": "DocConstraint",
    }
    assert all(not bundle.field_map[name].creates_column for name in targets)


def test_docfield_and_all_metadata_children_are_child_models():
    children = {
        "DocField", "DocPerm", "DocAction", "DocLink", "DocState",
        "DocView", "DocIndex", "DocConstraint",
    }
    definitions = {item["name"]: item for item in CORE_METADATA["doctypes"]}
    assert children <= definitions.keys()
    assert all(definitions[name]["is_child"] for name in children)
    declared = {field["fieldname"] for field in definitions["DocField"]["fields"]}
    assert "parent_doctype" not in declared
    assert "idx" not in declared


def test_table_options_compatibility_normalizes_to_child_doctype():
    bundle = compile_doctype({
        "name": "Team", "label": "Team", "application": "Test",
        "fields": [{
            "fieldname": "members", "fieldtype": "Table", "options": "Member",
        }],
    }, include_system_fields=False)
    compiled = bundle.field_map["members"]
    assert compiled.child_doctype == "Member"
    assert compiled.options is None


def test_layout_tree_is_deterministic_immutable_and_component_resolved():
    definition = {
        "name": "Order", "label": "Order", "application": "Test",
        "fields": [
            {"fieldname": "general", "fieldtype": "Tab Break", "label": "General"},
            {"fieldname": "details", "fieldtype": "Section Break", "label": "Details"},
            {"fieldname": "title", "fieldtype": "Data", "label": "Title"},
            {"fieldname": "right", "fieldtype": "Column Break", "label": "Right"},
            {"fieldname": "items", "fieldtype": "Table MultiSelect",
             "child_doctype": "Order Item", "label": "Items"},
        ],
    }
    first = compile_doctype(definition, include_system_fields=False)
    second = compile_doctype(copy.deepcopy(definition), include_system_fields=False)
    assert first.layout == second.layout
    assert first.ui_hash == second.ui_hash
    assert first.layout.tabs[0].sections[0].columns[0].children[0].form_component == \
        "TextInput"
    grid = first.layout.tabs[0].sections[0].columns[1].children[0]
    assert isinstance(grid, ChildGrid)
    assert grid.selection_only is True
    with pytest.raises(FrozenInstanceError):
        first.layout.tabs = ()


def test_layout_without_markers_gets_the_same_deterministic_form_shell():
    bundle = compile_doctype(_doctype("Module Def"))
    assert [tab.key for tab in bundle.layout.tabs] == ["main"]
    assert [section.key for section in bundle.layout.tabs[0].sections] == [
        "main_main"
    ]
    children = bundle.layout.tabs[0].sections[0].columns[0].children
    assert children[0].fieldname == "module_name"
    assert {child.fieldname for child in children} == {
        field.fieldname for field in bundle.fields
    }


def test_malformed_layout_fails_compilation():
    with pytest.raises(MetadataLayoutError, match="preceding section"):
        compile_doctype({
            "name": "Broken", "label": "Broken", "application": "Test",
            "fields": [{"fieldname": "orphan", "fieldtype": "Column Break"}],
        }, include_system_fields=False)


def test_dynamic_link_source_is_compiler_validated():
    with pytest.raises(FieldTypeError, match="unknown source"):
        compile_doctype({
            "name": "Reference", "label": "Reference", "application": "Test",
            "fields": [{
                "fieldname": "target", "fieldtype": "Dynamic Link",
                "dynamic_link_source": "missing_type",
            }],
        }, include_system_fields=False)
