"""Live PostgreSQL coverage for the shared document aggregate runtime."""

from __future__ import annotations

import uuid

import pytest
from galaxy.bootstrap.site import bootstrap_site
from galaxy.document import (
    Document,
    DocumentConflictError,
    DocumentContext,
    DocumentPermissionError,
    DocumentService,
    DocumentValidationError,
)
from galaxy.model.meta_service import MetaService


def _doctype(conn, name, table, fields, *, child=False):
    doctype_id = str(uuid.uuid4())
    conn.execute(
        'INSERT INTO "__DocType" '
        '(id, name, label, application, module, storage_mode, table_name, is_child) '
        "VALUES (%s, %s, %s, 'Galaxy Core', 'Core', 'table', %s, %s)",
        (doctype_id, name, name, table, child),
    )
    for idx, definition in enumerate(fields, start=1):
        values = {
            "fieldtype": "Data", "required": False, "nullable": True,
            "read_only": False, "immutable": False, "sensitive": False,
            **definition,
        }
        conn.execute(
            'INSERT INTO "__DocField" '
            '(id, name, parent_id, parent_doctype, parent_field, fieldname, label, '
            'fieldtype, idx, required, nullable, read_only, immutable, sensitive, '
            'length, options, relation_target, dynamic_link_source, child_doctype, '
            'depends_on, visible_when, required_when, read_only_when) '
            'VALUES (%s, %s, %s, \'DocType\', \'fields\', %s, %s, %s, %s, %s, '
            '%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (
                str(uuid.uuid4()), f"{name}-{values['fieldname']}", doctype_id,
                values["fieldname"], values.get("label", values["fieldname"]),
                values["fieldtype"], idx, values["required"], values["nullable"],
                values["read_only"], values["immutable"], values["sensitive"],
                values.get("length"), values.get("options"),
                values.get("relation_target"), values.get("dynamic_link_source"),
                values.get("child_doctype"),
                values.get("depends_on"), values.get("visible_when"),
                values.get("required_when"), values.get("read_only_when"),
            ),
        )
    conn.execute(
        'INSERT INTO "__Metadata Version" '
        '(id, doctype, metadata_version, metadata_hash, customization_version) '
        'VALUES (%s, %s, 1, %s, 0)',
        (str(uuid.uuid4()), name, uuid.uuid4().hex),
    )


def _system_columns(*, child=False):
    columns = """
        id UUID PRIMARY KEY, name TEXT NOT NULL UNIQUE,
        owner TEXT, created_at TIMESTAMPTZ, created_by TEXT,
        modified_at TIMESTAMPTZ, modified_by TEXT,
        revision INTEGER NOT NULL DEFAULT 0,
        lifecycle_state TEXT, docstatus INTEGER, is_archived BOOLEAN
    """
    if child:
        columns += ", parent_id UUID NOT NULL, parent_doctype TEXT NOT NULL, parent_field TEXT NOT NULL, idx INTEGER NOT NULL"
    return columns


@pytest.fixture()
def documents(site_config, conn):
    result = bootstrap_site(site_config)
    assert result.ok, result.error
    conn.execute(f'CREATE TABLE "tabDS Target" ({_system_columns()}, label TEXT NOT NULL)')
    conn.execute(
        f'CREATE TABLE "tabDS Line" ({_system_columns(child=True)}, '
        'item_code TEXT NOT NULL, quantity INTEGER)'
    )
    conn.execute(
        f'CREATE TABLE "tabDS Selection" ({_system_columns(child=True)}, '
        'selected TEXT NOT NULL)'
    )
    conn.execute(
        f'CREATE TABLE "tabDS Parent" ({_system_columns()}, title TEXT NOT NULL, '
        'status TEXT, target TEXT, target_type TEXT, target_name TEXT, tags TEXT, '
        'locked_note TEXT, secret_note TEXT, resolution TEXT, approval_note TEXT)'
    )
    _doctype(conn, "DS Target", "tabDS Target", [
        {"fieldname": "label", "required": True, "nullable": False},
    ])
    _doctype(conn, "DS Line", "tabDS Line", [
        {"fieldname": "item_code", "required": True, "nullable": False, "length": 12},
        {"fieldname": "quantity", "fieldtype": "Int"},
    ], child=True)
    _doctype(conn, "DS Selection", "tabDS Selection", [
        {
            "fieldname": "selected", "fieldtype": "Link", "options": "DS Target",
            "required": True, "nullable": False,
        },
    ], child=True)
    _doctype(conn, "DS Parent", "tabDS Parent", [
        {"fieldname": "title", "required": True, "nullable": False, "length": 20},
        {"fieldname": "status", "fieldtype": "Select", "options": "Open\nClosed"},
        {"fieldname": "target", "fieldtype": "Link", "options": "DS Target"},
        {"fieldname": "target_type"},
        {
            "fieldname": "target_name", "fieldtype": "Dynamic Link",
            "options": "target_type", "dynamic_link_source": "target_type",
        },
        {"fieldname": "tags", "fieldtype": "Multi Select", "options": "Red\nBlue"},
        {"fieldname": "locked_note", "read_only": True},
        {"fieldname": "secret_note", "sensitive": True},
        {
            "fieldname": "resolution",
            "required_when": '{"op":"==","args":[{"field":"status"},{"literal":"Closed"}]}'
        },
        {
            "fieldname": "approval_note",
            "read_only_when": '{"op":"==","args":[{"field":"status"},{"literal":"Closed"}]}'
        },
        {"fieldname": "lines", "fieldtype": "Table", "child_doctype": "DS Line"},
        {
            "fieldname": "selections", "fieldtype": "Table MultiSelect",
            "child_doctype": "DS Selection",
        },
    ])
    conn.commit()
    service = DocumentService(
        conn, site_config.identity, MetaService(conn, site_config.identity)
    )
    context = DocumentContext(
        site_config.site_name,
        site_config.identity.fingerprint,
        principal="Administrator",
    )
    target = service.create(context, "DS Target", {"name": "target-1", "label": "Target"})
    return service, context, target


def _parent_payload():
    return {
        "name": "parent-1", "title": "Parent", "status": "Open",
        "target": "target-1", "target_type": "DS Target", "target_name": "target-1",
        "tags": ["Red", "Blue"],
        "lines": [
            {"item_code": "A", "quantity": 1},
            {"item_code": "B", "quantity": 2},
        ],
        "selections": [{"selected": "target-1"}],
    }


def test_parent_children_atomic_reload_reorder_remove_and_delete(documents):
    service, context, _ = documents
    created = service.create(context, "DS Parent", _parent_payload())
    assert created.revision == 1
    assert created.data["tags"] == ("Red", "Blue")
    assert [row["item_code"] for row in created.data["lines"]] == ["A", "B"]

    first, second = created.data["lines"]
    updated = service.update(
        context, "DS Parent", created.id,
        {
            "title": "Reordered",
            "lines": [
                {"id": second["id"], "item_code": "B", "quantity": 3},
                {"id": first["id"], "item_code": "A", "quantity": 1},
            ],
            "selections": [{"id": created.data["selections"][0]["id"], "selected": "target-1"}],
        },
        expected_revision=1,
    )
    assert [row["item_code"] for row in updated.data["lines"]] == ["B", "A"]
    removed = service.update(
        context, "DS Parent", created.id,
        {"lines": [{"id": second["id"], "item_code": "B", "quantity": 3}]},
        expected_revision=2,
    )
    assert [row["item_code"] for row in removed.data["lines"]] == ["B"]

    with pytest.raises(DocumentValidationError):
        service.update(
            context, "DS Parent", created.id,
            {"title": "Must Roll Back", "lines": [{"item_code": "", "quantity": 9}]},
            expected_revision=3,
        )
    assert service.get(context, "DS Parent", created.id).data["title"] == "Reordered"

    service.delete(context, "DS Parent", created.id)
    assert conn_count(service, '"tabDS Line"') == 0
    assert conn_count(service, '"tabDS Selection"') == 0


def conn_count(service, table):
    return service.conn.execute(f"SELECT COUNT(*) AS count FROM {table}").fetchone()["count"]


def test_validation_links_multiselect_selection_and_write_guards(documents):
    service, context, _ = documents
    bad_payloads = [
        {**_parent_payload(), "name": "missing-required", "title": ""},
        {**_parent_payload(), "name": "bad-option", "status": "Unknown"},
        {**_parent_payload(), "name": "bad-link", "target": "missing"},
        {**_parent_payload(), "name": "bad-dynamic", "target_type": "Missing Type"},
        {**_parent_payload(), "name": "bad-multi", "tags": ["Green"]},
        {
            **_parent_payload(), "name": "bad-selection",
            "selections": [{"selected": "target-1", "extra": "no"}],
        },
        {**_parent_payload(), "name": "unknown", "unknown": True},
        {**_parent_payload(), "name": "readonly", "locked_note": "no"},
        {**_parent_payload(), "name": "sensitive", "secret_note": "no"},
    ]
    for payload in bad_payloads:
        with pytest.raises(DocumentValidationError):
            service.create(context, "DS Parent", payload)
    assert conn_count(service, '"tabDS Parent"') == 0


def test_optimistic_conflict_permission_denial_and_list(documents):
    service, context, _ = documents
    assert service.new(context, "DS Parent").is_new is True
    created = service.create(context, "DS Parent", _parent_payload())
    changed = service.update(
        context, "DS Parent", created.name, {"title": "Changed"}, expected_revision=1
    )
    assert changed.revision == 2
    with pytest.raises(DocumentConflictError):
        service.update(
            context, "DS Parent", created.id, {"title": "Stale"}, expected_revision=1
        )
    saved_data = changed.to_dict()
    saved_data["title"] = "Saved"
    saved = service.save(context, Document("DS Parent", saved_data), expected_revision=2)
    assert saved.data["title"] == "Saved"
    result = service.list(context, "DS Parent", {"filters": {"status": "Open"}})
    assert result.total == 1
    archived = service.archive(context, "DS Parent", created.id)
    assert archived.data["is_archived"] is True
    assert service.list(context, "DS Parent").total == 0
    assert service.list(context, "DS Parent", {"include_archived": True}).total == 1
    denied = DocumentContext(
        context.site, context.fingerprint, principal="ordinary-user"
    )
    with pytest.raises(DocumentPermissionError):
        service.get(denied, "DS Parent", created.id)


def test_conditional_required_and_read_only_rules_are_server_enforced(documents):
    service, context, _ = documents
    payload = {**_parent_payload(), "status": "Closed"}
    with pytest.raises(DocumentValidationError, match=r"resolution.*required"):
        service.create(context, "DS Parent", payload)
    payload["resolution"] = "Resolved"
    payload["approval_note"] = "client cannot set this"
    with pytest.raises(DocumentValidationError, match=r"approval_note.*read-only"):
        service.create(context, "DS Parent", payload)

    created = service.create(context, "DS Parent", _parent_payload())
    with pytest.raises(DocumentValidationError, match=r"resolution.*required"):
        service.update(
            context, "DS Parent", created.id, {"status": "Closed"},
            expected_revision=1,
        )


def test_core_doctype_aggregate_loading(site_config, conn):
    result = bootstrap_site(site_config)
    assert result.ok, result.error
    context = DocumentContext(
        site_config.site_name,
        site_config.identity.fingerprint,
        principal="Administrator",
    )
    document = DocumentService(
        conn, site_config.identity, MetaService(conn, site_config.identity)
    ).get(context, "DocType", "DocType")
    assert document.name == "DocType"
    assert document.data["fields"]
    assert document.data["fields"][0]["parent_doctype"] == "DocType"
    for collection in ("permissions", "actions", "links", "states", "views", "indexes", "constraints"):
        assert collection in document.data
