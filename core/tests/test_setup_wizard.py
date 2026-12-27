"""Tests for first-run Setup Wizard (`/setup`) template and persistence."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

from starlette.applications import Starlette
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import Request
from starlette.responses import RedirectResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from galaxy.web import setup as setup_mod


def _make_test_app(site_dir: Path) -> Starlette:
    async def fake_login(request: Request):
        request.session["galaxy_user"] = "Administrator"
        return RedirectResponse("/", status_code=303)

    app = Starlette(routes=[
        Route("/fake-login", fake_login, methods=["POST"]),
        Route("/setup", setup_mod.setup_page, methods=["GET"]),
        Route("/setup", setup_mod.setup_save, methods=["POST"]),
    ])
    app.add_middleware(SessionMiddleware, secret_key="test-secret")
    app.state.cfg = SimpleNamespace(site="test.local", site_dir=site_dir)
    return app


def test_setup_requires_authentication(tmp_path: Path):
    client = TestClient(_make_test_app(tmp_path), follow_redirects=False)
    r = client.get("/setup")
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_setup_saves_rtl_language_and_regional_defaults(tmp_path: Path):
    client = TestClient(_make_test_app(tmp_path), follow_redirects=False)
    client.post("/fake-login")

    page = client.get("/setup")
    assert page.status_code == 200
    assert "Setup Wizard" in page.text
    assert "اردو" in page.text
    csrf_match = re.search(r'name="_csrf"\s+value="([^"]+)"', page.text)
    assert csrf_match, "Setup form must include a hidden _csrf token"
    csrf = csrf_match.group(1)

    # Missing CSRF is rejected
    bad_csrf = client.post("/setup", data={"language": "ur"})
    assert bad_csrf.status_code == 403

    save = client.post("/setup", data={
        "_csrf": csrf,
        "language": "ur",
        "country": "Pakistan",
        "timezone": "Asia/Karachi",
        "currency": "PKR",
        "organization_name": "Maktaba Ilmia",
        "full_name": "Administrator",
    })
    assert save.status_code == 303
    assert save.headers["location"] == "/setup?saved=1"

    saved_file = tmp_path / "setup_settings.json"
    assert saved_file.is_file()
    data = json.loads(saved_file.read_text(encoding="utf-8"))
    assert data["language"] == "ur"
    assert data["direction"] == "rtl"
    assert data["country"] == "Pakistan"
    assert data["currency"] == "PKR"
    assert data["organization_name"] == "Maktaba Ilmia"
    assert data["completed"] is True

    # One-time completion lock prevents overwriting after completed=True
    resave = client.post("/setup", data={"_csrf": csrf, "language": "en"})
    assert resave.status_code == 403
