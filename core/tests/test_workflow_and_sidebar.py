"""Integration tests for Collapsible Sidebar and Visual Workflow Designer."""

from __future__ import annotations

import re

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def test_sidebar_and_workflow_designer_crud(site_config):
    result = bootstrap_site(site_config)
    assert result.ok, f"bootstrap failed: {result.error}"
    seed_administrator(site_config, password="Admin!12345")
    app = create_app(site_config, secret_key="test-secret")
    with TestClient(app, base_url=f"http://{site_config.site_key}") as client:
        # Anonymous blocked
        assert client.get("/studio/workflows", follow_redirects=False).status_code in (303, 401, 403)
        assert client.get("/api/v1/studio/workflows").status_code in (401, 403)

        # Login
        login = client.post(
            "/login",
            data={"username": "Administrator", "password": "Admin!12345"},
            follow_redirects=False,
        )
        assert login.status_code in (302, 303)

        # Sidebar appears on dashboard with links to all 3 Studio pillars
        dash = client.get("/")
        assert dash.status_code == 200
        assert "data-galaxy-shell" in dash.text
        assert "data-sidebar-toggle" in dash.text
        assert "/studio/permissions" in dash.text
        assert "/studio/workflows" in dash.text
        assert "/static/sidebar.js" in dash.text
        assert client.get("/static/sidebar.js").status_code == 200

        # Workflow Designer page & asset
        page = client.get("/studio/workflows")
        assert page.status_code == 200
        assert "Visual Workflow Designer" in page.text
        m = re.search(r'data-csrf-token="([^"]+)"', page.text)
        assert m, "missing CSRF token"
        headers = {"X-CSRF-Token": m.group(1)}
        assert client.get("/static/workflow-designer.js").status_code == 200

        # Read API
        wf = client.get("/api/v1/studio/workflows")
        assert wf.status_code == 200
        assert "Module Def" in wf.json()["data"]["doctypes"]

        # Create -> Update -> Delete state
        created = client.post(
            "/api/v1/studio/workflows",
            headers=headers,
            json={
                "action": "create",
                "doctype": "Module Def",
                "state": "pending_review",
                "label": "Pending Review",
                "color": "amber",
                "target_docstatus": 0,
                "is_initial": True,
                "is_terminal": False,
            },
        )
        assert created.status_code == 201
        st = created.json()["data"]
        assert st["state"] == "pending_review"
        assert st["color"] == "amber"
        assert st["is_initial"] is True

        upd = client.post(
            "/api/v1/studio/workflows",
            headers=headers,
            json={
                "action": "update",
                "id": st["id"],
                "state": "approved",
                "label": "Approved",
                "color": "emerald",
                "target_docstatus": 1,
                "is_initial": False,
                "is_terminal": True,
            },
        )
        assert upd.status_code == 200
        assert upd.json()["data"]["label"] == "Approved"
        assert upd.json()["data"]["target_docstatus"] == 1
        assert upd.json()["data"]["is_terminal"] is True

        deleted = client.post(
            "/api/v1/studio/workflows",
            headers=headers,
            json={"action": "delete", "id": st["id"]},
        )
        assert deleted.status_code == 200
        assert deleted.json()["data"]["deleted"] == st["id"]
