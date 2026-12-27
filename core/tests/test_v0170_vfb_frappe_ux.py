"""Tests for v0.17.0 Frappe 16-inspired Visual Form Builder UX."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_vfb_sidebar_tab_button_and_sorted_dropdowns():
    vfb = (ROOT / "static" / "visual-form-builder.js").read_text(encoding="utf-8")
    # Alphabetically sorted field type lists
    assert ".sort((a, b) => a.localeCompare(b))" in vfb
    # Non-layout quick-add list (no Tab/Section/Column Break inside Add field dropdown)
    assert "const DATA_FIELD_TYPES = ALL_FIELD_TYPES.filter((t) => !LAYOUT_TYPES.has(t));" in vfb
    assert "DATA_FIELD_TYPES.map" in vfb
    # Add Tab & Section actions live in the Properties Sidebar (Frappe 16 Sidebar.vue pattern)
    assert "vfb-sidebar-actions" in vfb
    assert "+ Add Tab" in vfb
    assert 'class="vfb-tab-add"' not in vfb
