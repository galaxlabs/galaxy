"""Web site integration tests (live Desk + Console + metadata API)."""

from __future__ import annotations

import json
import re

import pytest
from galaxy.bootstrap.site import bootstrap_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def bootstrap(cfg):
    result = bootstrap_site(cfg)
    assert result.ok, f"bootstrap failed: {result.error} steps={result.steps}"
    return result


@pytest.fixture()
def client(site_config):
    bootstrap(site_config)
    seed_administrator(site_config, password="Admin!12345")
    from starlette.testclient import TestClient
    app = create_app(site_config, secret_key="test-secret")
    with TestClient(app, base_url=f"http://{site_config.site_key}") as c:
        yield c


def test_login_redirects_when_anonymous(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_login_page_renders(client):
    r = client.get("/login")
    assert r.status_code == 200
    assert "Sign in" in r.text
    assert '<link rel="stylesheet" href="/static/tailwind.css">' in r.text
    assert '<link rel="stylesheet" href="/static/site.css">' in r.text
    assert "cdn." not in r.text.lower()
    assert "Current workspace" in r.text
    assert 'autocomplete="username"' in r.text
    assert 'autocomplete="current-password"' in r.text
    assert 'aria-labelledby="login-title"' in r.text
    assert "Forgot password" not in r.text


def test_login_wrong_password(client):
    r = client.post("/login", data={"username": "Administrator",
                                    "password": "wrong"})
    assert r.status_code == 401
    assert "Invalid username or password" in r.text
    assert 'value="Administrator"' in r.text
    assert 'role="alert"' in r.text
    assert 'value="wrong"' not in r.text


def test_login_success_and_dashboard(client):
    r = client.post("/login", data={"username": "Administrator",
                                    "password": "Admin!12345"},
                    follow_redirects=True)
    assert r.status_code == 200
    assert "Dashboard" in r.text
    assert "Applications" in r.text


def test_dashboard_shows_stats(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.get("/")
    assert r.status_code == 200
    assert "DocTypes" in r.text
    assert "Galaxy Core" in r.text
    assert 'aria-label="Primary navigation"' in r.text
    assert 'aria-label="Workspace metrics"' in r.text
    assert 'id="applications-panel"' in r.text
    assert 'aria-labelledby="quick-access-title"' in r.text
    assert 'aria-labelledby="doctypes-title"' in r.text


def test_records_list(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.get("/records")
    assert r.status_code == 200
    assert "DocTypes" in r.text
    assert 'data-list-view' in r.text
    assert 'data-list-search' in r.text
    assert 'aria-labelledby="doctype-catalog-title"' in r.text
    assert '/static/list-view.js' in r.text
    assert 'href="/studio/doctypes/new"' in r.text


def test_records_doctype_table(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.get("/records/DocType")
    assert r.status_code == 200
    assert "__DocType" in r.text
    assert "Label" in r.text
    assert 'href="/records/DocType/DocType"' in r.text
    assert 'aria-labelledby="record-list-title"' in r.text
    assert "Filter loaded records" in r.text
    assert "Open Builder" in r.text


def test_record_detail(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.get("/records/DocType/DocType")
    assert r.status_code == 200
    assert "DocType" in r.text
    assert "storage_mode" in r.text.lower() or "Storage Mode" in r.text


def test_complete_doctype_detail_renders_protected_metadata_aggregate(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    response = client.get("/records/DocType/DocType")
    assert response.status_code == 200
    assert 'role="tablist"' in response.text
    assert 'role="tabpanel"' in response.text
    assert 'class="document-workspace"' in response.text
    assert 'class="document-tabs"' in response.text
    assert "Document context" in response.text
    assert 'aria-label="Breadcrumb"' in response.text
    assert 'aria-labelledby="record-summary-title"' in response.text
    assert "Record summary" in response.text
    assert "Schema version" in response.text
    assert "Metadata version" in response.text
    assert 'aria-labelledby="outline-title"' in response.text
    assert "data-form-outline" in response.text
    assert "Owned Collections" in response.text
    assert 'data-child-grid="fields"' in response.text
    assert "data-compact-docfields" in response.text
    assert "Field type legend" in response.text
    assert "Advanced properties" in response.text
    assert "<details" in response.text
    assert "Relation/options:" in response.text
    assert "Table MultiSelect" in response.text
    assert "Dynamic Link" in response.text
    assert "Core system metadata is read-only in Desk" in response.text
    assert "/records/DocType/DocType/edit" not in response.text
    assert "data-delete-record" not in response.text
    assert 'data-field-shell="owner"' not in response.text
    assert 'data-field-shell="identity_tab"' not in response.text


def test_generic_new_form_has_controls_and_csrf_while_core_metadata_is_blocked(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    response = client.get("/records/Module%20Def/new")
    assert response.status_code == 200
    assert 'data-mode="new"' in response.text
    assert 'data-csrf-token="' in response.text
    assert 'name="name"' in response.text
    assert 'name="module_name"' in response.text
    assert 'for="input-module_name"' in response.text
    assert 'id="input-module_name"' in response.text
    assert 'id="main-content"' in response.text
    assert 'aria-label="Primary navigation"' in response.text
    assert "Create mode" in response.text
    assert "Server validation applies on save" in response.text
    assert "Create document" in response.text
    assert "https://cdn" not in response.text.lower()
    assert client.get("/records/DocType/new").status_code == 403


def test_module_def_uses_normalized_summary_and_form_inspection_contract(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    response = client.get("/records/Module%20Def/Core")
    assert response.status_code == 200
    assert "data-record-summary" in response.text
    for key in (
        "identity", "table_name", "application", "module", "storage_mode",
        "kind", "schema_version", "metadata_version",
    ):
        assert f'data-summary-field="{key}"' in response.text
    assert 'id="galaxy-form-context"' in response.text
    assert '"is_child": false' in response.text
    assert '"storage_mode": "table"' in response.text
    match = re.search(
        r'<script id="galaxy-form-context" type="application/json">(.*?)</script>',
        response.text,
    )
    assert match
    context = json.loads(match.group(1))
    assert context["doc"]["doctype"] == "Module Def"
    assert context["doc"]["module_name"] == "core"
    assert {field["fieldname"] for field in context["meta"]["fields"]} == {
        "module_name", "label", "application", "description", "icon",
        "sequence", "is_core", "hidden", "enabled",
    }
    assert "created_at" in {
        field["fieldname"] for field in context["meta"]["standard_fields"]
    }
    assert context["child_meta"] == {}
    assert re.search(r'/static/desk-form\.js\?v=\d+', response.text)
    script = client.get("/static/desk-form.js")
    assert script.status_code == 200
    assert 'Object.defineProperty(galaxy, "cur_form"' in script.text
    assert "fields_dict" in script.text
    assert "inspectionDocument" in script.text
    assert "child_meta" in script.text
    assert "get_meta" in script.text


def test_module_def_form_links_to_universal_read_only_builder(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    form = client.get("/records/Module%20Def/Core/edit")
    assert form.status_code == 200
    assert 'data-view-schema' in form.text
    assert 'href="/studio/doctypes/Module%20Def"' in form.text

    builder = client.get("/studio/doctypes/Module%20Def")
    assert builder.status_code == 200
    assert "Universal DocType Builder" in builder.text
    assert "Draft Builder" in builder.text
    assert "Definition map" in builder.text
    assert "Authoring canvas" in builder.text
    assert "Apply disabled" in builder.text
    assert "No direct DDL" in builder.text
    assert 'data-builder-state' in builder.text
    assert 'data-builder-result-wrap' in builder.text
    assert 'data-doctype-builder' in builder.text
    assert 'data-builder-property="storage_mode"' in builder.text
    assert 'data-builder-property="business_name_strategy"' in builder.text
    assert 'data-child-grid="fields"' in builder.text
    for collection in (
        "permissions", "actions", "links", "states", "views", "indexes",
        "constraints",
    ):
        assert f'data-child-grid="{collection}"' in builder.text
    assert 'name="fields[0][fieldname]"' in builder.text
    assert 'name="fields[0][options]"' in builder.text
    assert "Module Name" in builder.text
    assert "Preview changes" in builder.text
    assert "Save draft" in builder.text
    assert re.search(r'/static/doctype-builder\.js\?v=\d+', builder.text)


def test_universal_builder_shell_is_same_for_every_definition(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    pages = [
        client.get(f"/studio/doctypes/{name}")
        for name in ("Module%20Def", "Application", "DocField")
    ]
    assert all(page.status_code == 200 for page in pages)
    property_sets = [
        set(re.findall(r'data-builder-property="([^"]+)"', page.text))
        for page in pages
    ]
    assert property_sets[0] == property_sets[1] == property_sets[2]
    assert len(property_sets[0]) == 44

    response = client.get("/api/v1/studio/doctypes/Module%20Def")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["authority"]["mode"] == "draft"
    assert data["authority"]["source_owned"] is True
    assert data["authority"]["can_save_draft"] is True
    assert data["authority"]["can_apply"] is False
    assert len(data["schema"]["fields"]) == 55
    assert len(data["definition"]["fields"]) == 9
    assert set(data["child_bundles"]) == {
        "fields", "permissions", "actions", "links", "states", "views",
        "indexes", "constraints",
    }


def test_builder_groups_properties_into_frappe_style_tabs(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    page = client.get("/studio/doctypes/Module%20Def")
    assert page.status_code == 200
    for tab_id in (
        "form", "permissions", "naming", "settings", "fields", "actions",
        "links", "states", "web_view", "connections",
    ):
        assert f'id="builder-tab-{tab_id}"' in page.text
        assert f'id="builder-panel-{tab_id}"' in page.text
    # Form tab shows compiled layout preview
    assert 'id="builder-section-form-preview"' in page.text
    assert "Form layout preview" in page.text
    # Settings holds Frappe setup-style properties
    assert 'id="builder-section-identity"' in page.text
    assert 'id="builder-section-behavior"' in page.text
    assert 'id="builder-section-sorting"' in page.text
    # Naming holds naming properties
    assert 'id="builder-section-naming"' in page.text
    # Connections holds Galaxy version/storage properties + schema grids
    assert 'id="builder-section-storage"' in page.text
    assert 'id="builder-section-versions"' in page.text
    assert 'id="builder-section-lifecycle"' in page.text
    assert 'data-child-grid="views"' in page.text
    assert 'data-child-grid="indexes"' in page.text
    assert 'data-child-grid="constraints"' in page.text
    assert 'data-child-grid="actions"' in page.text
    assert 'data-child-grid="links"' in page.text
    assert 'data-child-grid="states"' in page.text
    assert 'class="builder-fields-grid' in page.text
    # Fields use detail-card rows (not raw table-grid line items only)
    assert 'data-open-field-detail' in page.text
    assert 'data-field-detail' in page.text


def test_builder_fields_use_detail_card_rows(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    page = client.get("/studio/doctypes/Module%20Def")
    assert page.status_code == 200
    assert 'field-designer' in page.text
    assert 'data-child-grid="fields"' in page.text
    assert 'data-open-field-detail' in page.text
    assert 'data-close-field-detail' in page.text
    assert 'data-move-up' in page.text
    assert 'data-remove-row' in page.text
    assert 'field-detail-panel' in page.text


def test_doctype_layout_preview_reference_page(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    page = client.get("/studio/layout-preview")
    assert page.status_code == 200
    assert "DocType Layout Preview" in page.text
    assert "Frappe DocType form layout" in page.text
    for tab_id in (
        "form_builder_tab", "permissions_tab", "sb1", "settings_tab",
        "fields_tab", "actions_section", "links_section",
        "document_states_section", "web_view", "connections_tab",
    ):
        assert f'data-tab="{tab_id}"' in page.text
        assert f'data-panel="{tab_id}"' in page.text
    assert "data-panel=" in page.text
    assert ".dt-tab" in page.text
    assert "module" in page.text
    assert "Settings" in page.text
    assert "Permissions" in page.text
    assert "Naming" in page.text


def test_universal_builder_requires_administrator(client):
    assert client.get(
        "/studio/doctypes/Module%20Def", follow_redirects=False
    ).status_code == 303
    assert client.get(
        "/api/v1/studio/doctypes/Module%20Def"
    ).status_code == 401


def test_builder_saves_durable_draft_and_previews_without_apply(client, conn):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    page = client.get("/studio/doctypes/Module%20Def")
    csrf = re.search(r'data-csrf-token="([^"]+)"', page.text).group(1)
    csrf = re.search(r'data-csrf-token="([^"]+)"', page.text).group(1)
    contract = client.get(
        "/api/v1/studio/doctypes/Module%20Def"
    ).json()["data"]
    payload = {
        "definition": contract["definition"],
        "expected_metadata_hash": contract["version"]["metadata_hash"],
    }
    path = "/api/v1/studio/doctypes/Module%20Def/drafts"
    assert client.post(path, json=payload).status_code == 403
    saved = client.post(
        path, json=payload, headers={"X-CSRF-Token": csrf}
    )
    assert saved.status_code == 201, saved.text
    draft = saved.json()["data"]
    assert draft["doctype"] == "Module Def"
    assert draft["status"] == "validated"

    preview = client.post(
        "/api/v1/studio/doctypes/Module%20Def/preview",
        json={"draft_id": draft["id"]},
        headers={"X-CSRF-Token": csrf},
    )
    assert preview.status_code == 200, preview.text
    result = preview.json()["data"]
    assert result["migration"]["ddl_applied"] is False
    assert result["migration"]["plan_hash"]
    assert conn.execute(
        'SELECT COUNT(*) AS count FROM "__Metadata Draft"'
    ).fetchone()["count"] == 1
    assert conn.execute(
        'SELECT COUNT(*) AS count FROM "__Metadata Audit Event"'
    ).fetchone()["count"] == 2


def test_builder_fields_grid_renders_docfield_properties(client, conn):
    """DocField child grid must expose field selection with editable properties."""
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    page = client.get("/studio/doctypes/Module%20Def")
    assert 'data-child-grid="fields"' in page.text
    assert 'name="fields[0][fieldname]"' in page.text
    assert 'name="fields[0][label]"' in page.text
    assert 'name="fields[0][fieldtype]"' in page.text
    assert 'name="fields[0][options]"' in page.text
    assert 'name="fields[0][required]"' in page.text
    assert 'name="fields[0][in_list_view]"' in page.text
    assert 'name="fields[0][depends_on]"' in page.text
    assert 'name="fields[0][default]"' in page.text
    assert 'name="fields[0][unique]"' in page.text


def test_builder_saves_draft_with_new_field(client, conn):
    """Adding a field in the DocField grid must persist in the draft."""
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    page = client.get("/studio/doctypes/Module%20Def")
    csrf = re.search(r'data-csrf-token="([^"]+)"', page.text).group(1)
    contract = client.get(
        "/api/v1/studio/doctypes/Module%20Def"
    ).json()["data"]
    definition = contract["definition"]
    definition["fields"] = definition["fields"] + [{
        "fieldname": "custom_field_x", "label": "Custom Field X",
        "fieldtype": "Data", "idx": len(definition["fields"]),
    }]
    payload = {
        "definition": definition,
        "expected_metadata_hash": contract["version"]["metadata_hash"],
    }
    saved = client.post(
        "/api/v1/studio/doctypes/Module%20Def/drafts",
        json=payload, headers={"X-CSRF-Token": csrf},
    )
    assert saved.status_code == 201, saved.text
    draft = saved.json()["data"]
    assert draft["status"] == "validated"
    fieldnames = {f["fieldname"] for f in draft["definition"]["fields"]}
    assert "custom_field_x" in fieldnames
    assert "module_name" in fieldnames
    assert len(draft["definition"]["fields"]) == 10


def test_studio_creates_activates_parent_child_and_persists_rows(client, conn):
    login = client.post(
        "/login",
        data={"username": "Administrator", "password": "Admin!12345"},
    )
    assert login.status_code == 200
    page = client.get("/studio/doctypes/new")
    assert page.status_code == 200
    assert "Create a DocType" in page.text
    assert "Create and add fields" in page.text
    assert 'name="is_submittable"' in page.text
    assert 'name="track_changes"' in page.text
    assert 'name="is_child"' in page.text
    assert 'name="is_virtual"' in page.text
    csrf = re.search(r'data-csrf-token="([^"]+)"', page.text).group(1)
    headers = {"X-CSRF-Token": csrf}

    def activate(definition):
        saved = client.post(
            "/api/v1/studio/doctypes/drafts",
            json={"definition": definition},
            headers=headers,
        )
        assert saved.status_code == 201, saved.text
        draft = saved.json()["data"]
        assert draft["definition"]["permissions"][0]["role"] == "System Manager"
        assert draft["definition"]["permissions"][0]["permission_level"] == "admin"
        assert draft["definition"]["permissions"][0]["read"] is True
        preview = client.post(
            f"/api/v1/studio/doctypes/{definition['name'].replace(' ', '%20')}/preview",
            json={"draft_id": draft["id"]},
            headers=headers,
        )
        assert preview.status_code == 200, preview.text
        migration = preview.json()["data"]["migration"]
        assert migration["risk"] == "A"
        assert migration["can_activate"] is True
        assert migration["ddl_applied"] is False
        applied = client.post(
            f"/api/v1/studio/doctypes/{definition['name'].replace(' ', '%20')}/activate",
            json={"draft_id": draft["id"], "plan_hash": migration["plan_hash"]},
            headers=headers,
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["data"]["draft"]["status"] == "activated"

    child = {
        "name": "Studio Test Line",
        "label": "Studio Test Line",
        "application": "Galaxy Core",
        "module": "Core",
        "kind": "child",
        "storage_mode": "table",
        "table_name": "tabStudioTestLine",
        "is_child": True,
        "fields": [
            {
                "fieldname": "item_code", "label": "Item Code",
                "fieldtype": "Data", "required": True,
            },
            {
                "fieldname": "quantity", "label": "Quantity",
                "fieldtype": "Int", "default": 0,
            },
        ],
    }
    activate(child)

    invalid_parent = {
        "name": "Studio Invalid Parent",
        "application": "Galaxy Core",
        "module": "Core",
        "storage_mode": "table",
        "fields": [{
            "fieldname": "rows", "label": "Rows", "fieldtype": "Table",
            "child_doctype": "Missing Child",
        }],
    }
    rejected = client.post(
        "/api/v1/studio/doctypes/drafts",
        json={"definition": invalid_parent},
        headers=headers,
    )
    assert rejected.status_code == 400
    assert "unknown or non-child" in rejected.text

    parent = {
        "name": "Studio Test Order",
        "label": "Studio Test Order",
        "application": "Galaxy Core",
        "module": "Core",
        "kind": "transaction",
        "storage_mode": "table",
        "table_name": "tabStudioTestOrder",
        "title_field": "title",
        "fields": [
            {
                "fieldname": "title", "label": "Title", "fieldtype": "Data",
                "required": True, "in_list_view": True,
            },
            {
                "fieldname": "status", "label": "Status", "fieldtype": "Select",
                "options": "Draft\nConfirmed", "default": "Draft",
                "in_list_view": True,
            },
            {
                "fieldname": "lines", "label": "Lines", "fieldtype": "Table",
                "child_doctype": "Studio Test Line",
            },
        ],
    }
    activate(parent)

    parent_columns = {
        row["column_name"] for row in conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'tabStudioTestOrder'"
        ).fetchall()
    }
    child_columns = {
        row["column_name"] for row in conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'tabStudioTestLine'"
        ).fetchall()
    }
    assert {"id", "name", "title", "status"} <= parent_columns
    assert "lines" not in parent_columns
    assert {
        "id", "name", "parent_id", "parent_doctype", "parent_field", "idx",
        "item_code", "quantity",
    } <= child_columns
    nullable = {
        row["column_name"]: row["is_nullable"] for row in conn.execute(
            "SELECT column_name, is_nullable FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'tabStudioTestLine'"
        ).fetchall()
    }
    assert all(nullable[name] == "NO" for name in (
        "parent_id", "parent_doctype", "parent_field", "idx"
    ))

    new_page = client.get("/records/Studio%20Test%20Order/new")
    assert new_page.status_code == 200
    assert 'data-child-grid="lines"' in new_page.text
    assert 'name="lines[__INDEX__][item_code]"' in new_page.text
    created = client.post(
        "/api/v1/resource/Studio%20Test%20Order",
        json={"data": {
            "name": "order-1", "title": "First order", "status": "Confirmed",
            "lines": [
                {"item_code": "A", "quantity": 0},
                {"item_code": "B", "quantity": 2},
            ],
        }},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    loaded = client.get("/api/v1/resource/Studio%20Test%20Order/order-1")
    assert loaded.status_code == 200
    assert [row["item_code"] for row in loaded.json()["data"]["lines"]] == ["A", "B"]
    assert loaded.json()["data"]["lines"][0]["quantity"] == 0
    direct_child = client.post(
        "/api/v1/resource/Studio%20Test%20Line",
        json={"data": {"name": "orphan", "item_code": "X"}},
        headers=headers,
    )
    assert direct_child.status_code == 422
    assert "only through its parent aggregate" in direct_child.text


def test_new_doctype_quick_entry_opens_empty_draft_editor(client, conn):
    client.post(
        "/login",
        data={"username": "Administrator", "password": "Admin!12345"},
    )
    page = client.get("/studio/doctypes/new")
    csrf = re.search(r'data-csrf-token="([^"]+)"', page.text).group(1)
    saved = client.post(
        "/api/v1/studio/doctypes/drafts",
        json={"definition": {
            "name": "Quick Entry Test",
            "label": "Quick Entry Test",
            "application": "Galaxy Core",
            "module": "Core",
            "kind": "master",
            "storage_mode": "table",
            "fields": [],
            "permissions": [],
        }},
        headers={"X-CSRF-Token": csrf},
    )
    assert saved.status_code == 201, saved.text
    draft = saved.json()["data"]
    assert draft["definition"]["fields"] == []
    assert [row["role"] for row in draft["definition"]["permissions"]] == [
        "System Manager"
    ]
    editor = client.get(f"/studio/doctypes/drafts/{draft['id']}")
    assert editor.status_code == 200
    assert 'data-draft-id="' + draft["id"] + '"' in editor.text
    assert "4 steps" in editor.text
    assert "System fields" in editor.text
    assert "not stored as DocField rows" in editor.text
    assert 'data-child-grid="fields"' in editor.text
    assert 'name="fields[0][fieldname]"' not in editor.text
    assert re.search(r'id="builder-tab-actions"[^>]* hidden', editor.text)
    assert conn.execute(
        'SELECT COUNT(*) AS count FROM "__DocField" f '
        'JOIN "__DocType" d ON d.id = f.parent_id WHERE d.name = %s',
        ("Quick Entry Test",),
    ).fetchone()["count"] == 0

    catalog = client.get("/records")
    assert catalog.status_code == 200
    assert "Unactivated drafts" in catalog.text
    assert "Quick Entry Test" in catalog.text
    assert f'/studio/doctypes/drafts/{draft["id"]}' in catalog.text
    draft_api = client.get("/api/v1/studio/doctypes/drafts")
    assert draft_api.status_code == 200
    assert draft["id"] in {row["id"] for row in draft_api.json()["data"]}

    deleted_without_csrf = client.delete(
        f'/api/v1/studio/doctypes/drafts/{draft["id"]}'
    )
    assert deleted_without_csrf.status_code == 403
    deleted = client.delete(
        f'/api/v1/studio/doctypes/drafts/{draft["id"]}',
        headers={"X-CSRF-Token": csrf},
    )
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["data"]["status"] == "rejected"
    assert conn.execute(
        'SELECT status FROM "__Metadata Draft" WHERE id = %s', (draft["id"],)
    ).fetchone()["status"] == "rejected"
    assert conn.execute(
        'SELECT COUNT(*) AS count FROM "__Metadata Audit Event" '
        'WHERE draft_id = %s AND event_type = %s',
        (draft["id"], "metadata_draft_rejected"),
    ).fetchone()["count"] == 1
    assert client.get("/records").text.count("Quick Entry Test") == 0


def test_quick_entry_activation_syncs_authored_fields_permissions_and_columns(
    client, conn,
):
    client.post(
        "/login",
        data={"username": "Administrator", "password": "Admin!12345"},
    )
    page = client.get("/studio/doctypes/new")
    csrf = re.search(r'data-csrf-token="([^"]+)"', page.text).group(1)
    headers = {"X-CSRF-Token": csrf}
    definition = {
        "name": "Quick Sync Test",
        "label": "Quick Sync Test",
        "application": "Galaxy Core",
        "module": "Core",
        "kind": "master",
        "storage_mode": "table",
        "fields": [{
            "fieldname": "subject",
            "label": "Subject",
            "fieldtype": "Data",
            "required": True,
            "in_list_view": True,
        }],
        "permissions": [],
    }
    saved = client.post(
        "/api/v1/studio/doctypes/drafts",
        json={"definition": definition},
        headers=headers,
    )
    assert saved.status_code == 201, saved.text
    draft = saved.json()["data"]
    preview = client.post(
        "/api/v1/studio/doctypes/Quick%20Sync%20Test/preview",
        json={"draft_id": draft["id"]},
        headers=headers,
    )
    assert preview.status_code == 200, preview.text
    plan_hash = preview.json()["data"]["migration"]["plan_hash"]
    activated = client.post(
        "/api/v1/studio/doctypes/Quick%20Sync%20Test/activate",
        json={"draft_id": draft["id"], "plan_hash": plan_hash},
        headers=headers,
    )
    assert activated.status_code == 200, activated.text
    assert activated.json()["data"]["activation"]["definition_url"] == (
        "/records/DocType/Quick Sync Test"
    )

    doctype_id = conn.execute(
        'SELECT id FROM "__DocType" WHERE name = %s', ("Quick Sync Test",)
    ).fetchone()["id"]
    authored = conn.execute(
        'SELECT fieldname, fieldtype, required, in_list_view FROM "__DocField" '
        'WHERE parent_id = %s ORDER BY idx', (doctype_id,),
    ).fetchall()
    assert [dict(row) for row in authored] == [{
        "fieldname": "subject",
        "fieldtype": "Data",
        "required": True,
        "in_list_view": True,
    }]
    permission = conn.execute(
        'SELECT role, permission_level, read, write, "create" FROM "__DocPerm" '
        'WHERE parent_id = %s', (doctype_id,),
    ).fetchone()
    assert dict(permission) == {
        "role": "System Manager",
        "permission_level": "admin",
        "read": True,
        "write": True,
        "create": True,
    }
    columns = {
        row["column_name"] for row in conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'tabQuickSyncTest'"
        ).fetchall()
    }
    assert {"id", "name", "owner", "created_at", "subject"} <= columns
    assert not ({"id", "name", "owner", "created_at"} & {
        row["fieldname"] for row in authored
    })
    catalog = client.get("/records")
    assert "Quick Sync Test" in catalog.text
    assert client.get("/records/Quick%20Sync%20Test").status_code == 200


def test_console_page(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.get("/console")
    assert r.status_code == 200
    assert "Operations Console" in r.text
    assert "Administrator" in r.text


def test_health_json_requires_auth(client):
    r = client.get("/console/health")
    assert r.status_code == 401


def test_health_json_authenticated(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.get("/console/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["database"] == "connected"


def test_meta_api_requires_auth(client):
    r = client.get("/api/v1/meta/doctypes")
    assert r.status_code == 401


def test_meta_api_doctypes(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.get("/api/v1/meta/doctypes")
    assert r.status_code == 200
    names = [d["name"] for d in r.json()]
    assert "DocType" in names and "DocField" in names


def test_meta_api_detail(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.get("/api/v1/meta/doctypes/DocField")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "DocField"
    assert any(
        f["fieldname"] == "parent_doctype"
        for f in body["standard_fields"]
    )


def test_meta_api_has_one_complete_contract_for_all_doctypes(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    required = {
        "name", "doctype", "label", "application", "module", "kind",
        "storage_mode", "table_name", "is_child", "is_single", "is_tree",
        "schema_version", "metadata_version", "customization_version",
        "effective_metadata_hash", "schema_hash", "ui_hash",
        "permission_hash", "fields", "layout", "permissions", "actions",
        "links", "states", "views", "indexes", "constraints", "diagnostics",
        "standard_fields", "child_meta",
    }
    bodies = {
        name: client.get(f"/api/v1/meta/doctypes/{name}").json()
        for name in ("DocType", "Module%20Def")
    }
    for body in bodies.values():
        assert required <= body.keys()
        assert body["layout"]["kind"] == "FormLayout"
        assert body["layout"]["tabs"]
        assert body["layout"]["tabs"][0]["sections"]
    assert bodies["DocType"]["is_child"] is False
    assert bodies["Module%20Def"]["is_single"] is False
    assert bodies["Module%20Def"]["layout"]["tabs"][0]["key"] == "main"
    module_fields = {
        field["fieldname"] for field in bodies["Module%20Def"]["fields"]
    }
    assert "module_name" in module_fields
    assert "owner" not in module_fields
    assert "owner" in {
        field["fieldname"]
        for field in bodies["Module%20Def"]["standard_fields"]
    }
    assert {
        "DocField", "DocPerm", "DocAction", "DocLink", "DocState",
        "DocView", "DocIndex", "DocConstraint",
    } <= bodies["DocType"]["child_meta"].keys()


def test_meta_detail_is_available_for_advertised_child_doctype(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    response = client.get("/api/v1/meta/doctypes/DocPerm")
    assert response.status_code == 200
    assert response.json()["name"] == "DocPerm"


def test_meta_api_field_types(client, monkeypatch):
    calls = 0

    def list_field_types(self):
        nonlocal calls
        calls += 1
        return ("Data", "Section Break")

    monkeypatch.setattr(
        "galaxy.web.console.MetaService.list_field_types", list_field_types
    )
    client.post("/login", data={"username": "Administrator",
                                 "password": "Admin!12345"})
    r = client.get("/api/v1/meta/field-types")
    assert r.status_code == 200
    names = [f["name"] for f in r.json()["field_types"]]
    assert "Data" in names and "Section Break" in names
    assert calls == 1


def test_logout(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.post("/logout", follow_redirects=False)
    assert r.status_code == 303
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303


# Phase 1: Client-side metadata renderer tests

def test_client_side_form_page_renders(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.get("/records/Module%20Def/Core/edit/client")
    assert r.status_code == 200
    assert "Client-side rendered form" in r.text
    assert 'data-galaxy-form' in r.text
    assert 'galaxy-model.js' in r.text
    assert 'galaxy-form.js' in r.text


def test_client_side_list_page_renders(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.get("/records/Module%20Def/client")
    assert r.status_code == 200
    assert "Client-side rendered list" in r.text
    assert 'data-galaxy-list' in r.text
    assert 'galaxy-model.js' in r.text
    assert 'galaxy-list.js' in r.text


def test_record_json_endpoint_returns_meta_and_doc(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.get("/api/v1/records/Module%20Def/Core")
    assert r.status_code == 200
    data = r.json()
    assert "meta" in data
    assert "doc" in data
    assert "child_meta" in data
    assert "capabilities" in data
    assert data["meta"]["doctype"] == "Module Def"
    assert data["doc"]["name"] == "Core"


def test_record_json_new_doc(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    r = client.get("/api/v1/records/Module%20Def")
    assert r.status_code == 200
    data = r.json()
    assert "meta" in data
    assert "doc" in data
    assert data["meta"]["doctype"] == "Module Def"


def test_static_assets_exist(client):
    for asset in ("galaxy-model.js", "galaxy-form.js", "galaxy-list.js", "list-view.js"):
        r = client.get(f"/static/{asset}")
        assert r.status_code == 200, f"{asset} not found"
        assert "galaxy" in r.text.lower()
