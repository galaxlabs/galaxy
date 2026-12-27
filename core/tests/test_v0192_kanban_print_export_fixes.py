"""Regression tests for v0.19.2 Kanban 500, CSP Print/Reload, Print View MetaContext & export/import RBAC."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_kanban_uses_dict_key_not_items_method_and_no_inline_onclick():
    tpl = (ROOT / "web" / "templates" / "desk" / "records.html").read_text(encoding="utf-8")
    assert 'for rec in col["items"]' in tpl
    assert "for rec in col.items" not in tpl
    assert 'onclick="window.print()"' not in tpl
    assert 'onclick="window.location.reload()"' not in tpl
    assert "data-print-page" in tpl
    assert "data-reload-page" in tpl


def test_data_transfer_enforces_export_import_perms_and_metacontext():
    src = (ROOT / "web" / "data_transfer.py").read_text(encoding="utf-8")
    assert "MetaContext(" in src
    assert 'policy.authorize(ctx, "export", bundle)' in src
    assert 'policy.authorize(ctx, "import", bundle)' in src
    assert "meta.get_meta(doctype)" not in src
