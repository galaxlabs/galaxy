"""Live PostgreSQL checks for F6 doctor integration."""

from __future__ import annotations

import json
import uuid

from galaxy.bootstrap.site import bootstrap_site

from galaxy.commands.doctor import run_doctor


def _checks(result):
    return {check["name"]: check for check in result.checks}


def test_doctor_reports_clean_f6_runtime(site_config, conn):
    assert bootstrap_site(site_config).ok

    result = run_doctor(site_config)
    checks = _checks(result)

    failures = {check["name"] for check in result.checks if not check["ok"]}
    assert failures <= {"other managed database access"}, result.render()
    assert checks["installed_app_consistency"]["ok"]
    assert checks["app_operation_state"]["ok"]
    assert checks["fixture_failed_state"]["ok"]
    assert checks["active_asset_manifest_hashes"]["ok"]
    assert checks["active_website_routes"]["ok"]


def test_doctor_detects_failed_runtime_state(site_config, conn):
    assert bootstrap_site(site_config).ok
    operation_id = str(uuid.uuid4())
    conn.execute(
        'INSERT INTO "__App Operation" '
        "(id, operation, app_name, status, phase, plan_hash, source_path, "
        "manifest_hash, metadata_hash, plan_json, requested_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            operation_id,
            "install",
            "broken_app",
            "failed",
            "migration",
            "failed-plan",
            "apps/broken_app",
            "manifest",
            "metadata",
            "{}",
            "Administrator",
        ),
    )
    conn.execute(
        'INSERT INTO "__Asset Manifest" '
        "(id, app_name, app_version, manifest_hash, manifest_json, status, active, operation_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, TRUE, %s)",
        (str(uuid.uuid4()), "broken_app", "1.0.0", "wrong", "[]", "active", operation_id),
    )
    generation_id = str(uuid.uuid4())
    conn.execute(
        'INSERT INTO "__Installed Application" '
        "(id, app_name, application, installed_version, manifest_hash, metadata_hash, "
        "active_generation, source_path, operation_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            str(uuid.uuid4()),
            "broken_app",
            "Broken App",
            "1.0.0",
            "manifest",
            "metadata",
            generation_id,
            "apps/broken_app",
            operation_id,
        ),
    )
    conn.execute(
        'INSERT INTO "__Installed App Dependency" '
        "(id, app_name, dependency_app, version_constraint, resolved_version, "
        "dependency_hash, snapshot_json, operation_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (
            str(uuid.uuid4()),
            "broken_app",
            "missing_app",
            ">=1.0.0",
            "1.0.0",
            "dependency",
            "{}",
            operation_id,
        ),
    )
    conn.execute(
        'INSERT INTO "__Fixture Sync Record" '
        "(id, application, fixture_set, fixture_version, fixture_hash, plan_hash, "
        "status, operations_json, executed_by, started_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, now())",
        (
            str(uuid.uuid4()),
            "Broken App",
            "base",
            "1.0.0",
            "fixture",
            "fixture-plan",
            "failed",
            "[]",
            "Administrator",
        ),
    )
    conn.execute(
        'INSERT INTO "__Website Route Registry" '
        "(id, route, canonical_route, app_name, app_version, source_path, content_hash, "
        "route_json, status, active, operation_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, %s)",
        (
            str(uuid.uuid4()),
            "/api/private-page",
            "/api/private-page",
            "broken_app",
            "1.0.0",
            "private.html",
            "content",
            json.dumps({"route": "/api/private-page"}),
            "active",
            operation_id,
        ),
    )
    conn.commit()

    checks = _checks(run_doctor(site_config))

    assert not checks["app_operation_state"]["ok"]
    assert "failed=1" in checks["app_operation_state"]["detail"]
    assert not checks["installed_app_consistency"]["ok"]
    assert "missing_app is unavailable" in checks["installed_app_consistency"]["detail"]
    assert not checks["fixture_failed_state"]["ok"]
    assert "1 failed fixture sync" in checks["fixture_failed_state"]["detail"]
    assert not checks["active_asset_manifest_hashes"]["ok"]
    assert "hash mismatch" in checks["active_asset_manifest_hashes"]["detail"]
    assert not checks["active_website_routes"]["ok"]
    assert "protected first segment" in checks["active_website_routes"]["detail"]


def test_doctor_reports_missing_v5_tables_without_crashing(site_config, conn):
    assert bootstrap_site(site_config).ok
    for table in (
        "__Installed Application",
        "__Installed App Dependency",
        "__App Operation",
        "__Installed Metadata Generation",
        "__Asset Manifest",
        "__Website Route Registry",
    ):
        conn.execute(f'DROP TABLE "{table}" CASCADE')
    conn.commit()

    result = run_doctor(site_config)
    checks = _checks(result)

    assert not result.healthy
    assert not checks["lifecycle table __Installed Application"]["ok"]
    assert "bootstrap or upgrade" in checks["lifecycle table __Installed Application"]["detail"]
    assert not checks["installed_app_consistency"]["ok"]


def test_doctor_reports_runtime_tables_on_unbootstrapped_site(site_config):
    result = run_doctor(site_config)
    checks = _checks(result)

    assert not result.healthy
    assert not checks["lifecycle table __Installed Application"]["ok"]
    assert not checks["fixture table __Fixture Sync Record"]["ok"]
    assert "required lifecycle tables missing" in checks["app_operation_state"]["detail"]
