"""Tests for v0.40.0 Frappe 16-inspired Desk & Public UI upgrades."""

from __future__ import annotations

from pathlib import Path

from galaxy.core.i18n import is_rtl, translate
from galaxy.core.workspace import (
    NumberCard,
    WorkspaceDefinition,
    WorkspaceShortcut,
    filter_workspace_for_roles,
)

GALAXY_ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_v0400_i18n_expanded_urdu_catalog():
    assert is_rtl("ur") is True
    assert is_rtl("en") is False
    expected = {
        "Workspace": "ورک اسپیس",
        "Records": "ریکارڈز",
        "DocTypes": "ڈاک ٹائپس",
        "Query Reports": "کوئری رپورٹس",
        "Notifications": "اطلاعات",
        "Toggle theme": "تھیم تبدیل کریں",
        "Dashboard": "ڈیش بورڈ",
        "Quick access": "فوری رسائی",
        "No new notifications": "کوئی نئی اطلاع نہیں",
    }
    for key, ur_val in expected.items():
        assert translate(key, "ur") == ur_val
        assert translate(key, "en") == key


def test_v0400_galaxy_ui_shared_library_present():
    js = (GALAXY_ROOT / "static" / "galaxy-ui.js").read_text(encoding="utf-8")
    assert "window.galaxy.ui" in js
    for api in ("toast", "dialog: openDialog", "confirm: confirmDialog", "toggleTheme", "applyTheme"):
        assert api in js
    assert "eval(" not in js
    assert "innerHTML" not in js


def test_v0400_base_template_wires_desk_and_public_controls():
    base = (GALAXY_ROOT / "web" / "templates" / "base.html").read_text(encoding="utf-8")
    assert "data-theme-toggle" in base
    assert "data-notif-toggle" in base
    assert "data-notif-panel" in base
    assert 'href="/studio/reports"' in base
    assert "/static/galaxy-ui.js?v=20261227v40" in base
    assert "t('Workspace')" in base
    assert "t('Query Reports')" in base
    assert "t('Notifications')" in base


def test_v0400_workspace_shortcut_role_filtering():
    ws = WorkspaceDefinition(
        name="home",
        module="Core",
        title="Home",
        cards=(NumberCard("doctypes", "DocTypes", "DocType"),),
        shortcuts=(
            WorkspaceShortcut("Browse DocTypes", "/records"),
            WorkspaceShortcut("Query Reports", "/studio/reports", ("System Manager", "Administrator")),
        ),
    )
    basic = filter_workspace_for_roles(ws, ("User",))
    admin = filter_workspace_for_roles(ws, ("Administrator",))
    assert [s.href for s in basic.shortcuts] == ["/records"]
    assert [s.href for s in admin.shortcuts] == ["/records", "/studio/reports"]


def test_v0400_site_css_has_dark_and_shared_ui_styles():
    css = (GALAXY_ROOT / "static" / "site.css").read_text(encoding="utf-8")
    for token in ('.gx-toast-stack', '.gx-notif-panel', '.gx-ui-dialog', ':root[data-theme="dark"] .gx-ui-bar'):
        assert token in css
