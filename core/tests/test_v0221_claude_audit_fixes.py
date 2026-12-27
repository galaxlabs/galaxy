"""Regression tests for v0.22.1 fixes from Claude's live audit."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from galaxy.document.policy import RoleBasedAuthorizationPolicy

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_doc_value_reads_from_document_data():
    doc = SimpleNamespace(id="123", name="REC-1", data={"owner": "bilal", "status": "Open"})
    assert RoleBasedAuthorizationPolicy._doc_value(doc, "owner") == "bilal"
    assert RoleBasedAuthorizationPolicy._doc_value(doc, "status") == "Open"
    assert RoleBasedAuthorizationPolicy._doc_value(doc, "name") == "REC-1"
    assert RoleBasedAuthorizationPolicy._doc_value({"owner": "ali"}, "owner") == "ali"


def test_records_has_no_inline_script_and_list_view_handles_actions():
    tpl = (ROOT / "web" / "templates" / "desk" / "records.html").read_text(encoding="utf-8")
    js = (ROOT / "static" / "list-view.js").read_text(encoding="utf-8")
    assert "<script>" not in tpl
    assert "data-open-kanban-dialog" in js
    assert "data-print-page" in js
    assert "data-reload-page" in js


def test_private_files_fail_closed_and_form_has_dirty_guard():
    files_py = (ROOT / "web" / "files.py").read_text(encoding="utf-8")
    assert "if not meta_path.is_file():" in files_py
    assert "if not owner or viewer != owner:" in files_py
    df_js = (ROOT / "static" / "desk-form.js").read_text(encoding="utf-8")
    assert "beforeunload" in df_js
    assert "Saving..." in df_js
    assert 'e.key.toLowerCase() === "s"' in df_js
