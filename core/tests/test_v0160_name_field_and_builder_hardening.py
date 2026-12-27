"""Regression tests for v0.16.0 DocType `name` field, reserved names & Builder hardening."""

from __future__ import annotations

from pathlib import Path

import pytest

from galaxy.core.loader import MetadataError, SYSTEM_FIELDS, validate_field_definition
from galaxy.model import customizations
from galaxy.model.field_type_registry import FieldTypeRegistry
from galaxy.model.meta_authoring_service import MetadataAuthoringService
from galaxy.model.meta_models import DocFieldDraft, DocTypeDraft

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_customizations_uses_canonical_system_fields():
    assert customizations.SYSTEM_FIELDS == SYSTEM_FIELDS
    assert not hasattr(customizations, "RESERVED_FIELDNAMES")
    assert "updated_at" not in customizations.SYSTEM_FIELDS
    assert "revision" in customizations.SYSTEM_FIELDS
    assert "parent_id" in customizations.SYSTEM_FIELDS


def test_loader_case_insensitive_reserved_and_name_constraints():
    reg = FieldTypeRegistry()
    # Case-insensitive reserved collision blocked
    with pytest.raises(MetadataError):
        validate_field_definition({"fieldname": "Owner", "fieldtype": "Data"}, reg)
    with pytest.raises(MetadataError):
        validate_field_definition({"fieldname": "ID", "fieldtype": "Data"}, reg)
    # Business identity `name` allowed as non-sensitive Data
    validate_field_definition({"fieldname": "name", "fieldtype": "Data"}, reg)
    # `name` as Int or sensitive blocked
    with pytest.raises(MetadataError, match="Data"):
        validate_field_definition({"fieldname": "name", "fieldtype": "Int"}, reg)
    with pytest.raises(MetadataError, match="sensitive"):
        validate_field_definition({"fieldname": "name", "fieldtype": "Data", "sensitive": True}, reg)


def test_meta_models_child_reserved_and_case_insensitive_duplicates():
    # Non-child DocType may declare `idx` (matches loader.py)
    DocTypeDraft.model_validate({
        "name": "Custom NonChild",
        "is_child": False,
        "fields": [{"fieldname": "idx", "fieldtype": "Int"}],
    })
    # Child DocType rejects `idx`
    with pytest.raises(ValueError, match="reserved child system field"):
        DocTypeDraft.model_validate({
            "name": "Custom Child",
            "is_child": True,
            "fields": [{"fieldname": "idx", "fieldtype": "Int"}],
        })
    # Case-insensitive duplicate blocked
    with pytest.raises(ValueError, match="duplicate fieldname"):
        DocTypeDraft.model_validate({
            "name": "Dup Test",
            "fields": [
                {"fieldname": "title", "fieldtype": "Data"},
                {"fieldname": "Title", "fieldtype": "Data"},
            ],
        })
    # `name` as non-Data blocked in DocTypeDraft
    with pytest.raises(ValueError, match="Data"):
        DocTypeDraft.model_validate({
            "name": "Bad Name",
            "fields": [{"fieldname": "name", "fieldtype": "Int"}],
        })


def test_visual_form_builder_scope_autoslug_and_record_form_lock():
    vfb = (ROOT / "static" / "visual-form-builder.js").read_text(encoding="utf-8")
    assert "const AUTO_FIELDNAME_RE" in vfb
    assert "slugifyFieldname" in vfb
    assert "data-vfb-name-note" in vfb
    assert "must have fieldtype Data" in vfb
    assert '"parentfield"' not in vfb
    assert "const RESERVED_FIELDNAMES = new Set([\n    \"id\", \"owner\"," in vfb

    dbj = (ROOT / "static" / "doctype-builder.js").read_text(encoding="utf-8")
    assert "TABULAR_RESERVED" in dbj
    assert "Invalid type for 'name'" in dbj

    form = (ROOT / "web" / "templates" / "desk" / "record_form.html").read_text(encoding="utf-8")
    assert "not doctype.business_name_mutable" in form


def test_docfield_draft_and_system_manager_perm_guard():
    # DocFieldDraft allows `idx` (not in ALWAYS_RESERVED) and rejects `Owner` (case-insensitive)
    DocFieldDraft(fieldname="idx", fieldtype="Int")
    with pytest.raises(ValueError):
        DocFieldDraft(fieldname="Owner", fieldtype="Data")

    # _guard_system_manager_perms fills missing and None keys, keeps explicit False
    rows = [
        {"role": "System Manager", "write": True, "read": None},
        {"role": "System Manager", "read": False, "write": True},
    ]
    MetadataAuthoringService._guard_system_manager_perms(rows)
    assert rows[0]["read"] is True
    assert rows[0]["create"] is True
    assert rows[0]["delete"] is True
    assert rows[1]["read"] is False
    assert rows[1]["create"] is True
