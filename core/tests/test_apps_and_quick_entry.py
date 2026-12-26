"""Tests for /studio/apps (Apps & Modules) and Form-first DocType Builder UX."""

from __future__ import annotations

import re

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def test_apps_modules_and_form_first_builder(site_config):
    result = bootstrap_site(site_config)
    assert result.ok, result.error
    seed_administrator(site_config, password="Admin!12345")

    app = create_app(site_config, secret_key="test-secret-apps")
    with TestClient(app, base_url=f"http://{site_config.site_key}") as client:
        assert client.get("/studio/apps", follow_redirects=False).status_code in (303, 401, 403)
        login = client.post(
            "/login",
            data={"username": "Administrator", "password": "Admin!12345"},
            follow_redirects=False,
        )
        assert login.status_code in (302, 303)

        # /studio/apps page & static JS
        page = client.get("/studio/apps")
        assert page.status_code == 200
        assert "Apps &amp; Modules" in page.text
        assert client.get("/static/apps-modules.js").status_code == 200
        csrf = re.search(r'data-csrf-token="([^"]+)"', page.text).group(1)

        # Create a new App (auto-creates matching default Module)
        res = client.post(
            "/api/v1/studio/apps",
            headers={"X-CSRF-Token": csrf},
            json={"action": "create_app", "label": "Maktaba Ilmia", "version": "0.1.0", "publisher": "GalaxyLab"},
        )
        assert res.status_code == 201, res.text
        assert res.json()["data"]["default_module"] == "Maktaba Ilmia"

        # Create a second Module inside that App
        mod = client.post(
            "/api/v1/studio/apps",
            headers={"X-CSRF-Token": csrf},
            json={"action": "create_module", "application": "Maktaba Ilmia", "module_name": "Catalog"},
        )
        assert mod.status_code == 201, mod.text

        # Quick Entry shows new App, Modules, link to /studio/apps, and Title Field
        qe = client.get("/studio/doctypes/new")
        assert qe.status_code == 200
        assert "Maktaba Ilmia" in qe.text
        assert "Catalog" in qe.text
        assert "/studio/apps" in qe.text
        assert 'name="title_field"' in qe.text

        # Save a new draft and verify Form tab is default active + advanced sections collapsed
        draft = client.post(
            "/api/v1/studio/doctypes/drafts",
            headers={"X-CSRF-Token": csrf},
            json={
                "definition": {
                    "name": "Library Book",
                    "label": "Library Book",
                    "application": "Maktaba Ilmia",
                    "module": "Catalog",
                    "title_field": "book_title",
                    "kind": "master",
                    "storage_mode": "table",
                    "fields": [
                        {
                            "fieldname": "book_title",
                            "label": "Book Title",
                            "fieldtype": "Data",
                            "required": True,
                            "in_list_view": True,
                        }
                    ],
                    "permissions": [],
                }
            },
        )
        assert draft.status_code == 201, draft.text
        draft_id = draft.json()["data"]["id"]

        builder = client.get(f"/studio/doctypes/drafts/{draft_id}")
        assert builder.status_code == 200
        assert 'id="builder-tab-form"' in builder.text
        assert 'aria-controls="builder-panel-form" aria-selected="true"' in builder.text
        assert 'id="builder-section-appearance"' in builder.text
        assert '<details class="form-section builder-property-section studio-collapsible" id="builder-section-appearance">' in builder.text
