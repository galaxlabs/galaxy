"""Focused tests for the Frappe 16-inspired Visual Form Builder UI shell."""

from __future__ import annotations

from pathlib import Path

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def test_visual_form_builder_shell_and_assets(site_config):
    js_path = (
        Path(__file__).resolve().parent.parent
        / "galaxy"
        / "static"
        / "visual-form-builder.js"
    )
    assert js_path.exists()
    content = js_path.read_text(encoding="utf-8")
    assert "data-vfb-palette-type" in content
    assert "data-vfb-drop-index" in content
    assert "window.GalaxyBuilder" in content

    result = bootstrap_site(site_config)
    assert result.ok, f"bootstrap failed: {result.error}"
    seed_administrator(site_config, password="Admin!12345")
    app = create_app(site_config, secret_key="test-secret")
    with TestClient(app, base_url=f"http://{site_config.site_key}") as client:
        login = client.post(
            "/login",
            data={"username": "Administrator", "password": "Admin!12345"},
            follow_redirects=False,
        )
        assert login.status_code in (302, 303)

        page = client.get("/studio/doctypes/Module%20Def")
        assert page.status_code == 200
        assert 'id="builder-section-form-preview"' in page.text
        assert "data-visual-form-builder" in page.text
        assert "data-vfb-palette-body" in page.text
        assert "data-vfb-canvas-body" in page.text
        assert "data-vfb-inspector-body" in page.text
        assert "/static/visual-form-builder.js" in page.text
        assert "Visual Form Builder" in page.text

        asset = client.get("/static/visual-form-builder.js")
        assert asset.status_code == 200
