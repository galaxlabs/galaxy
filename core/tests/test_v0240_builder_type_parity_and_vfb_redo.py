"""Regression tests for v0.24.0: DocType Builder type parity, visible behavior options, and VFB Redo."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDIO_PY = ROOT / "galaxy" / "web" / "studio.py"
BUILDER_HTML = ROOT / "galaxy" / "web" / "templates" / "studio" / "doctype_builder.html"
BUILDER_JS = ROOT / "galaxy" / "static" / "doctype-builder.js"
QUICK_HTML = ROOT / "galaxy" / "web" / "templates" / "studio" / "doctype_quick_entry.html"
QUICK_JS = ROOT / "galaxy" / "static" / "doctype-quick-entry.js"
VFB_JS = ROOT / "galaxy" / "static" / "visual-form-builder.js"


def test_builder_tabs_expose_type_and_behavior_under_settings_without_duplicates():
    src = STUDIO_PY.read_text(encoding="utf-8")
    # type_behavior and behavior must be in settings tab so new DocType drafts see them immediately
    settings_block = src.split('"key": "settings"')[1].split('"key": "fields"')[0]
    for field in (
        "storage_mode",
        "is_child",
        "is_single",
        "is_tree",
        "is_submittable",
        "allow_amend",
        "allow_import",
        "allow_export",
        "quick_entry",
        "track_changes",
    ):
        assert f'"{field}"' in settings_block, f"{field} missing from settings tab"

    connections_block = src.split('"key": "connections"')[1].split("BUILDER_GRID_FIELDS")[0]
    for moved in ("storage_mode", "is_child", "is_single", "is_tree", "is_submittable", "allow_amend"):
        assert f'"{moved}"' not in connections_block, f"{moved} duplicated in connections tab"


def test_builder_html_has_mode_banner_uncollapsed_behavior_and_redo_button():
    html = BUILDER_HTML.read_text(encoding="utf-8")
    assert "data-builder-type-mode" in html
    assert "data-vfb-redo" in html
    assert "'behavior'" not in html.split("collapsed_sections = ")[1].splitlines()[0]
    assert "-240" in html


def test_builder_js_syncs_type_options_matching_quick_entry():
    js = BUILDER_JS.read_text(encoding="utf-8")
    assert "function syncTypeOptions()" in js
    assert "setPropVisible" in js
    assert "data-builder-type-mode" in js
    for prop in ("is_child", "is_single", "is_tree", "is_submittable", "allow_amend", "allow_import", "allow_export", "title_field"):
        assert prop in js, f"{prop} not handled in builder syncTypeOptions"


def test_quick_entry_exposes_import_export_and_amend():
    html = QUICK_HTML.read_text(encoding="utf-8")
    js = QUICK_JS.read_text(encoding="utf-8")
    for name in ("allow_import", "allow_export", "allow_amend"):
        assert f'name="{name}"' in html
        assert name in js
    assert "20261227r" in html


def test_vfb_supports_redo_and_keyboard_shortcuts():
    js = VFB_JS.read_text(encoding="utf-8")
    assert "let redoStack = [];" in js
    assert "function performUndo()" in js
    assert "function performRedo()" in js
    assert "[data-vfb-redo]" in js
    assert 'event.shiftKey' in js
    assert 'key === "y"' in js
