"""Integration tests for Kernel v13 Print Format Builder and Parts Registry (D-16)."""

from __future__ import annotations

import re

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def test_print_formats_and_parts_registry_end_to_end(site_config):
    result = bootstrap_site(site_config)
    assert result.ok, f"bootstrap failed: {result.error}"
    seed_administrator(site_config, password="Admin!12345")
    app = create_app(site_config, secret_key="test-secret")

    with TestClient(app, base_url=f"http://{site_config.site_key}") as client:
        assert client.get("/studio/print-formats", follow_redirects=False).status_code in (303, 401, 403)
        assert client.get("/studio/registry", follow_redirects=False).status_code in (303, 401, 403)

        login = client.post(
            "/login",
            data={"username": "Administrator", "password": "Admin!12345"},
            follow_redirects=False,
        )
        assert login.status_code in (302, 303)

        # Print Format Builder
        pf_page = client.get("/studio/print-formats")
        assert pf_page.status_code == 200
        assert "Print Format Builder" in pf_page.text
        assert client.get("/static/print-format-builder.js").status_code == 200
        pf_csrf = re.search(r'data-csrf-token="([^"]+)"', pf_page.text).group(1)
        pf_headers = {"X-CSRF-Token": pf_csrf}

        pf_create = client.post(
            "/api/v1/studio/print-formats",
            headers=pf_headers,
            json={
                "action": "create",
                "name": "Standard A4",
                "doctype": "Module Def",
                "page_size": "A4",
                "orientation": "portrait",
                "header_html": "Galaxy Header",
                "footer_html": "Galaxy Footer",
                "layout_json": '[{"fieldname":"name","label":"Name"}]',
                "is_default": True,
            },
        )
        assert pf_create.status_code == 201
        fid = pf_create.json()["data"]["id"]

        pf_upd = client.post(
            "/api/v1/studio/print-formats",
            headers=pf_headers,
            json={
                "action": "update",
                "id": fid,
                "name": "Thermal Receipt",
                "doctype": "Module Def",
                "page_size": "Thermal 80mm",
                "orientation": "portrait",
                "header_html": "Receipt",
                "footer_html": "Thanks",
                "layout_json": '[{"fieldname":"name","label":"Name"}]',
                "is_default": False,
            },
        )
        assert pf_upd.status_code == 200
        assert pf_upd.json()["data"]["page_size"] == "Thermal 80mm"

        assert client.post(
            "/api/v1/studio/print-formats",
            headers=pf_headers,
            json={"action": "delete", "id": fid},
        ).status_code == 200

        # Parts Registry (D-12 / D-16 100% test rule)
        reg_page = client.get("/studio/registry")
        assert reg_page.status_code == 200
        assert "Apps &amp; Parts Registry" in reg_page.text
        assert client.get("/static/parts-registry.js").status_code == 200
        reg_csrf = re.search(r'data-csrf-token="([^"]+)"', reg_page.text).group(1)
        reg_headers = {"X-CSRF-Token": reg_csrf}

        # Part with 80% test pass -> certify MUST be blocked!
        r1 = client.post(
            "/api/v1/studio/registry",
            headers=reg_headers,
            json={"action": "register", "part_id": "app.draft_demo", "kind": "app", "title": "Draft Demo", "test_pass_rate": 80},
        )
        assert r1.status_code == 201
        c1 = client.post(
            "/api/v1/studio/registry",
            headers=reg_headers,
            json={"action": "certify", "part_id": "app.draft_demo"},
        )
        assert c1.status_code == 400

        # Part with 100% test pass -> certify MUST succeed!
        r2 = client.post(
            "/api/v1/studio/registry",
            headers=reg_headers,
            json={"action": "register", "part_id": "app.maktaba_ilmia", "kind": "app", "title": "Maktaba Ilmia", "test_pass_rate": 100},
        )
        assert r2.status_code == 201
        c2 = client.post(
            "/api/v1/studio/registry",
            headers=reg_headers,
            json={"action": "certify", "part_id": "app.maktaba_ilmia"},
        )
        assert c2.status_code == 200
        assert c2.json()["data"]["status"] == "certified"

        assert client.post(
            "/api/v1/studio/registry",
            headers=reg_headers,
            json={"action": "toggle", "part_id": "app.maktaba_ilmia", "enabled": True},
        ).status_code == 200

        ret = client.post(
            "/api/v1/studio/registry",
            headers=reg_headers,
            json={"action": "retire", "part_id": "app.draft_demo"},
        )
        assert ret.status_code == 200
        assert ret.json()["data"]["status"] == "retired"
