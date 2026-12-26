"""Live PostgreSQL tests for persistent F6 application lifecycle."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from galaxy.app_runtime import (
    AppService,
    AppServiceError,
    LifecycleRecoveryService,
    RecoveryApproval,
    RecoveryContext,
)
from galaxy.bootstrap.site import bootstrap_site
from galaxy.db.engine import default_registry
from galaxy.migration import MigrationService
from galaxy.model.meta_service import MetaService

from galaxy.database import connect_site


def _write_app(
    root: Path,
    app_name: str,
    version: str,
    *,
    label: str | None = None,
    fields: list[dict] | None = None,
    dependencies: list[dict] | None = None,
    route: bool = False,
    fixtures: bool = False,
    assets: bool = False,
) -> Path:
    label = label or app_name.replace("_", " ").title()
    app = root / app_name
    module = app / "modules" / "sales"
    doctype = module / "doctypes" / f"{label} Record"
    for directory in (doctype, app / "fixtures", app / "public", app / "www"):
        directory.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": 1,
        "app_name": app_name,
        "label": label,
        "version": version,
        "publisher": "Galaxy Tests",
        "framework": {"min": "0.1.0", "max": "0.1.0"},
        "dependencies": dependencies or [],
        "required_db_capabilities": [],
        "tenancy_compatibility": ["database_per_site"],
        "modules": ["sales"],
        "fixture_sets": ["fixtures/base.json"] if fixtures else [],
        "public_assets": ["public/app.css"] if assets else [],
        "www_pages": ["www/index.html"] if route else [],
    }
    (app / "app.json").write_text(json.dumps(manifest), encoding="utf-8")
    (module / "module.json").write_text(
        json.dumps({"name": "sales", "label": "Sales"}), encoding="utf-8"
    )
    definition = {
        "name": f"{label} Record",
        "label": f"{label} Record",
        "application": label,
        "module": "sales",
        "storage_mode": "table",
        "table_name": "tab" + app_name.title().replace("_", "") + "Record",
        "fields": fields or [
            {"fieldname": "code", "label": "Code", "fieldtype": "Data"},
            {"fieldname": "title", "label": "Title", "fieldtype": "Data"},
        ],
    }
    (doctype / f"{label} Record.json").write_text(json.dumps(definition), encoding="utf-8")
    if route:
        (app / "www" / "index.html").write_text(f"<h1>{app_name}</h1>", encoding="utf-8")
    if assets:
        (app / "public" / "app.css").write_text(
            f"/* {app_name} {version} */\n", encoding="utf-8"
        )
    if fixtures:
        fixture = {
            "schema_version": 1,
            "fixture_set": "base",
            "version": version,
            "rules": [{
                "doctype": f"{label} Record",
                "filters": {},
                "fields": ["code", "title"],
                "identity_key": ["code"],
                "sync_mode": "merge",
                "order": 10,
                "include_children": False,
                "items": [{
                    "identity": {"code": "seed"},
                    "values": {"code": "seed", "title": "Seed"},
                }],
            }],
        }
        (app / "fixtures" / "base.json").write_text(json.dumps(fixture), encoding="utf-8")
    return app


def _service(site_config, conn, root: Path, **kwargs) -> AppService:
    result = bootstrap_site(site_config)
    assert result.ok, result.error
    handle = default_registry().create_engine(site_config)
    migration = MigrationService(
        MetaService(conn, site_config.identity), handle, site_config.identity
    )
    return AppService(
        [root],
        conn=conn,
        migration_service=migration,
        identity=site_config.identity,
        **kwargs,
    )


def test_live_install_upgrade_overlay_disable_enable_and_stale(site_config, conn, tmp_path):
    root = tmp_path / "apps"
    root.mkdir()
    app = _write_app(root, "lifecycle_demo", "0.1.0", fixtures=True)
    service = _service(site_config, conn, root)

    install = service.plan_install(app)
    result = service.install_app(install.plan_hash)
    assert result["status"] == "completed"
    phase_rows = conn.execute(
        'SELECT phase, status FROM "__App Operation Phase" '
        'WHERE operation_id = %s ORDER BY entered_at, attempt',
        (install.operation_id,),
    ).fetchall()
    assert {row["phase"] for row in phase_rows} == {
        "validate",
        "migration",
        "fixtures",
        "asset_stage",
        "asset_publish",
        "route_stage",
        "activation",
        "completed",
    }
    assert all(row["status"] == "succeeded" for row in phase_rows)
    assert result["lease_owner"] is None
    assert result["lease_expires_at"] is None
    assert service.installed("lifecycle_demo")["installed_version"] == "0.1.0"
    assert service.migration_service.meta_service.get_meta("Lifecycle Demo Record")

    conn.execute(
        'INSERT INTO "__Custom Field" '
        '(id, name, target_doctype, fieldname, label, fieldtype, idx, enabled) '
        'VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)',
        (
            str(uuid.uuid4()), "lifecycle-demo-note", "Lifecycle Demo Record",
            "local_note", "Local Note", "Data", 20,
        ),
    )
    conn.commit()
    _write_app(
        root,
        "lifecycle_demo",
        "0.2.0",
            fields=[
                {"fieldname": "code", "label": "Code", "fieldtype": "Data"},
                {"fieldname": "title", "label": "Title", "fieldtype": "Data"},
                {"fieldname": "description", "label": "Description", "fieldtype": "Data"},
        ],
        fixtures=True,
    )
    upgrade = service.plan_upgrade(app)
    service.upgrade_app(upgrade.plan_hash)
    meta = service.migration_service.meta_service.get_meta("Lifecycle Demo Record")
    assert {"description", "local_note"} <= set(meta.field_map)

    conn.execute(
        'INSERT INTO "tabLifecycleDemoRecord" (id, name, code, local_note) '
        'VALUES (%s, %s, %s, %s)',
        (str(uuid.uuid4()), "retained", "retained", "overlay value"),
    )
    conn.commit()
    service.uninstall_app("lifecycle_demo")
    with pytest.raises(KeyError):
        service.migration_service.meta_service.get_meta("Lifecycle Demo Record")
    assert conn.execute('SELECT COUNT(*) AS n FROM "tabLifecycleDemoRecord"').fetchone()["n"] >= 1
    assert service.operation_history("lifecycle_demo")
    service.enable_app("lifecycle_demo")
    assert service.migration_service.meta_service.get_meta("Lifecycle Demo Record")

    _write_app(root, "stale_demo", "0.1.0")
    stale_path = root / "stale_demo"
    stale = service.plan_install(stale_path)
    data = json.loads((stale_path / "app.json").read_text(encoding="utf-8"))
    data["publisher"] = "Changed after preview"
    (stale_path / "app.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(AppServiceError, match="stale application plan"):
        service.install_app(stale.plan_hash)
    assert service.operation_status(stale.operation_id)["status"] == "failed"


def test_live_dependencies_routes_and_fixture_failure(site_config, conn, tmp_path):
    root = tmp_path / "apps"
    root.mkdir()
    dependency = _write_app(root, "base_app", "1.0.0", route=True)
    service = _service(site_config, conn, root)
    service.install_app(service.plan_install(dependency).plan_hash)

    dependent = _write_app(
        root,
        "dependent_app",
        "1.0.0",
        dependencies=[{"app_name": "base_app", "version": ">=1.0.0,<2.0.0"}],
    )
    service.install_app(service.plan_install(dependent).plan_hash)
    with pytest.raises(AppServiceError, match="required by dependent_app"):
        service.uninstall_app("base_app")

    collision = _write_app(root, "collision_app", "1.0.0", route=True)
    with pytest.raises(AppServiceError, match="website route collision"):
        service.plan_install(collision)

    fixture_app = _write_app(root, "fixture_app", "0.1.0", fixtures=True)
    service.install_app(service.plan_install(fixture_app).plan_hash)
    _write_app(root, "fixture_app", "0.2.0", fixtures=True)
    upgrade = service.plan_upgrade(fixture_app)
    conn.execute(
        'UPDATE "tabFixtureAppRecord" SET title = %s WHERE code = %s',
        ("Local change", "seed"),
    )
    conn.commit()
    with pytest.raises(AppServiceError, match="fixture set base has conflicts"):
        service.upgrade_app(upgrade.plan_hash)
    assert service.installed("fixture_app")["installed_version"] == "0.1.0"
    assert service.operation_status(upgrade.operation_id)["status"] == "failed"


@pytest.mark.parametrize(
    ("boundary", "failed_phase"),
    [
        ("after_migration", "migration"),
        ("after_fixture:base", "fixtures"),
        ("after_fixtures", "fixtures"),
        ("after_asset_stage", "asset_stage"),
        ("after_asset_publication", "asset_publish"),
        ("after_route_stage", "route_stage"),
        ("pre_activation", "activation"),
    ],
)
def test_live_phase_failure_is_durable_and_linked(
    site_config, conn, tmp_path, boundary, failed_phase
):
    root = tmp_path / "apps"
    staging = site_config.identity.site_root / ".asset-staging"
    public = site_config.identity.site_root / "public"
    root.mkdir()
    app = _write_app(
        root, "checkpoint_demo", "0.1.0", fixtures=True, route=True, assets=True
    )

    def inject(current, _operation_id):
        if current == boundary:
            raise RuntimeError(f"injected at {current}")

    service = _service(
        site_config,
        conn,
        root,
        asset_staging_root=staging,
        asset_public_root=public,
        injection_hook=inject,
    )
    plan = service.plan_install(app)
    with pytest.raises(RuntimeError, match="injected"):
        service.install_app(plan.plan_hash)

    operation = service.operation_status(plan.operation_id)
    assert operation["status"] == "failed"
    assert operation["phase"] == failed_phase
    checkpoint = conn.execute(
        'SELECT * FROM "__App Operation Phase" WHERE operation_id = %s '
        'AND phase = %s ORDER BY attempt DESC LIMIT 1',
        (plan.operation_id, failed_phase),
    ).fetchone()
    assert checkpoint["status"] == "failed"
    assert checkpoint["error_code"] == "RuntimeError"
    migration = conn.execute(
        'SELECT * FROM "__Migration Record" WHERE operation_id = %s',
        (plan.operation_id,),
    ).fetchone()
    assert migration and migration["status"] == "applied"
    if failed_phase != "migration":
        fixtures = conn.execute(
            'SELECT * FROM "__Fixture Sync Record" WHERE operation_id = %s',
            (plan.operation_id,),
        ).fetchall()
        assert len(fixtures) == 1

    artifacts = conn.execute(
        'SELECT artifact_kind, owned_path, expected_hash, expected_size '
        'FROM "__App Operation Artifact" WHERE operation_id = %s '
        'ORDER BY artifact_kind',
        (plan.operation_id,),
    ).fetchall()
    assert {row["artifact_kind"] for row in artifacts} == {
        "source", "staged", "published"
    }
    assert all(row["owned_path"] and row["expected_hash"] for row in artifacts)
    assert all(row["expected_size"] > 0 for row in artifacts)
    if boundary == "after_migration":
        assert not Path(
            next(row["owned_path"] for row in artifacts if row["artifact_kind"] == "staged")
        ).exists()
        assert not Path(
            next(
                row["owned_path"]
                for row in artifacts
                if row["artifact_kind"] == "published"
            )
        ).exists()


def test_live_reconcile_is_deterministic_read_only_and_preserves_old_generation(
    site_config, conn, tmp_path
):
    root = tmp_path / "apps"
    staging = site_config.identity.site_root / ".asset-staging"
    public = site_config.identity.site_root / "public"
    root.mkdir()
    app = _write_app(
        root, "reconcile_demo", "0.1.0", fixtures=True, route=True, assets=True
    )
    initial = _service(
        site_config,
        conn,
        root,
        asset_staging_root=staging,
        asset_public_root=public,
    )
    initial.install_app(initial.plan_install(app).plan_hash)
    old_generation = initial.installed("reconcile_demo")["active_generation"]

    _write_app(
        root,
        "reconcile_demo",
        "0.2.0",
        fixtures=True,
        route=True,
        assets=True,
        fields=[
            {"fieldname": "code", "label": "Code", "fieldtype": "Data"},
            {"fieldname": "title", "label": "Title", "fieldtype": "Data"},
            {"fieldname": "note", "label": "Note", "fieldtype": "Data"},
        ],
    )

    def inject(boundary, _operation_id):
        if boundary == "pre_activation":
            raise RuntimeError("stop before activation")

    service = _service(
        site_config,
        conn,
        root,
        asset_staging_root=staging,
        asset_public_root=public,
        injection_hook=inject,
    )
    upgrade = service.plan_upgrade(app)
    with pytest.raises(RuntimeError, match="stop before activation"):
        service.upgrade_app(upgrade.plan_hash)

    installed = service.installed("reconcile_demo")
    assert installed["active_generation"] == old_generation
    assert installed["installed_version"] == "0.1.0"
    candidate = conn.execute(
        'SELECT * FROM "__Installed Metadata Generation" WHERE operation_id = %s',
        (upgrade.operation_id,),
    ).fetchone()
    assert candidate and candidate["active"] is False
    candidate_manifest = conn.execute(
        'SELECT * FROM "__Asset Manifest" WHERE operation_id = %s',
        (upgrade.operation_id,),
    ).fetchone()
    candidate_routes = conn.execute(
        'SELECT * FROM "__Website Route Registry" WHERE operation_id = %s',
        (upgrade.operation_id,),
    ).fetchall()
    assert candidate_manifest and candidate_manifest["active"] is False
    assert candidate_routes and all(row["active"] is False for row in candidate_routes)

    recovery = LifecycleRecoveryService(
        conn,
        service.migration_service,
        asset_staging_root=staging,
        asset_public_root=public,
    )
    tracked_tables = (
        "__App Operation",
        "__App Operation Phase",
        "__App Operation Artifact",
        "__Migration Record",
        "__Fixture Sync Record",
        "__Installed Metadata Generation",
        "__Asset Manifest",
        "__Website Route Registry",
        "__App Recovery Action",
    )
    before = {
        table: conn.execute(
            f'SELECT COUNT(*) AS count FROM "{table}"'
        ).fetchone()["count"]
        for table in tracked_tables
    }
    first = recovery.reconcile(upgrade.operation_id)
    second = recovery.reconcile(upgrade.operation_id)
    after = {
        table: conn.execute(
            f'SELECT COUNT(*) AS count FROM "{table}"'
        ).fetchone()["count"]
        for table in tracked_tables
    }
    assert first == second
    assert first.reconcile_hash == second.reconcile_hash
    assert before == after
    assert first.source_status == "available"
    assert first.old_active_pointer_preserved is True
    assert first.candidate_activation_status == "inactive"
    assert {item.kind for item in first.residue} >= {
        "schema",
        "fixture",
        "generation",
        "asset_staged",
        "asset_published",
        "route",
    }

    published = conn.execute(
        'SELECT owned_path FROM "__App Operation Artifact" '
        'WHERE operation_id = %s AND artifact_kind = %s',
        (upgrade.operation_id, "published"),
    ).fetchone()
    published_path = Path(published["owned_path"])
    published_path.chmod(0o666)
    published_path.write_bytes(b"changed bytes")
    changed_file = recovery.reconcile(upgrade.operation_id)
    assert any(
        item.kind == "asset_published" and item.state == "changed"
        for item in changed_file.residue
    )

    manifest_path = app / "app.json"
    original = manifest_path.read_text(encoding="utf-8")
    changed = json.loads(original)
    changed["publisher"] = "Changed Source"
    manifest_path.write_text(json.dumps(changed), encoding="utf-8")
    assert recovery.reconcile(upgrade.operation_id).source_status == "changed"
    manifest_path.unlink()
    assert recovery.reconcile(upgrade.operation_id).source_status == "missing"

    manifest_path.write_text(original, encoding="utf-8")
    conn.execute(
        'UPDATE "__App Operation" SET status = %s, lease_expires_at = %s '
        'WHERE id = %s',
        ("running", "2000-01-01T00:00:00+00:00", upgrade.operation_id),
    )
    conn.commit()
    assert recovery.reconcile(upgrade.operation_id).stale_running is True


def _fresh_recovery(site_config, conn, staging, public, **kwargs):
    migration = MigrationService(
        MetaService(conn, site_config.identity),
        default_registry().create_engine(site_config),
        site_config.identity,
    )
    return LifecycleRecoveryService(
        conn,
        migration,
        asset_staging_root=staging,
        asset_public_root=public,
        **kwargs,
    )


def test_live_restart_resume_skips_verified_migration_and_activates_last(
    site_config, conn, tmp_path
):
    root = tmp_path / "apps"
    staging = site_config.identity.site_root / ".asset-staging"
    public = site_config.identity.site_root / "public"
    root.mkdir()
    app = _write_app(
        root, "restart_recovery", "0.1.0", fixtures=True, route=True, assets=True
    )

    def fail_after_ddl(boundary, _operation_id):
        if boundary == "after_migration":
            raise RuntimeError("process stopped after DDL")

    service = _service(
        site_config,
        conn,
        root,
        asset_staging_root=staging,
        asset_public_root=public,
        injection_hook=fail_after_ddl,
    )
    lifecycle = service.plan_install(app)
    with pytest.raises(RuntimeError, match="stopped after DDL"):
        service.install_app(lifecycle.plan_hash)
    assert conn.execute(
        'SELECT COUNT(*) AS n FROM "__Migration Record" '
        "WHERE operation_id = %s AND status = 'applied'",
        (lifecycle.operation_id,),
    ).fetchone()["n"] == 1

    recovery = _fresh_recovery(site_config, conn, staging, public)
    context = RecoveryContext("Administrator", True)
    action = recovery.preview_action(lifecycle.operation_id, "resume", context=context)
    assert action.phases[0] == "fixtures"
    result = recovery.apply_action(
        lifecycle.operation_id,
        "resume",
        action.action_plan_hash,
        action.reconcile_hash,
        context=context,
    )
    assert result.status == "executed"
    assert service.operation_status(lifecycle.operation_id)["status"] == "completed"
    assert service.installed("restart_recovery")["installed_version"] == "0.1.0"
    assert conn.execute(
        'SELECT COUNT(*) AS n FROM "__Migration Record" '
        "WHERE operation_id = %s AND status = 'applied'",
        (lifecycle.operation_id,),
    ).fetchone()["n"] == 1


@pytest.mark.parametrize("phase", ["fixtures", "asset_stage", "asset_publish"])
def test_live_retry_declared_phases_is_idempotent(site_config, conn, tmp_path, phase):
    root = tmp_path / "apps"
    staging = site_config.identity.site_root / ".asset-staging"
    public = site_config.identity.site_root / "public"
    root.mkdir()
    app = _write_app(root, f"retry_{phase}", "0.1.0", fixtures=True, assets=True)
    boundary = {
        "fixtures": "after_fixtures",
        "asset_stage": "after_asset_stage",
        "asset_publish": "after_asset_publication",
    }[phase]

    def inject(current, _operation_id):
        if current == boundary:
            raise RuntimeError("phase interruption")

    service = _service(
        site_config,
        conn,
        root,
        asset_staging_root=staging,
        asset_public_root=public,
        injection_hook=inject,
    )
    lifecycle = service.plan_install(app)
    with pytest.raises(RuntimeError, match="phase interruption"):
        service.install_app(lifecycle.plan_hash)
    recovery = _fresh_recovery(site_config, conn, staging, public)
    context = RecoveryContext("Administrator", True)
    action = recovery.preview_action(
        lifecycle.operation_id, "retry-phase", phase, context=context
    )
    recovery.apply_action(
        lifecycle.operation_id,
        "retry-phase",
        action.action_plan_hash,
        action.reconcile_hash,
        context=context,
    )
    assert service.operation_status(lifecycle.operation_id)["status"] == "failed"
    assert conn.execute(
        'SELECT status FROM "__App Operation Phase" WHERE operation_id = %s '
        "AND phase = %s ORDER BY attempt DESC LIMIT 1",
        (lifecycle.operation_id, phase),
    ).fetchone()["status"] == "succeeded"


def test_live_exact_adopt_cleanup_close_and_audit(site_config, conn, tmp_path):
    root = tmp_path / "apps"
    staging = site_config.identity.site_root / ".asset-staging"
    public = site_config.identity.site_root / "public"
    root.mkdir()
    app = _write_app(root, "cleanup_recovery", "0.1.0", route=True, assets=True)

    def inject(boundary, _operation_id):
        if boundary == "pre_activation":
            raise RuntimeError("stop before commit")

    service = _service(
        site_config,
        conn,
        root,
        asset_staging_root=staging,
        asset_public_root=public,
        injection_hook=inject,
    )
    lifecycle = service.plan_install(app)
    with pytest.raises(RuntimeError, match="stop before commit"):
        service.install_app(lifecycle.plan_hash)
    recovery = _fresh_recovery(site_config, conn, staging, public)
    context = RecoveryContext("Administrator", True)
    adopt = recovery.preview_action(lifecycle.operation_id, "adopt", context=context)
    assert {"asset_stage", "asset_publish", "candidate", "route_stage"} <= set(adopt.phases)
    recovery.apply_action(
        lifecycle.operation_id,
        "adopt",
        adopt.action_plan_hash,
        adopt.reconcile_hash,
        context=context,
    )
    assert service.installed() == []
    compensation = recovery.preview_action(
        lifecycle.operation_id, "schema-compensation", context=context
    )
    assert compensation.risk == "C"
    assert compensation.blocked_reasons
    assert any("MigrationService" in item for item in compensation.guidance)

    published = conn.execute(
        'SELECT * FROM "__App Operation Artifact" WHERE operation_id = %s '
        "AND artifact_kind = 'published'",
        (lifecycle.operation_id,),
    ).fetchone()
    published_path = Path(published["owned_path"])
    original = published_path.read_bytes()
    published_path.chmod(0o666)
    published_path.write_bytes(b"changed")
    unknown = published_path.parent / "operator-file.txt"
    unknown.write_text("operator", encoding="utf-8")
    blocked = recovery.preview_action(
        lifecycle.operation_id,
        "cleanup-artifacts",
        context=context,
        reason="discard failed candidate",
    )
    assert any("changed" in reason for reason in blocked.blocked_reasons)
    published_path.write_bytes(original)
    cleanup = recovery.preview_action(
        lifecycle.operation_id,
        "cleanup-artifacts",
        context=context,
        reason="discard failed candidate",
    )
    approval = RecoveryApproval(
        "Administrator",
        reason="discard failed candidate",
        typed_confirmation=f"cleanup_recovery:{lifecycle.operation_id}",
    )
    recovery.apply_action(
        lifecycle.operation_id,
        "cleanup-artifacts",
        cleanup.action_plan_hash,
        cleanup.reconcile_hash,
        context=context,
        approval=approval,
    )
    assert unknown.read_text(encoding="utf-8") == "operator"
    repeat = recovery.preview_action(
        lifecycle.operation_id,
        "cleanup-artifacts",
        context=context,
        reason="discard failed candidate",
    )
    assert not repeat.blocked_reasons
    recovery.apply_action(
        lifecycle.operation_id,
        "cleanup-artifacts",
        repeat.action_plan_hash,
        repeat.reconcile_hash,
        context=context,
        approval=approval,
    )
    close = recovery.preview_action(
        lifecycle.operation_id, "close", context=context, reason="accepted residue"
    )
    recovery.apply_action(
        lifecycle.operation_id,
        "close",
        close.action_plan_hash,
        close.reconcile_hash,
        context=context,
        approval=RecoveryApproval("Administrator", reason="accepted residue"),
    )
    assert service.operation_status(lifecycle.operation_id)["recovery_status"] == "closed_with_residue"
    assert service.installed() == []
    statuses = {
        row["status"] for row in recovery.recovery_history(lifecycle.operation_id)
    }
    assert {"blocked", "executed"} <= statuses


def test_live_stale_unauthorized_concurrent_and_doctor_read_only(
    site_config, conn, tmp_path
):
    from galaxy.commands.doctor import run_doctor

    root = tmp_path / "apps"
    root.mkdir()
    app = _write_app(root, "guarded_recovery", "0.1.0")

    def inject(boundary, _operation_id):
        if boundary == "after_migration":
            raise RuntimeError("interrupted")

    service = _service(site_config, conn, root, injection_hook=inject)
    lifecycle = service.plan_install(app)
    with pytest.raises(RuntimeError, match="interrupted"):
        service.install_app(lifecycle.plan_hash)
    recovery = _fresh_recovery(site_config, conn, None, None)
    with pytest.raises(AppServiceError, match="unauthorized"):
        recovery.preview_action(
            lifecycle.operation_id,
            "resume",
            context=RecoveryContext("Guest", True),
        )
    context = RecoveryContext("Administrator", True)
    stale = recovery.preview_action(lifecycle.operation_id, "resume", context=context)
    manifest_path = app / "app.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload["publisher"] = "Changed"
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(AppServiceError, match="stale reconciliation"):
        recovery.apply_action(
            lifecycle.operation_id,
            "resume",
            stale.action_plan_hash,
            stale.reconcile_hash,
            context=context,
        )
    payload["publisher"] = "Galaxy Tests"
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    concurrent = recovery.preview_action(lifecycle.operation_id, "resume", context=context)
    other = connect_site(site_config)
    lock_key = AppService._lifecycle_lock_key("guarded_recovery")
    other.execute("SELECT pg_advisory_lock(%s)", (lock_key,))
    other.commit()
    try:
        with pytest.raises(AppServiceError, match="holds the lock"):
            recovery.apply_action(
                lifecycle.operation_id,
                "resume",
                concurrent.action_plan_hash,
                concurrent.reconcile_hash,
                context=context,
            )
    finally:
        other.execute("SELECT pg_advisory_unlock(%s)", (lock_key,))
        other.commit()
        other.close()
    recovery.preview_action(lifecycle.operation_id, "resume", context=context)
    tracked = (
        "__App Operation", "__App Operation Phase", "__Migration Record",
        "__Fixture Sync Record", "__Installed Metadata Generation",
        "__Asset Manifest", "__Website Route Registry", "__App Recovery Action",
    )
    before = {
        table: conn.execute(f'SELECT COUNT(*) AS n FROM "{table}"').fetchone()["n"]
        for table in tracked
    }
    doctor = run_doctor(site_config)
    after = {
        table: conn.execute(f'SELECT COUNT(*) AS n FROM "{table}"').fetchone()["n"]
        for table in tracked
    }
    assert before == after
    checks = {item["name"]: item for item in doctor.checks}
    assert not checks["app_operation_state"]["ok"]
    assert not checks["incomplete_recovery_actions"]["ok"]
    assert any(row["status"] == "failed" for row in recovery.recovery_history(lifecycle.operation_id))
