"""Tests for v0.20.0 Stage 2 UI: Child table Edit modal, Insert/Duplicate, top Save & CSP-safe actions."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_child_table_row_modal_insert_duplicate():
    js = (ROOT / "static" / "desk-form.js").read_text(encoding="utf-8")
    assert "function openRowEditor(" in js
    assert "gx-row-editor-dialog" in js
    assert "data-expand-row" in js
    assert "data-insert-below" in js
    assert "data-duplicate-row" in js
    assert "data-toggle-metadata" in js
    assert "data-reload-page" in js

    ctl = (ROOT / "web" / "templates" / "desk" / "_controls.html").read_text(encoding="utf-8")
    assert "data-insert-below" in ctl
    assert "data-duplicate-row" in ctl


def test_record_form_top_save_hides_outline_on_single_section_and_no_inline_onclick():
    form = (ROOT / "web" / "templates" / "desk" / "record_form.html").read_text(encoding="utf-8")
    assert 'id="galaxy-record-form"' in form
    assert 'form="galaxy-record-form"' in form
    assert "total_sections > 1" in form
    assert "onclick=" not in form
