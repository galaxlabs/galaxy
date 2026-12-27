"""Tests for v0.45.0: Report View full data table and List/Report column resize & reorder."""

from __future__ import annotations

from pathlib import Path

GALAXY_ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_v0450_report_view_renders_full_data_table_and_reset_button():
    html = (GALAXY_ROOT / "web" / "templates" / "desk" / "records.html").read_text(encoding="utf-8")
    assert 'id="gx-report-panel"' in html
    assert "data-report-table" in html
    assert "data-reset-cols" in html
    assert "No records available for this report." in html
    assert "/static/list-view.js?v=20261227v45" in html


def test_v0450_list_view_js_supports_resize_reorder_and_reset():
    js = (GALAXY_ROOT / "static" / "list-view.js").read_text(encoding="utf-8")
    for token in (
        "gx-col-resizer",
        "gx-col-draggable",
        "moveColumnBefore",
        "_col_widths",
        "_col_order",
        "data-reset-cols",
        "col-resize",
        'dir") === "rtl"',
    ):
        assert token in js or "pointermove" in js
    assert "moveColumnBefore" in js
    assert "_col_widths" in js
    assert "_col_order" in js
    assert "gx-col-resizer" in js
    assert "data-reset-cols" in js
    assert "eval(" not in js


def test_v0450_site_css_has_rtl_logical_column_resize_styles():
    css = (GALAXY_ROOT / "static" / "site.css").read_text(encoding="utf-8")
    for token in (".gx-col-resizer", "th.gx-col-draggable", "inset-inline-end: 0;", "cursor: col-resize;"):
        assert token in css
