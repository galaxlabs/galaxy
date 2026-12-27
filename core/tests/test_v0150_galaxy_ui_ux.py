"""Regression tests for v0.15.0 Galaxy UI polish, direct DocType nav, menus & Kanban dialog."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_galaxy_ui_tokens_replaced_espresso():
    base = (ROOT / "web" / "templates" / "base.html").read_text(encoding="utf-8")
    css = (ROOT / "static" / "site.css").read_text(encoding="utf-8")
    assert "gx-espresso-" not in base
    assert "gx-espresso-" not in css
    assert "gx-ui-bar" in base
    assert "gx-ui-sidebar" in base
    assert "--gx-radius" in css
    assert ".gx-meta-toggle" in css
    assert ".gx-dropdown-menu" in css
    assert ".gx-dialog" in css


def test_records_view_menus_kanban_dialog_and_direct_doctype_nav():
    tpl = (ROOT / "web" / "templates" / "desk" / "records.html").read_text(encoding="utf-8")
    assert "data-view-menu" in tpl
    assert "data-view-actions" in tpl
    assert "Export CSV" in tpl
    assert "Export JSON" in tpl
    assert 'id="gx-kanban-dialog"' in tpl
    assert "data-open-kanban-dialog" in tpl
    assert "No <strong>Select</strong> field exists" in tpl
    assert 'href="/studio/doctypes/{{ doctype.name|urlencode }}"' in tpl
    assert 'href="/studio/doctypes/{{ record.name|urlencode }}"' in tpl


def test_record_form_and_builder_collapsible_metadata_and_menus():
    form = (ROOT / "web" / "templates" / "desk" / "record_form.html").read_text(encoding="utf-8")
    builder = (ROOT / "web" / "templates" / "studio" / "doctype_builder.html").read_text(encoding="utf-8")
    assert '<details class="gx-meta-toggle" data-meta-toggle>' in form
    assert '<details class="gx-meta-toggle" data-meta-toggle open>' not in form
    assert "data-form-menu" in form
    assert "data-form-actions" in form
    assert "Edit DocType" in form
    assert "Print (RTL)" in form
    assert '<details class="gx-meta-toggle" data-meta-toggle>' in builder
    assert '<details class="gx-meta-toggle" data-meta-toggle open>' not in builder
