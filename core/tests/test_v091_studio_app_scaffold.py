"""End-to-end test: creating an App/Module and scaffolding a DocType in Studio."""

from __future__ import annotations

from pathlib import Path

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def test_studio_create_app_and_scaffold_doctype_creates_folders(site_config):
    bootstrap_site(site_config)
    seed_administrator(site_config, "AdminPass123!")

    app = create_app(site_config, secret_key="test-secret-key-for-v091-scaffold-123456")
    client = TestClient(app, base_url=f"http://{site_config.site_name}")

    r_login = client.post(
        "/login",
        data={"username": "Administrator", "password": "AdminPass123!"},
        follow_redirects=False,
    )
    assert r_login.status_code in {302, 303}

    me = client.get("/api/v1/auth/me").json()
    headers = {"x-csrf-token": me["data"]["csrf_token"]}

    # 1. Create App -> auto-scaffolds folder tree
    r_app = client.post(
        "/api/v1/studio/apps",
        headers=headers,
        json={"action": "create_app", "label": "Nizam Library", "description": "Test library app"},
    )
    assert r_app.status_code == 201
    scaffold = r_app.json()["data"]["scaffold"]
    app_dir = Path(scaffold["app_dir"])
    assert (app_dir / "pyproject.toml").is_file()
    assert (app_dir / "nizam_library" / "app.json").is_file()
    assert (app_dir / "nizam_library" / "modules.txt").is_file()

    # 2. Scaffold an existing Core DocType via API
    r_dt = client.post(
        "/api/v1/studio/doctypes/scaffold",
        headers=headers,
        json={"doctype": "Role"},
    )
    assert r_dt.status_code == 201
    dt_dir = Path(r_dt.json()["data"]["doctype_dir"])
    assert (dt_dir / "role.json").is_file()
    assert (dt_dir / "role.py").is_file()
    assert (dt_dir / "role.js").is_file()
    assert (dt_dir / "test_role.py").is_file()
