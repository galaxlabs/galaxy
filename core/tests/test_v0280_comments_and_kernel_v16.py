"""Regression tests for v0.28.0: Kernel v16 __Comment table, Frappe 16 DocType flags & Comments UI."""

from pathlib import Path

from galaxy.bootstrap.kernel import KERNEL_MIGRATIONS

ROOT = Path(__file__).resolve().parents[1]


def test_kernel_v16_creates_comment_table_and_doctype_flags():
    versions = [v for v, _, _ in KERNEL_MIGRATIONS]
    assert max(versions) >= 16
    v16_sql = next(sql for v, _, sql in KERNEL_MIGRATIONS if v == 16)
    assert 'CREATE TABLE IF NOT EXISTS "__Comment"' in v16_sql
    for col in ("user_cannot_create", "allow_copy", "allow_rename", "is_virtual"):
        assert f"ADD COLUMN IF NOT EXISTS {col}" in v16_sql


def test_loader_persists_new_doctype_flags():
    src = (ROOT / "galaxy" / "core" / "loader.py").read_text(encoding="utf-8")
    for col in ("user_cannot_create", "allow_copy", "allow_rename", "is_virtual"):
        assert f'"{col}":' in src


def test_comments_api_routes_and_panel_wired():
    init_py = (ROOT / "galaxy" / "web" / "__init__.py").read_text(encoding="utf-8")
    assert "comments.list_comments" in init_py
    assert "comments.create_comment" in init_py
    assert "comments.delete_comment" in init_py

    comments_py = (ROOT / "galaxy" / "web" / "comments.py").read_text(encoding="utf-8")
    assert "_guard(request, mutate=True)" in comments_py
    assert "service.get(context, doctype, identity)" in comments_py

    form_html = (ROOT / "galaxy" / "web" / "templates" / "desk" / "record_form.html").read_text(encoding="utf-8")
    assert "data-comments-panel" in form_html
    assert "data-comment-submit" in form_html

    form_js = (ROOT / "galaxy" / "static" / "desk-form.js").read_text(encoding="utf-8")
    assert "/api/v1/comments/" in form_js
    assert "textContent" in form_js
