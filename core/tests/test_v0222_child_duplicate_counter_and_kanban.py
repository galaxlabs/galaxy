"""Tests for v0.22.2 fixes: child row duplicate Select preservation, live count & Kanban full load."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_desk_form_duplicate_preserves_select_and_updates_entry_count():
    js = (ROOT / "static" / "desk-form.js").read_text(encoding="utf-8")
    assert "dst.selectedIndex = src.selectedIndex;" in js
    assert "entry" in js and "entries" in js
    assert "grid.querySelector(\".child-grid-head p\")" in js


def test_kanban_uses_list_all_records_not_200_cap():
    desk = (ROOT / "web" / "desk.py").read_text(encoding="utf-8")
    assert "all_kanban_records" in desk
    assert "data.list_all_records(bundle, max_rows=5000)" in desk
