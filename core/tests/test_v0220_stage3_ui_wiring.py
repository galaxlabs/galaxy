"""Tests for v0.22.0 Stage 3 UI wiring (Submit/Cancel/Amend, Activity/Lifecycle, server pagination)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_record_form_lifecycle_and_timeline_ui():
    form = (ROOT / "web" / "templates" / "desk" / "record_form.html").read_text(encoding="utf-8")
    assert form.count("data-timeline-panel") == 1
    assert 'data-lifecycle-action="submit"' in form
    assert 'data-lifecycle-action="cancel"' in form
    assert 'data-lifecycle-action="amend"' in form
    assert "onclick=" not in form


def test_records_server_pagination_ui_and_desk_py():
    rec = (ROOT / "web" / "templates" / "desk" / "records.html").read_text(encoding="utf-8")
    desk = (ROOT / "web" / "desk.py").read_text(encoding="utf-8")
    assert "data-server-pagination" in rec
    assert "compute_pagination" in desk
    assert '"pagination": pagination' in desk
