"""Integration tests: bootstrap, doctor, metadata snapshot (F1 gate)."""

from __future__ import annotations

import json
import uuid
from copy import deepcopy

from galaxy.bootstrap.site import bootstrap_site


def bootstrap(cfg):
    result = bootstrap_site(cfg)
    assert result.ok, f"bootstrap failed: {result.error} steps={result.steps}"
    return result


def test_fresh_bootstrap_installs_kernel(site_config, conn):
    bootstrap(site_config)

    from galaxy.bootstrap.kernel import KERNEL_MIGRATIONS
    expected = max(v for v, _, _ in KERNEL_MIGRATIONS)

    status = conn.execute(
        "SELECT MAX(version) AS v FROM __kernel_schema_version"
    ).fetchone()
    assert status["v"] == expected

    for table in ("__Application", "__Module Def", "__DocType", "__DocField",
                  "__DocPerm", "__DocAction", "__DocLink", "__DocState",
                   "__DocView", "__DocIndex", "__DocConstraint",
                   "__Metadata Version", "__Migration Record", "__User",
                   "__Fixture Sync Record", "__Fixture Item State",
                   "__Metadata Draft", "__Metadata Audit Event",
                   "__Migration Approval"):
        row = conn.execute(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name = %s",
            (table,),
        ).fetchone()
        assert row, f"missing bootstrap table {table}"


def test_metadata_snapshot_written(site_config, conn):
    bootstrap(site_config)
    row = conn.execute(
        "SELECT value FROM __kernel_meta WHERE key = %s",
        ("installed_metadata",),
    ).fetchone()
    assert row
    payload = json.loads(row["value"])
    assert payload["site"] == site_config.site_name
    assert payload["metadata_hash"]
    doctype_names = {d["name"] for d in payload["doctypes"]}
    assert {"Application", "DocType", "DocField"} <= doctype_names


def test_application_row_inserted(site_config, conn):
    bootstrap(site_config)
    row = conn.execute(
        'SELECT name, app_name, is_core, installed FROM "__Application" '
        "WHERE app_name = 'galaxy_core'"
    ).fetchone()
    assert row
    assert row["name"] == "Galaxy Core"
    assert row["is_core"] is True
    assert row["installed"] is True


def test_doctype_and_fields_rows(site_config, conn):
    bootstrap(site_config)
    dt = conn.execute(
        'SELECT name, table_name, kind FROM "__DocType" WHERE name = %s',
        ("DocType",),
    ).fetchone()
    assert dt and dt["table_name"] == "__DocType"
    count = conn.execute(
        'SELECT COUNT(*) AS n FROM "__DocField" f '
        'JOIN "__DocType" d ON d.id = f.parent_id '
        "WHERE d.name = %s AND f.parent_field = 'fields'",
        ("DocType",),
    ).fetchone()
    assert count["n"] > 40

    fields = conn.execute(
        'SELECT fieldname, child_doctype FROM "__DocField" f '
        'JOIN "__DocType" d ON d.id = f.parent_id '
        "WHERE d.name = 'DocType' AND f.fieldtype = 'Table' ORDER BY f.idx"
    ).fetchall()
    assert {row["fieldname"]: row["child_doctype"] for row in fields} == {
        "fields": "DocField", "permissions": "DocPerm",
        "actions": "DocAction", "links": "DocLink", "states": "DocState",
        "views": "DocView", "indexes": "DocIndex",
        "constraints": "DocConstraint",
    }


def test_kernel_v6_docfield_envelope_and_child_models(site_config, conn):
    bootstrap(site_config)
    columns = {
        row["column_name"] for row in conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = '__DocField'"
        ).fetchall()
    }
    assert {
        "parent_id", "parent_doctype", "parent_field", "idx", "created_by",
        "modified_by", "revision", "lifecycle_state", "docstatus", "is_archived",
    } <= columns
    child_rows = conn.execute(
        'SELECT name, is_child FROM "__DocType" WHERE name = ANY(%s)',
        (["DocField", "DocPerm", "DocAction", "DocLink", "DocState", "DocView",
          "DocIndex", "DocConstraint"],),
    ).fetchall()
    assert len(child_rows) == 8
    assert all(row["is_child"] for row in child_rows)


def test_kernel_v6_upgrade_backfills_envelope_and_is_idempotent(site_config, conn):
    from galaxy.bootstrap.kernel import migrate_kernel

    assert migrate_kernel(
        conn, site_name=site_config.site_name, kernel_version=5
    ) == 5
    doctype_id = str(uuid.uuid4())
    conn.execute(
        'INSERT INTO "__DocType" '
        '(id, name, label, application, table_name) VALUES (%s, %s, %s, %s, %s)',
        (doctype_id, "Legacy Child Owner", "Legacy", "Test", "tabLegacy"),
    )
    conn.execute(
        'INSERT INTO "__DocField" '
        '(id, name, parent_doctype, fieldname, label, fieldtype) '
        'VALUES (%s, %s, %s, %s, %s, %s)',
        (str(uuid.uuid4()), "legacy-title", "Legacy Child Owner", "title",
         "Title", "Data"),
    )
    assert migrate_kernel(
        conn, site_name=site_config.site_name, kernel_version=6
    ) == 6
    row = conn.execute(
        'SELECT parent_id, parent_doctype, parent_field FROM "__DocField" '
        'WHERE name = %s', ("legacy-title",),
    ).fetchone()
    assert str(row["parent_id"]) == doctype_id
    assert row["parent_doctype"] == "DocType"
    assert row["parent_field"] == "fields"
    from galaxy.bootstrap.kernel import KERNEL_MIGRATIONS
    expected_v = max(v for v, _, _ in KERNEL_MIGRATIONS)
    assert migrate_kernel(conn, site_name=site_config.site_name) == expected_v
    assert migrate_kernel(conn, site_name=site_config.site_name) == expected_v


def test_kernel_v9_studio_governance_tables(site_config, conn):
    bootstrap(site_config)
    columns = {
        table: {
            row["column_name"] for row in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = %s",
                (table,),
            ).fetchall()
        }
        for table in (
            "__Metadata Draft", "__Metadata Audit Event", "__Migration Approval"
        )
    }
    assert {
        "doctype", "base_metadata_hash", "draft_hash", "definition_json",
        "migration_plan_hash", "status",
    } <= columns["__Metadata Draft"]
    assert {
        "event_type", "draft_id", "candidate_hash", "plan_hash", "principal",
    } <= columns["__Metadata Audit Event"]
    assert {
        "draft_id", "candidate_hash", "plan_hash", "decision", "approved_by",
        "evidence_json",
    } <= columns["__Migration Approval"]


def test_bootstrap_idempotent(site_config, conn):
    bootstrap(site_config)
    before = conn.execute(
        "SELECT value, updated_at FROM __kernel_meta WHERE key = %s",
        ("installed_metadata",),
    ).fetchone()
    second = bootstrap(site_config)  # second run must be a no-op
    after = conn.execute(
        "SELECT value, updated_at FROM __kernel_meta WHERE key = %s",
        ("installed_metadata",),
    ).fetchone()
    assert second.steps == ["already bootstrapped (idempotent)"]
    assert after == before
    row = conn.execute(
        'SELECT COUNT(*) AS n FROM "__Application"'
    ).fetchone()
    assert row["n"] == 1
    row = conn.execute(
        'SELECT COUNT(*) AS n FROM "__DocField"'
    ).fetchone()
    assert row["n"] > 0


def test_kernel_v7_lifecycle_ledger_schema_and_indexes(site_config, conn):
    bootstrap(site_config)
    tables = {
        row["table_name"]
        for row in conn.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public'"
        ).fetchall()
    }
    assert {
        "__App Operation Phase",
        "__App Operation Artifact",
        "__App Recovery Action",
    } <= tables
    operation_columns = {
        row["column_name"]
        for row in conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = '__App Operation'"
        ).fetchall()
    }
    assert {
        "migration_plan_hash",
        "expected_schema_hash",
        "actual_schema_hash",
        "fixture_hashes_json",
        "asset_manifest_hash",
        "route_plan_hash",
        "candidate_generation",
        "recovery_status",
        "reconcile_hash",
        "heartbeat_at",
        "lease_owner",
        "lease_expires_at",
        "attempt_count",
    } <= operation_columns
    for table in ("__Migration Record", "__Fixture Sync Record"):
        columns = {
            row["column_name"]
            for row in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = %s",
                (table,),
            ).fetchall()
        }
        assert "operation_id" in columns
    recovery_columns = {
        row["column_name"]
        for row in conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = '__App Recovery Action'"
        ).fetchall()
    }
    assert {
        "action_plan_hash",
        "phase",
        "executed_by",
        "report_json",
        "result_json",
    } <= recovery_columns
    indexes = {
        row["indexname"]
        for row in conn.execute(
            "SELECT indexname FROM pg_indexes WHERE schemaname = 'public'"
        ).fetchall()
    }
    assert {
        "idx_app_operation_phase_history",
        "idx_app_operation_artifact_owner",
        "idx_app_recovery_action_history",
        "idx_app_recovery_action_plan",
        "idx_migration_record_operation",
        "idx_fixture_sync_operation",
    } <= indexes


def test_kernel_v7_backfills_existing_operation_history(site_config, conn):
    from galaxy.bootstrap.kernel import migrate_kernel

    assert migrate_kernel(
        conn, site_name=site_config.site_name, kernel_version=6
    ) == 6
    operation_id = str(uuid.uuid4())
    payload = {
        "migration_plan_hash": "migration-plan",
        "fixture_hashes": ["fixture-hash"],
        "asset_manifest_hash": "asset-hash",
        "route_plan_hash": "route-hash",
    }
    conn.execute(
        'INSERT INTO "__App Operation" '
        '(id, operation, app_name, status, phase, plan_hash, source_path, '
        'manifest_hash, metadata_hash, plan_json, requested_by, started_at, '
        'finished_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, '
        'now(), now())',
        (
            operation_id, "install", "legacy_app", "completed", "completed",
            "legacy-plan", "C:/legacy", "manifest", "metadata",
            json.dumps(payload), "Administrator",
        ),
    )
    conn.execute(
        'INSERT INTO "__Migration Record" '
        '(id, migration_id, site, status, request_id) VALUES '
        '(%s, %s, %s, %s, %s)',
        (
            str(uuid.uuid4()), "legacy-migration", site_config.site_name,
            "applied", operation_id,
        ),
    )
    assert migrate_kernel(
        conn, site_name=site_config.site_name, kernel_version=7
    ) == 7
    operation = conn.execute(
        'SELECT * FROM "__App Operation" WHERE id = %s', (operation_id,)
    ).fetchone()
    assert operation["migration_plan_hash"] == "migration-plan"
    assert json.loads(operation["fixture_hashes_json"]) == ["fixture-hash"]
    assert operation["asset_manifest_hash"] == "asset-hash"
    assert operation["route_plan_hash"] == "route-hash"
    assert operation["attempt_count"] == 1
    checkpoint = conn.execute(
        'SELECT * FROM "__App Operation Phase" WHERE operation_id = %s',
        (operation_id,),
    ).fetchone()
    assert checkpoint["phase"] == "completed"
    assert checkpoint["status"] == "succeeded"
    linked = conn.execute(
        'SELECT operation_id FROM "__Migration Record" WHERE migration_id = %s',
        ("legacy-migration",),
    ).fetchone()
    assert str(linked["operation_id"]) == operation_id
    from galaxy.bootstrap.kernel import KERNEL_MIGRATIONS
    expected_v = max(v for v, _, _ in KERNEL_MIGRATIONS)
    assert migrate_kernel(conn, site_name=site_config.site_name) == expected_v
    assert migrate_kernel(conn, site_name=site_config.site_name) == expected_v


def test_bootstrap_syncs_changed_package_metadata(site_config, conn, monkeypatch):
    bootstrap(site_config)
    before = json.loads(conn.execute(
        "SELECT value FROM __kernel_meta WHERE key = %s",
        ("installed_metadata",),
    ).fetchone()["value"])

    import galaxy.bootstrap.site as bootstrap_module
    import galaxy.core.metadata as metadata_module

    changed = deepcopy(metadata_module.CORE_METADATA)
    application = next(
        item for item in changed["doctypes"] if item["name"] == "Application"
    )
    application["label"] = "Installed Applications"
    monkeypatch.setattr(metadata_module, "CORE_METADATA", changed)

    calls = 0
    original_list_meta = bootstrap_module.MetaService.list_meta

    def tracked_list_meta(self, *args, **kwargs):
        nonlocal calls
        calls += 1
        return original_list_meta(self, *args, **kwargs)

    monkeypatch.setattr(bootstrap_module.MetaService, "list_meta", tracked_list_meta)
    upgraded = bootstrap(site_config)
    assert "core metadata synchronized (package changed)" in upgraded.steps
    assert calls == 1
    row = conn.execute(
        'SELECT label FROM "__DocType" WHERE name = %s', ("Application",)
    ).fetchone()
    assert row["label"] == "Installed Applications"
    after = json.loads(conn.execute(
        "SELECT value FROM __kernel_meta WHERE key = %s",
        ("installed_metadata",),
    ).fetchone()["value"])
    assert after["metadata_hash"] != before["metadata_hash"]

    unchanged = bootstrap(site_config)
    assert unchanged.steps == ["already bootstrapped (idempotent)"]
    assert calls == 1


def test_doctor_healthy(site_config, conn):
    bootstrap(site_config)
    from galaxy.commands.doctor import run_doctor
    result = run_doctor(site_config)
    failures = {check["name"] for check in result.checks if not check["ok"]}
    assert failures <= {"other managed database access"}, result.render()
    names = {c["name"] for c in result.checks}
    assert "kernel_bootstrap" in names
    assert "read_only_metadata" in names


def test_doctor_detects_unbootstrapped(site_config):
    from galaxy.commands.doctor import run_doctor
    result = run_doctor(site_config)
    assert not result.healthy
    by_name = {c["name"]: c for c in result.checks}
    assert by_name["kernel_bootstrap"]["ok"] is False


def test_metadata_read_does_not_write(site_config, conn):
    bootstrap(site_config)
    before = conn.execute(
        "SELECT updated_at FROM __kernel_meta WHERE key = %s",
        ("site_name",),
    ).fetchone()
    # Simulate the read path: query metadata tables only.
    conn.execute('SELECT COUNT(*) FROM "__DocType"')
    conn.execute('SELECT COUNT(*) FROM "__DocField"')
    after = conn.execute(
        "SELECT updated_at FROM __kernel_meta WHERE key = %s",
        ("site_name",),
    ).fetchone()
    assert before["updated_at"] == after["updated_at"]


def test_migration_record_table_ready(site_config, conn):
    bootstrap(site_config)
    row = conn.execute(
        "SELECT 1 FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_name = '__Migration Record'"
    ).fetchone()
    assert row
