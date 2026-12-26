"""End-to-end tests for existing site-owned DocType ALTER TABLE apply & safe delete."""

from __future__ import annotations

import re

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.database import connect_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def test_site_owned_doctype_create_alter_and_safe_delete(site_config):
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
        page = client.get("/studio/doctypes/new")
        csrf = re.search(r'data-csrf-token="([^"]+)"', page.text).group(1)
        headers = {"X-CSRF-Token": csrf}

        # 1. Create new site-owned DocType: Demo Note (1 field: title)
        definition = {
            "name": "Demo Note",
            "label": "Demo Note",
            "application": "Galaxy Core",
            "module": "Core",
            "kind": "master",
            "storage_mode": "table",
            "table_name": "tabDemoNote",
            "schema_version": 1,
            "metadata_version": 1,
            "identity_strategy": "uuid",
            "business_name_strategy": "manual",
            "default_sort_order": "asc",
            "lifecycle_mode": "simple",
            "deletion_policy": "restrict",
            "api_exposure": "private",
            "portal_exposure": "private",
            "fields": [
                {"fieldname": "title", "label": "Title", "fieldtype": "Data", "required": True},
            ],
            "permissions": [], "actions": [], "links": [], "states": [],
            "views": [], "indexes": [], "constraints": [],
        }
        d1 = client.post("/api/v1/studio/doctypes/drafts", headers=headers, json={"definition": definition})
        assert d1.status_code == 201, d1.text
        draft1_id = d1.json()["data"]["id"]

        p1 = client.post("/api/v1/studio/doctypes/Demo%20Note/preview", headers=headers, json={"draft_id": draft1_id})
        assert p1.status_code == 200, p1.text
        plan1 = p1.json()["data"]["migration"]["plan_hash"]

        a1 = client.post("/api/v1/studio/doctypes/Demo%20Note/activate", headers=headers, json={"draft_id": draft1_id, "plan_hash": plan1})
        assert a1.status_code == 200, a1.text

        # 2. Insert a record
        rec = client.post("/api/v1/resource/Demo%20Note", headers=headers, json={"data": {"title": "Hello Galaxy"}})
        assert rec.status_code in (200, 201), rec.text

        # 3. Alter existing site-owned DocType (add column: summary)
        builder_json = client.get("/api/v1/studio/doctypes/Demo%20Note")
        assert builder_json.status_code == 200
        bdata = builder_json.json()["data"]
        assert bdata["authority"]["can_apply"] is True
        updated_def = bdata["definition"]
        base_hash = bdata["version"]["metadata_hash"]
        updated_def["fields"].append({"fieldname": "summary", "label": "Summary", "fieldtype": "Text"})

        d2 = client.post(
            "/api/v1/studio/doctypes/Demo%20Note/drafts",
            headers=headers,
            json={"definition": updated_def, "expected_metadata_hash": base_hash},
        )
        assert d2.status_code == 201, d2.text
        draft2_id = d2.json()["data"]["id"]

        p2 = client.post("/api/v1/studio/doctypes/Demo%20Note/preview", headers=headers, json={"draft_id": draft2_id})
        assert p2.status_code == 200, p2.text
        plan2 = p2.json()["data"]["migration"]["plan_hash"]

        a2 = client.post("/api/v1/studio/doctypes/Demo%20Note/activate", headers=headers, json={"draft_id": draft2_id, "plan_hash": plan2})
        assert a2.status_code == 200, a2.text

        # Verify column exists physically in PostgreSQL
        conn = connect_site(site_config)
        try:
            col = conn.execute(
                "SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='tabDemoNote' AND column_name='summary'"
            ).fetchone()
            assert col is not None, "summary column was not added!"
        finally:
            conn.close()

        # 4. Core / source-owned DocType delete MUST be blocked
        bad_core = client.request("DELETE", "/api/v1/studio/doctypes/Module%20Def", headers=headers, json={"confirm_name": "Module Def"})
        assert bad_core.status_code == 400

        # 5. Wrong confirmation name MUST be blocked
        bad_confirm = client.request("DELETE", "/api/v1/studio/doctypes/Demo%20Note", headers=headers, json={"confirm_name": "wrong"})
        assert bad_confirm.status_code == 400

        # 6. Exact confirmation deletes site-owned DocType and drops table
        deleted = client.request("DELETE", "/api/v1/studio/doctypes/Demo%20Note", headers=headers, json={"confirm_name": "Demo Note"})
        assert deleted.status_code == 200, deleted.text

        conn = connect_site(site_config)
        try:
            tbl = conn.execute(
                "SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='tabDemoNote'"
            ).fetchone()
            assert tbl is None, "tabDemoNote should be dropped!"
        finally:
            conn.close()
