"""Integration tests for Studio Permission Matrix page and CRUD API."""

from __future__ import annotations

import re

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def test_permission_matrix_crud_and_auth(site_config):
    result = bootstrap_site(site_config)
    assert result.ok, f"bootstrap failed: {result.error}"
    seed_administrator(site_config, password="Admin!12345")
    app = create_app(site_config, secret_key="test-secret")
    with TestClient(app, base_url=f"http://{site_config.site_key}") as client:
        # Anonymous denied
        anon = client.get("/studio/permissions", follow_redirects=False)
        assert anon.status_code in (303, 401, 403)
        anon_api = client.get("/api/v1/studio/permissions")
        assert anon_api.status_code in (401, 403)

        # Login as Administrator
        login = client.post(
            "/login",
            data={"username": "Administrator", "password": "Admin!12345"},
            follow_redirects=False,
        )
        assert login.status_code in (302, 303)

        page = client.get("/studio/permissions")
        assert page.status_code == 200
        assert "Permission Matrix" in page.text
        assert "data-permission-matrix" in page.text
        m = re.search(r'data-csrf-token="([^"]+)"', page.text)
        assert m, "missing CSRF token"
        csrf = m.group(1)
        headers = {"X-CSRF-Token": csrf}

        asset = client.get("/static/permission-matrix.js")
        assert asset.status_code == 200

        # Read matrix
        mat = client.get("/api/v1/studio/permissions")
        assert mat.status_code == 200
        payload = mat.json()["data"]
        assert "Module Def" in payload["doctypes"]

        # Create rule
        create = client.post(
            "/api/v1/studio/permissions",
            headers=headers,
            json={
                "action": "create",
                "doctype": "Module Def",
                "role": "Test Viewer",
                "permission_level": "read",
            },
        )
        assert create.status_code == 201
        rule = create.json()["data"]
        assert rule["parent_doctype"] == "Module Def"
        assert rule["role"] == "Test Viewer"
        assert rule["read"] is True
        assert rule["write"] is False

        # Duplicate blocked
        dup = client.post(
            "/api/v1/studio/permissions",
            headers=headers,
            json={
                "action": "create",
                "doctype": "Module Def",
                "role": "Test Viewer",
                "permission_level": "read",
            },
        )
        assert dup.status_code == 409

        # Invalid flag rejected
        bad = client.post(
            "/api/v1/studio/permissions",
            headers=headers,
            json={
                "action": "update",
                "id": rule["id"],
                "flags": {"not_a_flag": True},
            },
        )
        assert bad.status_code == 400

        # Update flags
        upd = client.post(
            "/api/v1/studio/permissions",
            headers=headers,
            json={
                "action": "update",
                "id": rule["id"],
                "flags": {"write": True, "export": True},
            },
        )
        assert upd.status_code == 200
        updated = upd.json()["data"]
        assert updated["write"] is True
        assert updated["export"] is True

        # Delete rule
        deleted = client.post(
            "/api/v1/studio/permissions",
            headers=headers,
            json={"action": "delete", "id": rule["id"]},
        )
        assert deleted.status_code == 200
        assert deleted.json()["data"]["deleted"] == rule["id"]
