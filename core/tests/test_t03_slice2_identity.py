from __future__ import annotations

import os
from types import SimpleNamespace

import pytest
from galaxy.app_runtime import AppService, AppServiceError, LifecycleRecoveryService
from galaxy.assets import AssetError, AssetService
from galaxy.document import DocumentContext, DocumentService, DocumentValidationError
from galaxy.fixtures import FixtureSet, StaleFixturePlanError
from galaxy.fixtures.service import FixtureService
from galaxy.migration import MigrationError, MigrationService
from galaxy.model.meta_service import MetaService
from galaxy.web.resource_api import _rate_limit
from galaxy.website import WebsiteRouteError, WebsiteRouteService

from galaxy.config import SiteConfig
from galaxy.model.field_type_registry import FieldTypeRegistry


def _identity(tmp_path, site: str, database: str):
    return SiteConfig(
        site_name=site,
        path=tmp_path / site / "site_config.json",
        db_name=database,
        db_user="site_role",
    ).identity


def test_metadata_invalidation_is_fingerprint_scoped(tmp_path):
    identity_a = _identity(tmp_path, "a.local", "db_a")
    identity_b = _identity(tmp_path, "b.local", "db_b")
    service = object.__new__(MetaService)
    service.identity = identity_a
    key_a = (identity_a.fingerprint, "a.local", None, None, 0, "Doc", (1,), 1)
    key_b = (identity_b.fingerprint, "b.local", None, None, 0, "Doc", (1,), 1)
    service._cache = {key_a: "a", key_b: "b"}

    service.invalidate("Doc")

    assert key_a not in service._cache
    assert service._cache[key_b] == "b"


def test_document_service_rejects_foreign_context_at_construction(
    tmp_path, monkeypatch
):
    identity_a = _identity(tmp_path, "a.local", "db_a")
    identity_b = _identity(tmp_path, "b.local", "db_b")
    monkeypatch.setattr(
        "galaxy.document.service.assert_connection_identity", lambda *args, **kwargs: None
    )
    meta = SimpleNamespace(
        identity=identity_a, registry=FieldTypeRegistry.instance()
    )
    context_b = DocumentContext(
        identity_b.site_key, identity_b.fingerprint, principal="Administrator"
    )

    with pytest.raises(DocumentValidationError, match="context identity"):
        DocumentService(object(), identity_a, meta, context=context_b)


def test_migration_rejects_meta_engine_mismatch_before_connection_query(tmp_path):
    identity_a = _identity(tmp_path, "a.local", "db_a")
    identity_b = _identity(tmp_path, "b.local", "db_b")

    class BombConnection:
        def execute(self, *args, **kwargs):
            raise AssertionError("connection must not be queried")

    meta = SimpleNamespace(identity=identity_a, conn=BombConnection())
    engine = SimpleNamespace(identity=identity_b, fingerprint=identity_b.fingerprint)

    with pytest.raises(MigrationError, match="EngineHandle identities"):
        MigrationService(meta, engine, identity_a)


def test_fixture_plan_hash_and_cache_are_fingerprint_bound(tmp_path):
    identity_a = _identity(tmp_path, "a.local", "db_a")
    identity_b = _identity(tmp_path, "b.local", "db_b")
    fixture_set = FixtureSet(1, "empty", "1.0.0", (), "fixture-hash")

    service_a = object.__new__(FixtureService)
    service_a.identity = identity_a
    service_b = object.__new__(FixtureService)
    service_b.identity = identity_b
    service_b._plans = {}
    plan_a = service_a._build_plan("demo", fixture_set)
    plan_b = service_b._build_plan("demo", fixture_set)

    assert plan_a.site_fingerprint == identity_a.fingerprint
    assert plan_a.plan_hash != plan_b.plan_hash
    with pytest.raises(StaleFixturePlanError, match="unknown fixture plan"):
        service_b.sync("demo", fixture_set, plan_a.plan_hash)


def test_app_and_recovery_reject_foreign_service_identity(tmp_path):
    identity_a = _identity(tmp_path, "a.local", "db_a")
    identity_b = _identity(tmp_path, "b.local", "db_b")
    migration_b = SimpleNamespace(identity=identity_b)

    with pytest.raises(AppServiceError, match="MigrationService identities"):
        AppService([], conn=object(), migration_service=migration_b, identity=identity_a)
    with pytest.raises(AppServiceError, match="MigrationService identities"):
        LifecycleRecoveryService(object(), migration_b, identity=identity_a)


def test_asset_and_route_active_state_are_site_bound(tmp_path):
    identity_a = _identity(tmp_path, "a.local", "db_a")
    identity_b = _identity(tmp_path, "b.local", "db_b")
    assets_a = AssetService([], identity=identity_a)
    assets_b = AssetService([], identity=identity_b)
    routes_a = WebsiteRouteService([], identity=identity_a)
    routes_b = WebsiteRouteService([], identity=identity_b)

    manifest_a = assets_a.build_manifest()
    manifest_b = assets_b.build_manifest()
    plan_a = routes_a.build_plan()
    plan_b = routes_b.build_plan()

    assert manifest_a.manifest_hash != manifest_b.manifest_hash
    assert plan_a.plan_hash != plan_b.plan_hash
    with pytest.raises(AssetError, match="identity"):
        assets_b.resolve("missing", manifest_a)
    with pytest.raises(WebsiteRouteError, match="identity"):
        routes_b.resolve("/", plan_a)


def test_app_publication_roots_cannot_escape_or_be_shared(
    tmp_path, monkeypatch
):
    identity = _identity(tmp_path, "a.local", "db_a")
    migration = SimpleNamespace(identity=identity)
    monkeypatch.setattr(
        "galaxy.app_runtime.service.assert_connection_identity",
        lambda *args, **kwargs: None,
    )

    with pytest.raises(AppServiceError, match="resolve exactly"):
        AppService(
            [],
            conn=object(),
            migration_service=migration,
            identity=identity,
            asset_public_root=tmp_path / "shared-public",
        )


def test_app_publication_root_symlink_is_rejected(tmp_path, monkeypatch):
    identity = _identity(tmp_path, "a.local", "db_a")
    identity.site_root.mkdir(parents=True)
    target = tmp_path / "shared"
    target.mkdir()
    public = identity.site_root / "public"
    try:
        os.symlink(target, public, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks are unavailable")
    migration = SimpleNamespace(identity=identity)
    monkeypatch.setattr(
        "galaxy.app_runtime.service.assert_connection_identity",
        lambda *args, **kwargs: None,
    )

    with pytest.raises(AppServiceError, match="without symlinks"):
        AppService([], conn=object(), migration_service=migration, identity=identity)


def test_rate_limit_bucket_includes_site_fingerprint(tmp_path):
    identity_a = _identity(tmp_path, "a.local", "db_a")
    identity_b = _identity(tmp_path, "b.local", "db_b")
    state = SimpleNamespace()
    app = SimpleNamespace(state=state)

    def request(identity):
        app.state.cfg = SimpleNamespace(identity=identity)
        return SimpleNamespace(
            app=app,
            client=SimpleNamespace(host="127.0.0.1"),
            method="GET",
            state=SimpleNamespace(),
            headers={},
        )

    assert _rate_limit(request(identity_a), "user", limit=1) is None
    assert _rate_limit(request(identity_b), "user", limit=1) is None


def test_field_type_extensions_are_platform_global_trusted_capabilities():
    assert FieldTypeRegistry.instance() is FieldTypeRegistry.instance()
    assert "platform-global" in (FieldTypeRegistry.__doc__ or "")
    assert "never site-owned" in (FieldTypeRegistry.__doc__ or "")
