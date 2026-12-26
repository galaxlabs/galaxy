"""Tests for galaxy.ui.form.on event registry and declarative rules engine."""

from __future__ import annotations

from pathlib import Path

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def test_galaxy_form_events_served_and_safe(site_config):
    js_path = (
        Path(__file__).resolve().parent.parent
        / "galaxy"
        / "static"
        / "galaxy-form-events.js"
    )
    assert js_path.exists()
    code = js_path.read_text(encoding="utf-8")
    # Strict security invariant: no unsafe eval / Function constructor
    assert "eval(" not in code
    assert "new Function" not in code
    assert "root.ui.form.on = register" in code
    assert "data-depends-on" in code
    assert "data-mandatory-depends-on" in code
    assert "data-readonly-depends-on" in code
    assert "data-fetch-from" in code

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
        dash = client.get("/")
        assert "/static/galaxy-form-events.js" in dash.text
        asset = client.get("/static/galaxy-form-events.js")
        assert asset.status_code == 200
