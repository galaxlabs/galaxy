"""Regression tests for v0.19.3: P0 #2, #3, #5, #7b."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_p0_2_list_and_search_enforce_row_level_policy():
    src = (ROOT / "document" / "service.py").read_text(encoding="utf-8")
    assert 'self.policy.authorize(context, "read", bundle, document=doc)' in src
    assert 'self.policy.authorize(context, "read", bundle, document=r)' in src


def test_p0_3_loader_stores_actual_doctype_on_docperm():
    src = (ROOT / "core" / "loader.py").read_text(encoding="utf-8")
    assert 'doctype["name"] if collection == "permissions" else "DocType"' in src


def test_p0_5_report_uses_paginated_list_all_records():
    dd = (ROOT / "web" / "deskdata.py").read_text(encoding="utf-8")
    dk = (ROOT / "web" / "desk.py").read_text(encoding="utf-8")
    assert "def list_all_records(" in dd
    assert "data.list_all_records(bundle)" in dk


def test_p0_7b_disabled_user_session_invalidated():
    src = (ROOT / "web" / "context.py").read_text(encoding="utf-8")
    assert 'SELECT enabled FROM "__User" WHERE name = %s' in src
    assert "request.session.pop(SESSION_KEY, None)" in src
