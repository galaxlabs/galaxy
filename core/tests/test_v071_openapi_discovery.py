"""Tests for v0.7.1 OpenAPI 3.1 self-describing API discovery."""

from __future__ import annotations

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def test_openapi_requires_auth_and_excludes_sensitive_fields(site_config):
    bootstrap_site(site_config)
    seed_administrator(site_config, "AdminPass123!")

    app = create_app(site_config, secret_key="test-secret-key-for-v071-openapi-123456")
    client = TestClient(app, base_url=f"http://{site_config.site_name}")

    # Unauthenticated rejected
    assert client.get("/api/v1/openapi.json").status_code == 401

    # Authenticated returns OpenAPI 3.1 spec
    r_login = client.post(
        "/login",
        data={"username": "Administrator", "password": "AdminPass123!"},
        follow_redirects=False,
    )
    assert r_login.status_code in {302, 303}

    resp = client.get("/api/v1/openapi.json")
    assert resp.status_code == 200
    spec = resp.json()
    assert spec["openapi"] == "3.1.0"
    assert "/api/v1/auth/me" in spec["paths"]
    assert "/api/v1/files/upload" in spec["paths"]
    assert "/api/v1/resource/DocType" in spec["paths"]
    assert "User" in spec["components"]["schemas"]
    # Sensitive password_hash MUST never appear in OpenAPI schema
    user_props = spec["components"]["schemas"]["User"]["properties"]
    assert "password_hash" not in user_props
