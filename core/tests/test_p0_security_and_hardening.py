"""Regression tests for v0.6.21 P0 security, wiring, and frontend hardening fixes."""

from __future__ import annotations

import ast
import re
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.applications import Starlette
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import Request
from starlette.responses import RedirectResponse
from starlette.routing import Route
from starlette.testclient import TestClient

import galaxy
from galaxy.config import SecretKeyError, SiteConfig
from galaxy.model.compiler import compile_doctype
from galaxy.model.lifecycle import LifecycleHookError
from galaxy.web import create_app
from galaxy.web import resource_api
from galaxy.web import setup as setup_mod

CORE_ROOT = Path(__file__).resolve().parent.parent


def test_version_single_source_matches_pyproject():
    pyproject = tomllib.loads((CORE_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert galaxy.__version__ == pyproject["project"]["version"]
    assert galaxy.__version__ == "0.6.21"


def test_sensitive_fields_excluded_from_compiled_readable_fields():
    bundle = compile_doctype(
        {"name": "Credential Vault", "storage_mode": "table"},
        fields=[
            {"fieldname": "title", "fieldtype": "Data", "idx": 1},
            {"fieldname": "api_secret", "fieldtype": "Secret", "idx": 2},
            {"fieldname": "private_hash", "fieldtype": "Data", "sensitive": True, "idx": 3},
        ],
    )
    assert "title" in bundle.readable_fields
    assert "api_secret" not in bundle.readable_fields
    assert "private_hash" not in bundle.readable_fields


def test_lifecycle_hook_error_maps_to_422():
    req = SimpleNamespace(state=SimpleNamespace(galaxy_request_id="req-123"), headers={})
    resp = resource_api._exception_response(req, LifecycleHookError("blocked by hook"))
    assert resp.status_code == 422
    assert b"LIFECYCLE_VALIDATION_ERROR" in resp.body


def test_studio_has_single_mutate_ops_console_definition():
    src = (CORE_ROOT / "galaxy" / "web" / "studio.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    defs = [
        node.lineno
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "mutate_ops_console"
    ]
    assert len(defs) == 1, f"Expected 1 mutate_ops_console definition, found at lines {defs}"


def test_create_app_rejects_default_secret_in_production(tmp_path: Path):
    cfg = SiteConfig(
        site_name="prod.example.com",
        path=tmp_path / "prod.example.com" / "site_config.json",
        db_name="galaxy_prod",
        environment="server",
        raw={"production_mode": True},
    )
    with pytest.raises(SecretKeyError):
        create_app(cfg)
    with pytest.raises(SecretKeyError):
        create_app(cfg, secret_key="short")
    app = create_app(cfg, secret_key="a-very-strong-production-secret-key-32+")
    assert app is not None


def test_security_headers_present_on_responses(tmp_path: Path):
    cfg = SiteConfig(
        site_name="headers.local",
        path=tmp_path / "headers.local" / "site_config.json",
        db_name="galaxy_headers",
    )
    app = create_app(cfg, secret_key="test-secret-headers-123456")
    with TestClient(app, base_url="http://headers.local") as client:
        resp = client.get("/login")
        assert resp.status_code == 200
        assert resp.headers.get("x-content-type-options") == "nosniff"
        assert resp.headers.get("x-frame-options") == "DENY"
        assert resp.headers.get("referrer-policy") == "same-origin"
        assert "object-src 'none'" in resp.headers.get("content-security-policy", "")


def test_setup_requires_administrator_and_resolves_cfg_path(tmp_path: Path):
    site_dir = tmp_path / "my.site"
    site_dir.mkdir()

    async def login_non_admin(request: Request):
        request.session["galaxy_user"] = "ordinary-user"
        return RedirectResponse("/", status_code=303)

    app = Starlette(routes=[
        Route("/login-user", login_non_admin, methods=["POST"]),
        Route("/setup", setup_mod.setup_page, methods=["GET"]),
        Route("/setup", setup_mod.setup_save, methods=["POST"]),
    ])
    app.add_middleware(SessionMiddleware, secret_key="test-secret")
    app.state.cfg = SimpleNamespace(
        site_key="my.site",
        path=site_dir / "site_config.json",
    )
    client = TestClient(app, follow_redirects=False)
    client.post("/login-user")
    assert client.get("/setup").status_code == 403
    assert client.post("/setup", data={"language": "ur"}).status_code == 403


def test_frontend_static_js_no_unsafe_innerhtml_and_supports_field_shell():
    cmd_js = (CORE_ROOT / "galaxy" / "static" / "command-palette.js").read_text(encoding="utf-8")
    assert "item.innerHTML" not in cmd_js
    assert 'setAttribute("role", "option")' in cmd_js

    builder_js = (CORE_ROOT / "galaxy" / "static" / "doctype-builder.js").read_text(encoding="utf-8")
    assert "guidance.innerHTML" not in builder_js

    form_js = (CORE_ROOT / "galaxy" / "static" / "galaxy-form.js").read_text(encoding="utf-8")
    assert "header.innerHTML" not in form_js

    events_js = (CORE_ROOT / "galaxy" / "static" / "galaxy-form-events.js").read_text(encoding="utf-8")
    assert "data-field-shell" in events_js
    assert "evalAstNode" in events_js
    assert "window.alert" not in events_js


def test_live_resource_api_hides_password_hash_and_login_rate_limits(site_config):
    from galaxy.bootstrap.site import bootstrap_site
    from galaxy.web.auth import seed_administrator

    res = bootstrap_site(site_config)
    assert res.ok, res.error
    seed_administrator(site_config, password="Admin!12345")

    app = create_app(site_config, secret_key="test-secret-p0-live-123456")
    with TestClient(app, base_url=f"http://{site_config.site_key}") as client:
        # Verify login rate limiting after 10 failures
        for _ in range(10):
            r = client.post(
                "/login",
                data={"username": "Administrator", "password": "wrong-password"},
                follow_redirects=False,
            )
            assert r.status_code == 401
        blocked = client.post(
            "/login",
            data={"username": "Administrator", "password": "wrong-password"},
            follow_redirects=False,
        )
        assert blocked.status_code == 429

        # Fresh user login succeeds (clearing rate limit for other user or fresh app)
        app.state.login_failure_rates.clear()
        ok_login = client.post(
            "/login",
            data={"username": "Administrator", "password": "Admin!12345"},
            follow_redirects=False,
        )
        assert ok_login.status_code == 303

        # Verify /api/v1/resource/User does NOT leak password_hash
        users_resp = client.get("/api/v1/resource/User")
        assert users_resp.status_code == 200, users_resp.text
        rows = users_resp.json()["data"]
        assert rows, "Administrator row should be returned"
        for row in rows:
            assert "password_hash" not in row

        # Filtering or sorting by sensitive field must be rejected (422)
        filt = client.get('/api/v1/resource/User?filters={"password_hash":"x"}')
        assert filt.status_code == 422
        srt = client.get("/api/v1/resource/User?sort=password_hash")
        assert srt.status_code == 422
