from __future__ import annotations

from types import SimpleNamespace

import psycopg
import pytest
from galaxy.app_runtime import AppService, AppServiceError, LifecycleRecoveryService
from galaxy.assets import AssetError, AssetRoot, AssetService
from galaxy.document import DocumentContext, DocumentService, DocumentValidationError
from galaxy.fixtures import FixtureService, FixtureSet, StaleFixturePlanError
from galaxy.migration import MigrationError, MigrationService, StaleMigrationPlanError
from galaxy.web import create_app
from galaxy.web.resource_api import _rate_limit
from galaxy.website import WebsiteRoot, WebsiteRouteError, WebsiteRouteService
from starlette.testclient import TestClient

from galaxy.model import MetaContext, MetaService

NOT_IMPLEMENTED_ISOLATION_PATHS = {
    "jobs": "N/A - job runtime is not implemented",
    "events": "N/A - event runtime is not implemented",
    "website_request_runtime": "N/A - registered website request execution is not implemented",
}


def _login(client: TestClient) -> None:
    response = client.post(
        "/login", data={"username": "Administrator", "password": "Admin!12345"}
    )
    assert response.status_code == 200


def _migration(site, registry):
    return MigrationService(
        MetaService(site.conn, site.config.identity),
        registry.create_engine(site.config),
        site.config.identity,
    )


def test_runtime_paths_not_present_are_explicitly_na():
    assert NOT_IMPLEMENTED_ISOLATION_PATHS == {
        "jobs": "N/A - job runtime is not implemented",
        "events": "N/A - event runtime is not implemented",
        "website_request_runtime": "N/A - registered website request execution is not implemented",
    }


def test_roles_cannot_connect_other_site_and_cross_table_read_is_denied(
    live_site_pair, admin_conn
):
    a, b = live_site_pair.a, live_site_pair.b
    for source, target in ((a, b), (b, a)):
        with pytest.raises(psycopg.OperationalError):
            psycopg.connect(
                host=target.config.db_host,
                port=target.config.db_port,
                dbname=target.config.db_name,
                user=source.config.db_user,
                password=source.config.db_password,
                connect_timeout=5,
            )

    admin_conn.execute(
        f'GRANT CONNECT ON DATABASE "{b.config.db_name}" TO "{a.config.db_user}"'
    )
    weakened = None
    try:
        weakened = psycopg.connect(
            host=b.config.db_host,
            port=b.config.db_port,
            dbname=b.config.db_name,
            user=a.config.db_user,
            password=a.config.db_password,
            connect_timeout=5,
        )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            weakened.execute("SELECT site_value FROM tabisolation_record").fetchall()
    finally:
        if weakened is not None:
            weakened.close()
        admin_conn.execute(
            f'REVOKE CONNECT ON DATABASE "{b.config.db_name}" FROM "{a.config.db_user}"'
        )


def test_api_and_desk_return_each_sites_own_overlapping_document(live_site_pair):
    for site in (live_site_pair.a, live_site_pair.b):
        with TestClient(
            create_app(site.config, secret_key=f"secret-{site.value}"),
            base_url=f"http://{site.config.site_key}",
        ) as client:
            _login(client)
            api = client.get(
                "/api/v1/resource/Isolation%20Record/shared-document"
            )
            assert api.status_code == 200, api.text
            assert api.json()["data"]["site_value"] == site.value
            desk = client.get(
                "/records/Isolation%20Record/shared-document"
            )
            assert desk.status_code == 200, desk.text
            assert site.value in desk.text


def test_host_b_is_rejected_by_app_a_before_database_access(
    live_site_pair, monkeypatch
):
    calls = 0

    def connector(_cfg):
        nonlocal calls
        calls += 1
        raise AssertionError("database connector must not run")

    monkeypatch.setattr("galaxy.web.auth.connect_site", connector)
    a, b = live_site_pair.a, live_site_pair.b
    with TestClient(
        create_app(a.config, secret_key="host-test"),
        base_url=f"http://{b.config.site_key}",
    ) as client:
        response = client.post(
            "/login", data={"username": "Administrator", "password": "Admin!12345"}
        )
    assert response.status_code == 421
    assert calls == 0


def test_context_service_and_migration_boundaries_reject_cross_site(live_site_pair):
    from galaxy.db.engine import default_registry

    a, b = live_site_pair.a, live_site_pair.b
    meta_a = MetaService(a.conn, a.config.identity)
    with pytest.raises(ValueError, match="metadata context identity"):
        meta_a.get_meta(
            MetaContext(b.config.site_key, b.config.identity.fingerprint),
            "Isolation Record",
        )

    context_b = DocumentContext(
        b.config.site_key,
        b.config.identity.fingerprint,
        principal="Administrator",
        system=True,
    )
    service_a = DocumentService(a.conn, a.config.identity, meta_a)
    with pytest.raises(DocumentValidationError, match="context identity"):
        service_a.get(context_b, "Isolation Record", "shared-document")

    registry = default_registry()
    try:
        with pytest.raises(MigrationError, match="EngineHandle identities"):
            MigrationService(
                meta_a,
                registry.create_engine(b.config),
                a.config.identity,
            )
    finally:
        registry.dispose_all()


def test_cache_fixture_and_migration_plans_are_site_local(live_site_pair):
    from galaxy.db.engine import default_registry

    a, b = live_site_pair.a, live_site_pair.b
    meta_a = MetaService(a.conn, a.config.identity)
    meta_b = MetaService(b.conn, b.config.identity)
    bundle_a = meta_a.get_meta("Isolation Record")
    bundle_b = meta_b.get_meta("Isolation Record")
    assert meta_a._cache and meta_b._cache
    meta_a.invalidate("Isolation Record")
    assert not meta_a._cache
    assert meta_b.get_meta("Isolation Record") is bundle_b
    assert bundle_a is not bundle_b

    fixture = FixtureSet(1, "shared", "1.0.0", (), "shared-fixture-hash")
    fixtures_a = FixtureService(a.conn, a.config.identity, meta_a)
    fixtures_b = FixtureService(b.conn, b.config.identity, meta_b)
    fixture_plan_a = fixtures_a.preview("Shared App", fixture)
    fixture_plan_b = fixtures_b.preview("Shared App", fixture)
    assert fixture_plan_a.plan_hash != fixture_plan_b.plan_hash
    with pytest.raises(StaleFixturePlanError, match="unknown fixture plan"):
        fixtures_b.sync("Shared App", fixture, fixture_plan_a.plan_hash)

    registry_a = default_registry()
    registry_b = default_registry()
    try:
        migration_a = _migration(a, registry_a)
        migration_b = _migration(b, registry_b)
        plan_a = migration_a.preview("Isolation Record")
        plan_b = migration_b.preview("Isolation Record")
        assert plan_a.plan_hash != plan_b.plan_hash
        with pytest.raises(StaleMigrationPlanError, match="unknown or expired"):
            migration_b.apply(plan_a.plan_hash, executed_by="Administrator")
    finally:
        registry_a.dispose_all()
        registry_b.dispose_all()


def test_ledgers_operations_and_recovery_are_absent_cross_site(live_site_pair):
    from galaxy.db.engine import default_registry

    a, b = live_site_pair.a, live_site_pair.b
    assert b.conn.execute(
        'SELECT 1 FROM "__Migration Record" WHERE migration_id = %s',
        (a.migration_id,),
    ).fetchone() is None
    assert b.conn.execute(
        'SELECT 1 FROM "__Fixture Sync Record" WHERE id = %s',
        (a.fixture_id,),
    ).fetchone() is None

    registry_a = default_registry()
    registry_b = default_registry()
    try:
        migration_a = _migration(a, registry_a)
        migration_b = _migration(b, registry_b)
        app_a = AppService(
            [], conn=a.conn, migration_service=migration_a, identity=a.config.identity
        )
        app_b = AppService(
            [], conn=b.conn, migration_service=migration_b, identity=b.config.identity
        )
        assert app_a.operation_status(a.operation_id)["app_name"] == "shared_app"
        with pytest.raises(AppServiceError, match="unknown application operation"):
            app_b.operation_status(a.operation_id)

        recovery_a = LifecycleRecoveryService(
            a.conn, migration_a, identity=a.config.identity
        )
        recovery_b = LifecycleRecoveryService(
            b.conn, migration_b, identity=b.config.identity
        )
        with pytest.raises(AppServiceError, match="unknown application operation"):
            recovery_a.reconcile(b.operation_id)
        with pytest.raises(AppServiceError, match="unknown application operation"):
            recovery_b.recovery_history(a.operation_id)
        assert b.recovery_file.read_bytes() == b"recovery-SITE-B"
    finally:
        registry_a.dispose_all()
        registry_b.dispose_all()


def test_routes_assets_and_rate_limits_are_independent(live_site_pair):
    a, b = live_site_pair.a, live_site_pair.b
    routes_a = WebsiteRouteService(
        [WebsiteRoot("shared_app", a.route_source, source_identity="1.0.0")],
        identity=a.config.identity,
    )
    routes_b = WebsiteRouteService(
        [WebsiteRoot("shared_app", b.route_source, source_identity="1.0.0")],
        identity=b.config.identity,
    )
    plan_a = routes_a.build_plan()
    plan_b = routes_b.build_plan()
    assert plan_a.plan_hash != plan_b.plan_hash
    assert routes_a.resolve("/shared").source_path.read_text() == "route-SITE-A"
    assert routes_b.resolve("/shared").source_path.read_text() == "route-SITE-B"
    routes_a.invalidate()
    with pytest.raises(WebsiteRouteError, match="no active"):
        routes_a.resolve("/shared")
    assert routes_b.resolve("/shared").route == "/shared"

    a.conn.execute(
        'UPDATE "__Website Route Registry" SET active = FALSE, status = \'inactive\' '
        "WHERE id = %s",
        (a.route_id,),
    )
    a.conn.commit()
    assert b.conn.execute(
        'SELECT active FROM "__Website Route Registry" WHERE id = %s',
        (b.route_id,),
    ).fetchone()["active"] is True

    assets_a = AssetService(
        [AssetRoot("shared_app", a.asset_source, source_identity="1.0.0")],
        identity=a.config.identity,
    )
    assets_b = AssetService(
        [AssetRoot("shared_app", b.asset_source, source_identity="1.0.0")],
        identity=b.config.identity,
    )
    manifest_a = assets_a.build_manifest()
    manifest_b = assets_b.build_manifest()
    assert manifest_a.entries[0].logical_key == manifest_b.entries[0].logical_key
    assert manifest_a.entries[0].sha256 != manifest_b.entries[0].sha256
    published_a = assets_a.publish(manifest_a, a.config.path.parent / "public")
    published_b = assets_b.publish(manifest_b, b.config.path.parent / "public")
    assert published_a[0].read_bytes() == b"asset-SITE-A"
    assert published_b[0].read_bytes() == b"asset-SITE-B"
    assert not (b.config.path.parent / "public" / published_a[0].relative_to(a.config.path.parent / "public")).exists()
    with pytest.raises(AssetError, match="matching site identity"):
        assets_b.publish(manifest_a, b.config.path.parent / "public")

    state = SimpleNamespace()
    app = SimpleNamespace(state=state)

    def request(site):
        app.state.cfg = site.config
        return SimpleNamespace(
            app=app,
            client=SimpleNamespace(host="127.0.0.1"),
            method="GET",
            state=SimpleNamespace(),
            headers={},
        )

    assert _rate_limit(request(a), "shared-user", limit=1) is None
    assert _rate_limit(request(b), "shared-user", limit=1) is None
