"""Live authenticated V1 resource API coverage."""

from __future__ import annotations

import uuid

import pytest
from galaxy.bootstrap.site import bootstrap_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator
from galaxy.web.context import hash_password


def _system_columns(*, child: bool = False) -> str:
    columns = (
        "id UUID PRIMARY KEY, name TEXT NOT NULL UNIQUE, owner TEXT, "
        "created_at TIMESTAMPTZ, created_by TEXT, modified_at TIMESTAMPTZ, "
        "modified_by TEXT, revision INTEGER NOT NULL DEFAULT 0, "
        "lifecycle_state TEXT, docstatus INTEGER, is_archived BOOLEAN"
    )
    if child:
        columns += (
            ", parent_id UUID NOT NULL, parent_doctype TEXT NOT NULL, "
            "parent_field TEXT NOT NULL, idx INTEGER NOT NULL"
        )
    return columns


def _doctype(conn, name: str, table: str, fields: list[dict], *, child: bool = False):
    doctype_id = str(uuid.uuid4())
    conn.execute(
        'INSERT INTO "__DocType" '
        '(id, name, label, application, module, storage_mode, table_name, is_child, api_exposure) '
        "VALUES (%s, %s, %s, 'Galaxy Core', 'Core', 'table', %s, %s, 'authenticated')",
        (doctype_id, name, name, table, child),
    )
    for idx, field in enumerate(fields, start=1):
        conn.execute(
            'INSERT INTO "__DocField" '
            '(id, name, parent_id, parent_doctype, parent_field, fieldname, label, '
            'fieldtype, idx, required, nullable, options, relation_target, '
            'dynamic_link_source, child_doctype, visible_when) '
            "VALUES (%s, %s, %s, 'DocType', 'fields', %s, %s, %s, %s, %s, %s, "
            "%s, %s, %s, %s, %s)",
            (
                str(uuid.uuid4()), f"{name}-{field['fieldname']}", doctype_id,
                field["fieldname"], field.get("label", field["fieldname"]),
                field.get("fieldtype", "Data"), idx, field.get("required", False),
                field.get("nullable", True), field.get("options"),
                field.get("relation_target"), field.get("dynamic_link_source"),
                field.get("child_doctype"), field.get("visible_when"),
            ),
        )
    conn.execute(
        'INSERT INTO "__Metadata Version" '
        '(id, doctype, metadata_version, metadata_hash, customization_version) '
        "VALUES (%s, %s, 1, %s, 0)",
        (str(uuid.uuid4()), name, uuid.uuid4().hex),
    )


@pytest.fixture()
def api_client(site_config, conn):
    result = bootstrap_site(site_config)
    assert result.ok, result.error
    seed_administrator(site_config, password="Admin!12345")
    conn.execute(f'CREATE TABLE "tabAPI Target" ({_system_columns()}, label TEXT NOT NULL)')
    conn.execute(
        f'CREATE TABLE "tabAPI Line" ({_system_columns(child=True)}, item_code TEXT NOT NULL)'
    )
    conn.execute(
        f'CREATE TABLE "tabAPI Parent" ({_system_columns()}, title TEXT NOT NULL, '
        "target TEXT, target_type TEXT, target_name TEXT)"
    )
    _doctype(conn, "API Target", "tabAPI Target", [
        {"fieldname": "label", "required": True, "nullable": False},
    ])
    conn.execute(
        'UPDATE "__DocType" SET title_field = %s, search_fields = %s WHERE name = %s',
        ("label", '["label"]', "API Target"),
    )
    _doctype(conn, "API Line", "tabAPI Line", [
        {"fieldname": "item_code", "required": True, "nullable": False},
    ], child=True)
    _doctype(conn, "API Parent", "tabAPI Parent", [
        {"fieldname": "title", "required": True, "nullable": False},
        {"fieldname": "target", "fieldtype": "Link", "options": "API Target"},
        {"fieldname": "target_type"},
        {
            "fieldname": "target_name", "fieldtype": "Dynamic Link",
            "options": "target_type", "dynamic_link_source": "target_type",
            "visible_when": '{"op":"present","args":[{"field":"target_type"}]}',
        },
        {"fieldname": "lines", "fieldtype": "Table", "child_doctype": "API Line"},
    ])
    conn.execute(
        'INSERT INTO "__User" (id, name, password_hash, enabled, is_administrator, '
        "created_at, modified_at) VALUES (%s, %s, %s, TRUE, FALSE, now(), now())",
        (str(uuid.uuid4()), "api-user", hash_password("User!12345")),
    )
    conn.commit()

    from starlette.testclient import TestClient
    with TestClient(
        create_app(site_config, secret_key="api-test-secret"),
        base_url=f"http://{site_config.site_key}",
    ) as client:
        yield client


def _login(client, username="Administrator", password="Admin!12345") -> str:
    response = client.post("/login", data={"username": username, "password": password})
    assert response.status_code == 200
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    return me.json()["data"]["csrf_token"]


def test_resource_crud_children_conflict_validation_and_csrf(api_client):
    client = api_client
    assert client.get("/api/v1/resource/API%20Parent").status_code == 401
    token = _login(client)
    headers = {"x-csrf-token": token}

    target = client.post(
        "/api/v1/resource/API%20Target", json={"data": {"name": "target-1", "label": "Target One"}}
    )
    assert target.status_code == 403
    target = client.post(
        "/api/v1/resource/API%20Target", headers=headers,
        json={"data": {"name": "target-1", "label": "Target One"}},
    )
    assert target.status_code == 201

    created = client.post(
        "/api/v1/resource/API%20Parent", headers=headers,
        json={"data": {
            "name": "parent-1", "title": "Parent", "target": "target-1",
            "target_type": "API Target", "target_name": "target-1",
            "lines": [{"item_code": "A"}, {"item_code": "B"}],
        }},
    )
    assert created.status_code == 201, created.text
    document = created.json()["data"]
    assert [row["item_code"] for row in document["lines"]] == ["A", "B"]

    selected = client.get(
        f"/api/v1/resource/API%20Parent/{document['id']}?fields=name,title,lines"
    )
    assert selected.status_code == 200
    assert set(selected.json()["data"]) == {"name", "title", "lines"}
    listed = client.get(
        "/api/v1/resource/API%20Parent",
        params={"filters": '{"title":"Parent"}', "sort": "name", "limit": "10"},
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert client.get(
        "/api/v1/resource/API%20Parent", params={"filters": '{"missing":"x"}'}
    ).status_code == 422
    assert client.get("/api/v1/resource/API%20Parent?sql=select").status_code == 400
    assert client.post(
        "/api/v1/resource/API%20Parent", headers=headers,
        json={"data": {"title": "Bad", "unknown": True}},
    ).status_code == 422

    stale = client.patch(
        f"/api/v1/resource/API%20Parent/{document['id']}", headers=headers,
        json={"data": {"title": "Changed"}, "expected_revision": 99},
    )
    assert stale.status_code == 409
    updated = client.patch(
        f"/api/v1/resource/API%20Parent/{document['id']}", headers=headers,
        json={"data": {"title": "Changed"}, "expected_revision": 1},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["revision"] == 2

    deleted = client.delete(
        f"/api/v1/resource/API%20Parent/{document['id']}", headers=headers
    )
    assert deleted.status_code == 204
    assert client.get(
        f"/api/v1/resource/API%20Parent/{document['id']}"
    ).status_code == 404
    assert client.get("/api/v1/resource/Unknown").status_code == 404


def test_resource_api_blocks_installed_metadata_deletion(api_client):
    token = _login(api_client)
    response = api_client.delete(
        "/api/v1/resource/DocType/API%20Parent",
        headers={"x-csrf-token": token},
    )
    assert response.status_code == 403
    assert "Class C migration preview" in response.text
    assert api_client.get(
        "/api/v1/resource/DocType/API%20Parent"
    ).status_code == 200


def test_link_search_dynamic_target_rules_and_permissions(api_client):
    client = api_client
    token = _login(client)
    headers = {"x-csrf-token": token}
    client.post(
        "/api/v1/resource/API%20Target", headers=headers,
        json={"data": {"name": "target-1", "label": "Target One"}},
    )
    normal = client.get("/api/v1/search/link", params={
        "doctype": "API Target", "text": "Target", "source_doctype": "API Parent",
        "fieldname": "target", "limit": "10",
    })
    assert normal.status_code == 200, normal.text
    assert normal.json()["data"] == [{"value": "target-1", "label": "Target One"}]
    assert client.get("/api/v1/search/link", params={
        "doctype": "API Target", "source_doctype": "API Parent",
        "fieldname": "target_name", "dynamic_target": "Wrong",
    }).status_code == 400
    dynamic = client.get("/api/v1/search/link", params={
        "doctype": "API Target", "source_doctype": "API Parent",
        "fieldname": "target_name", "dynamic_target": "API Target",
    })
    assert dynamic.status_code == 200

    client.post("/logout")
    _login(client, "api-user", "User!12345")
    assert client.get("/api/v1/resource/API%20Parent").status_code == 403


def test_desk_forms_render_conditions_children_and_indexed_edit_names(api_client):
    client = api_client
    token = _login(client)
    headers = {"x-csrf-token": token}
    created = client.post(
        "/api/v1/resource/API%20Parent", headers=headers,
        json={"data": {
            "name": "desk-parent", "title": "Desk Parent",
            "lines": [{"item_code": "A"}, {"item_code": "B"}],
        }},
    )
    assert created.status_code == 201, created.text

    new_page = client.get("/records/API%20Parent/new")
    assert new_page.status_code == 200
    assert 'data-visible-when=' in new_page.text
    assert '"op": "present"' in new_page.text
    assert 'data-child-grid="lines"' in new_page.text
    assert 'data-selection-only="false"' in new_page.text
    assert "data-row-template" in new_page.text
    assert 'name="lines[__INDEX__][item_code]"' in new_page.text
    assert 'data-csrf-token="' in new_page.text

    edit_page = client.get("/records/API%20Parent/desk-parent/edit")
    assert edit_page.status_code == 200
    assert 'name="lines[0][item_code]"' in edit_page.text
    assert 'name="lines[1][item_code]"' in edit_page.text
    assert "data-add-row" in edit_page.text
    assert "data-remove-row" in edit_page.text
    assert 'data-field-shell="owner"' not in edit_page.text
    assert 'data-field-shell="created_at"' not in edit_page.text
