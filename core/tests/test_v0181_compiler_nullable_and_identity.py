"""Regression tests for v0.18.1 compiler nullable/PK/UNIQUE identity invariants."""

from __future__ import annotations

from galaxy.model.compiler import compile_doctype


def test_optional_field_with_nullable_none_stays_nullable():
    bundle = compile_doctype(
        {"name": "Book Audit", "storage_mode": "table"},
        fields=[
            {"fieldname": "title", "label": "Title", "fieldtype": "Data", "required": True, "nullable": None, "idx": 1},
            {"fieldname": "author", "label": "Author", "fieldtype": "Data", "required": False, "nullable": None, "idx": 2},
            {"fieldname": "summary", "label": "Summary", "fieldtype": "Small Text", "required": False, "idx": 3},
        ],
    )
    fmap = bundle.field_map
    assert fmap["title"].nullable is False
    assert fmap["author"].nullable is True
    assert fmap["summary"].nullable is True


def test_system_id_and_name_are_not_null_unique_indexed():
    bundle = compile_doctype(
        {"name": "Note Audit", "storage_mode": "table"},
        fields=[
            {"fieldname": "name", "label": "Name", "fieldtype": "Data", "nullable": True, "unique": False, "idx": 1},
        ],
    )
    fmap = bundle.field_map
    assert fmap["id"].nullable is False and fmap["id"].unique is True and fmap["id"].indexed is True
    assert fmap["name"].nullable is False and fmap["name"].unique is True and fmap["name"].indexed is True
