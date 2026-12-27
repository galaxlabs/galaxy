"""Regression tests for v0.26.0 P1 cluster (BUG-022, 023, 024, 026, 029, 030)."""

from pathlib import Path

from starlette.requests import Request

from galaxy.core.worker import build_default_registry
from galaxy.web.resource_api import _exception_response

ROOT = Path(__file__).resolve().parents[1]


def _make_request() -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/resource/Book",
        "headers": [],
        "query_string": b"",
    }
    return Request(scope)


def test_bug_022_023_030_desk_pagination_and_safe_calendar_parsing():
    deskdata = (ROOT / "galaxy" / "web" / "deskdata.py").read_text(encoding="utf-8")
    assert "def list_page(" in deskdata
    assert '"offset": offset' in deskdata

    desk = (ROOT / "galaxy" / "web" / "desk.py").read_text(encoding="utf-8")
    assert "data.list_page(bundle, limit=req_limit, offset=req_offset)" in desk
    assert "except (TypeError, ValueError):" in desk
    assert "if not 1 <= cm <= 12:" in desk
    assert "if not 1900 <= cy <= 2100:" in desk


def test_bug_024_worker_registers_real_emitted_event_names():
    reg = build_default_registry()
    for ev in (
        "document.create", "document.created",
        "document.update", "document.updated",
        "document.delete", "document.deleted",
        "document.archive", "document.submit",
        "document.cancel", "document.amend",
    ):
        assert reg.get_event(ev) is not None, f"missing event handler for {ev}"


def test_bug_026_layout_preview_uses_external_csp_safe_js():
    html = (ROOT / "galaxy" / "web" / "templates" / "studio" / "doctype_layout_preview.html").read_text(encoding="utf-8")
    assert "<script src=\"/static/layout-preview.js" in html
    assert "addEventListener" not in html
    assert (ROOT / "galaxy" / "static" / "layout-preview.js").exists()


def test_bug_029_duplicate_name_returns_409_conflict():
    class UniqueViolation(Exception):
        sqlstate = "23505"

    resp = _exception_response(_make_request(), UniqueViolation("duplicate key value"))
    assert resp.status_code == 409
    assert b"DUPLICATE_NAME" in resp.body
