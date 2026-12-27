"""Regression guard ensuring site.css uses CSS logical properties for true RTL support."""

from __future__ import annotations

import re
from pathlib import Path

CSS_PATH = Path(__file__).resolve().parent.parent / "galaxy" / "static" / "site.css"
BASE_HTML = Path(__file__).resolve().parent.parent / "galaxy" / "web" / "templates" / "base.html"


def test_site_css_uses_logical_inline_properties_for_rtl():
    css = CSS_PATH.read_text(encoding="utf-8")
    forbidden = [
        r"\bmargin-left\s*:",
        r"\bmargin-right\s*:",
        r"\bpadding-left\s*:",
        r"\bpadding-right\s*:",
        r"\bborder-left\s*:",
        r"\bborder-right\s*:",
        r"\btext-align\s*:\s*left\b",
        r"\btext-align\s*:\s*right\b",
    ]
    for pattern in forbidden:
        assert not re.search(pattern, css), f"Found physical RTL-breaking CSS: {pattern}"
    assert "margin-inline-start:" in css or "padding-inline-start:" in css


def test_base_html_supports_rtl_dir_attribute():
    html = BASE_HTML.read_text(encoding="utf-8")
    assert 'dir="' in html
    assert "'rtl'" in html
