"""Tests for v0.19.0 compact VFB UI, single-row tabs, and runtime API field enforcement."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_compact_vfb_cards_and_single_row_builder_tabs():
    css = (ROOT / "static" / "site.css").read_text(encoding="utf-8")
    assert "flex-wrap: nowrap;" in css
    assert "overflow-x: auto;" in css
    assert ".vfb-mini-input { display: none; }" in css
    assert "minmax(0, 1fr) 290px" in css
    base = (ROOT / "web" / "templates" / "base.html").read_text(encoding="utf-8")
    assert "site.css?v=20261227s" in base


def test_resource_api_enforces_resolve_allowed_api_fields():
    src = (ROOT / "web" / "resource_api.py").read_text(encoding="utf-8")
    assert "resolve_allowed_api_fields" in src
    assert "readable & api_allowed" in src
