"""Live PostgreSQL fixture mode, ownership, safety, and audit tests."""

from __future__ import annotations

import json
import uuid

import pytest
from galaxy.bootstrap.site import bootstrap_site
from galaxy.fixtures import (
    FixtureService,
    FixtureValidationError,
    StaleFixturePlanError,
    parse_fixture_text,
)


def _bootstrap(config):
    result = bootstrap_site(config)
    assert result.ok, result.error


def _install_demo_meta(conn):
    doctype_id = str(uuid.uuid4())
    conn.execute(
        'CREATE TABLE "tabFixture Demo" ('
        'id UUID PRIMARY KEY, name TEXT NOT NULL UNIQUE, label TEXT NOT NULL, '
        'enabled BOOLEAN NOT NULL, private_note TEXT)'
    )
    conn.execute(
        'INSERT INTO "__DocType" '
        '(id, name, label, application, kind, table_name) '
        'VALUES (%s, %s, %s, %s, %s, %s)',
        (doctype_id, "Fixture Demo", "Fixture Demo", "demo_app", "master", "tabFixture Demo"),
    )
    for index, (fieldname, fieldtype, sensitive) in enumerate((
        ("label", "Data", False),
        ("enabled", "Check", False),
        ("private_note", "Data", True),
    ), start=1):
        conn.execute(
            'INSERT INTO "__DocField" '
            '(id, name, parent_id, parent_doctype, parent_field, fieldname, '
            'label, fieldtype, idx, sensitive) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (
                str(uuid.uuid4()), f"fixture-demo-{fieldname}", doctype_id,
                "DocType", "fields", fieldname, fieldname, fieldtype, index,
                sensitive,
            ),
        )
    conn.commit()


def _fixture(
    mode: str,
    items: list[tuple[str, str]],
    *,
    name: str,
    include_children: bool = False,
    fields: list[str] | None = None,
    doctype: str = "Fixture Demo",
):
    selected = fields or ["name", "label", "enabled"]
    return parse_fixture_text(json.dumps({
        "schema_version": 1,
        "fixture_set": name,
        "version": "1",
        "rules": [{
            "doctype": doctype,
            "filters": {},
            "fields": selected,
            "identity_key": ["name"],
            "sync_mode": mode,
            "order": 10,
            "include_children": include_children,
            "items": [
                {
                    "identity": {"name": key},
                    "values": {
                        field: (
                            key if field == "name" else label if field == "label"
                            else True if field == "enabled" else "secret"
                        )
                        for field in selected
                    },
                }
                for key, label in items
            ],
        }],
    }))


@pytest.fixture()
def fixture_service(site_config, conn):
    _bootstrap(site_config)
    _install_demo_meta(conn)
    return FixtureService(conn, site_config.identity)


def _sync(service, fixture_set):
    plan = service.preview("demo_app", fixture_set)
    return service.sync("demo_app", fixture_set, plan.plan_hash)


def test_all_non_destructive_modes_and_idempotency(fixture_service):
    service = fixture_service
    merged = _fixture("merge", [("merge", "One")], name="merge")
    assert _sync(service, merged).created == 1
    assert _sync(service, merged).skipped == 1
    changed = _fixture("merge", [("merge", "Two")], name="merge")
    assert _sync(service, changed).updated == 1

    service.conn.execute(
        'INSERT INTO "tabFixture Demo" VALUES (%s, %s, %s, %s, %s)',
        (str(uuid.uuid4()), "create", "Local", True, None),
    )
    service.conn.execute(
        'INSERT INTO "tabFixture Demo" VALUES (%s, %s, %s, %s, %s)',
        (str(uuid.uuid4()), "update", "Before", True, None),
    )
    service.conn.commit()
    create_only = _fixture("create_only", [("create", "Fixture")], name="create")
    assert _sync(service, create_only).skipped == 1
    update_existing = _fixture(
        "update_existing", [("update", "After"), ("missing", "Missing")],
        name="update",
    )
    result = _sync(service, update_existing)
    assert (result.updated, result.skipped) == (1, 1)
    rows = service.conn.execute(
        'SELECT name, label FROM "tabFixture Demo" '
        'WHERE name IN (%s, %s, %s) ORDER BY name',
        ("create", "missing", "update"),
    ).fetchall()
    assert rows == [
        {"name": "create", "label": "Local"},
        {"name": "update", "label": "After"},
    ]


def test_stale_plan_is_rejected(fixture_service):
    service = fixture_service
    fixture_set = _fixture("merge", [("stale", "Fixture")], name="stale")
    plan = service.preview("demo_app", fixture_set)
    service.conn.execute(
        'INSERT INTO "tabFixture Demo" VALUES (%s, %s, %s, %s, %s)',
        (str(uuid.uuid4()), "stale", "Concurrent", True, None),
    )
    with pytest.raises(StaleFixturePlanError):
        service.sync("demo_app", fixture_set, plan.plan_hash)


def test_protected_replace_deletes_only_owned_and_preserves_untracked(fixture_service):
    service = fixture_service
    original = _fixture(
        "protected_replace", [("owned-a", "A"), ("owned-b", "B")], name="replace",
    )
    assert _sync(service, original).created == 2
    service.conn.execute(
        'INSERT INTO "tabFixture Demo" VALUES (%s, %s, %s, %s, %s)',
        (str(uuid.uuid4()), "local", "Local", True, None),
    )
    service.conn.commit()
    reduced = _fixture("protected_replace", [("owned-a", "A")], name="replace")
    assert _sync(service, reduced).deleted == 1
    names = [row["name"] for row in service.conn.execute(
        'SELECT name FROM "tabFixture Demo" ORDER BY name'
    ).fetchall()]
    assert names == ["local", "owned-a"]


def test_protected_replace_reports_divergence_without_mutating(fixture_service):
    service = fixture_service
    original = _fixture("protected_replace", [("owned", "Original")], name="conflict")
    _sync(service, original)
    service.conn.execute(
        'UPDATE "tabFixture Demo" SET label = %s WHERE name = %s',
        ("Local Edit", "owned"),
    )
    service.conn.commit()
    empty = _fixture("protected_replace", [], name="conflict")
    result = _sync(service, empty)
    assert (result.status, result.conflicts) == ("conflict", 1)
    assert service.conn.execute(
        'SELECT label FROM "tabFixture Demo" WHERE name = %s', ("owned",)
    ).fetchone()["label"] == "Local Edit"


def test_forbidden_sensitive_and_children_are_rejected(fixture_service):
    service = fixture_service
    with pytest.raises(FixtureValidationError, match="non-sensitive"):
        service.validate(_fixture(
            "merge", [("unsafe", "Unsafe")], name="sensitive",
            fields=["name", "label", "enabled", "private_note"],
        ))
    with pytest.raises(FixtureValidationError, match="DocumentService"):
        service.validate(_fixture(
            "merge", [("child", "Child")], name="children", include_children=True,
        ))
    service.conn.execute(
        'UPDATE "__DocType" SET name = %s WHERE name = %s',
        ("Session", "Fixture Demo"),
    )
    service.conn.commit()
    service.meta_service.invalidate()
    with pytest.raises(FixtureValidationError, match="forbidden fixture category"):
        service.validate(_fixture(
            "merge", [("session", "Session")], name="session", doctype="Session",
        ))


def test_export_is_deterministic_and_audit_tables_are_populated(fixture_service):
    service = fixture_service
    fixture_set = _fixture(
        "merge", [("zeta", "Zeta"), ("alpha", "Alpha")], name="export",
    )
    result = _sync(service, fixture_set)
    first = service.export(fixture_set)
    second = service.export(fixture_set)
    assert first == second
    assert [
        item["identity"]["name"]
        for item in json.loads(first)["rules"][0]["items"]
    ] == ["alpha", "zeta"]
    audit = service.conn.execute(
        'SELECT status, created_count FROM "__Fixture Sync Record" WHERE id = %s',
        (result.sync_id,),
    ).fetchone()
    assert audit == {"status": "applied", "created_count": 2}
    assert service.conn.execute(
        'SELECT COUNT(*) AS count FROM "__Fixture Item State" '
        'WHERE application = %s AND fixture_set = %s',
        ("demo_app", "export"),
    ).fetchone()["count"] == 2
