from __future__ import annotations

import inspect
import json
import os
from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest
from galaxy.cli import cmd_site_create
from galaxy.db.dialects.postgres import PostgresDialect
from galaxy.db.engine import DatabaseEngineRegistry
from galaxy.web import create_app
from galaxy.web.context import normalize_request_host
from starlette.testclient import TestClient

from galaxy.config import (
    SiteConfig,
    SiteConfigError,
    create_site_config,
    resolve_site,
)
from galaxy.database import (
    DatabaseError,
    assert_connection_identity,
    connect_site,
)


def _write_config(root, site: str, payload: dict) -> None:
    path = root / site / "site_config.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_legacy_config_derives_safe_identity_and_preserves_unknown_keys(tmp_path):
    _write_config(
        tmp_path,
        "legacy.local",
        {
            "db": {"name": "galaxy_legacy", "user": "legacy_role"},
            "future_setting": {"enabled": True},
        },
    )
    cfg = SiteConfig.load(tmp_path, "legacy.local")
    assert cfg.db_type == "postgresql"
    assert cfg.tenancy_mode == "database_per_site"
    assert cfg.accepted_hosts == (
        "legacy.local",
        "localhost",
        "127.0.0.1",
        "[::1]",
    )
    assert cfg.identity.site_root == (tmp_path / "legacy.local").resolve()
    assert "password" not in cfg.identity.fingerprint
    cfg.write()
    payload = json.loads(cfg.path.read_text(encoding="utf-8"))
    assert payload["future_setting"] == {"enabled": True}
    assert payload["site_key"] == "legacy.local"
    assert payload["db_type"] == "postgresql"
    assert payload["tenancy_mode"] == "database_per_site"


def test_live_local_legacy_config_changes_only_on_explicit_write(tmp_path):
    legacy = {
        "db": {"name": "galaxy_live_local", "user": "galaxy_live_local"},
        "legacy_setting": True,
    }
    _write_config(tmp_path, "live.local", legacy)
    path = tmp_path / "live.local" / "site_config.json"
    before = path.read_bytes()

    cfg = SiteConfig.load(tmp_path, "live.local")

    assert path.read_bytes() == before
    assert cfg.db_type == "postgresql"
    assert cfg.tenancy_mode == "database_per_site"
    cfg.write()
    upgraded = json.loads(path.read_text(encoding="utf-8"))
    assert upgraded["db_type"] == "postgresql"
    assert upgraded["tenancy_mode"] == "database_per_site"
    assert upgraded["site_key"] == "live.local"
    assert upgraded["legacy_setting"] is True


@pytest.mark.parametrize(
    "key,value",
    [("db_type", "sqlite"), ("tenancy_mode", "shared_tenant")],
)
def test_explicit_unknown_modes_are_rejected(tmp_path, key, value):
    payload = {"db": {"name": "galaxy_bad"}, key: value}
    _write_config(tmp_path, "bad.local", payload)
    with pytest.raises(SiteConfigError, match=f"unsupported {key}"):
        SiteConfig.load(tmp_path, "bad.local")


@pytest.mark.parametrize("site", ["bad/name", "-bad.local"])
def test_noncanonical_site_key_paths_are_rejected(tmp_path, site):
    with pytest.raises((SiteConfigError, ValueError)):
        create_site_config(tmp_path, site)


def test_new_server_config_accepts_only_explicit_site_hostname(tmp_path):
    cfg = create_site_config(tmp_path, "prod.example", environment="server")
    assert cfg.accepted_hosts == ("prod.example",)
    payload = json.loads(cfg.path.read_text(encoding="utf-8"))
    assert payload["accepted_hosts"] == ["prod.example"]


def test_site_identity_is_immutable_and_password_independent(tmp_path):
    cfg = create_site_config(tmp_path, "one.local", db_password="first")
    identity = cfg.identity
    cfg.db_password = "second"
    assert cfg.identity.fingerprint == identity.fingerprint
    with pytest.raises(FrozenInstanceError):
        identity.site_key = "other.local"


def test_site_config_write_replaces_from_same_directory(tmp_path, monkeypatch):
    cfg = create_site_config(tmp_path, "atomic.local")
    original_replace = os.replace
    replacements = []

    def tracked_replace(source, destination):
        replacements.append((source, destination))
        assert source.parent == cfg.path.parent
        original_replace(source, destination)

    monkeypatch.setattr("galaxy.config.os.replace", tracked_replace)
    cfg.write()
    assert replacements == [(replacements[0][0], cfg.path)]
    assert not list(cfg.path.parent.glob(".site_config.json.*.tmp"))


def test_resolve_site_precedence_and_multi_site_failure(tmp_path, monkeypatch):
    create_site_config(tmp_path, "one.local")
    assert resolve_site(tmp_path, None) == "one.local"
    create_site_config(tmp_path, "two.local")
    with pytest.raises(SiteConfigError, match="multiple sites"):
        resolve_site(tmp_path, None)
    monkeypatch.setenv("GALAXY_SITE", "two.local")
    assert resolve_site(tmp_path, None) == "two.local"
    assert resolve_site(tmp_path, "one.local") == "one.local"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Example.COM:443", "example.com"),
        ("127.0.0.1:8000", "127.0.0.1"),
        ("[2001:0db8::1]:443", "[2001:db8::1]"),
    ],
)
def test_request_host_normalization(raw, expected):
    assert normalize_request_host(raw) == expected


@pytest.mark.parametrize(
    "raw", ["", "example.com:", "example.com:99999", "::1", "bad host"]
)
def test_malformed_request_hosts_are_rejected(raw):
    with pytest.raises(ValueError):
        normalize_request_host(raw)


def test_host_mismatch_returns_421_before_db_connector(tmp_path, monkeypatch):
    cfg = create_site_config(tmp_path, "bound.local")
    calls = 0

    def connector(_cfg):
        nonlocal calls
        calls += 1
        raise AssertionError("connector must not run")

    monkeypatch.setattr("galaxy.web.auth.connect_site", connector)
    app = create_app(cfg, secret_key="test")
    with TestClient(app, base_url="http://attacker.invalid") as client:
        response = client.post(
            "/login", data={"username": "x", "password": "x"}
        )
    assert response.status_code == 421
    assert calls == 0


class FakeConnection:
    def __init__(self, database="galaxy_site", user="site_role", site="site.local"):
        self.database = database
        self.user = user
        self.site = site

    def execute(self, statement, params=None):
        if "current_database" in statement:
            row = {"database": self.database, "username": self.user}
        elif "to_regclass" in statement:
            row = {"kernel": "__kernel_meta"}
        else:
            row = {"value": self.site}
        return SimpleNamespace(fetchone=lambda: row)


def _identity(tmp_path):
    return SiteConfig(
        site_name="site.local",
        path=tmp_path / "site.local" / "site_config.json",
        db_name="galaxy_site",
        db_user="site_role",
    ).identity


@pytest.mark.parametrize(
    "connection,match",
    [
        (FakeConnection(database="other"), "connection identity mismatch"),
        (FakeConnection(user="other"), "connection identity mismatch"),
        (FakeConnection(site="other.local"), "kernel site identity mismatch"),
    ],
)
def test_connection_identity_rejects_wrong_database_user_or_site(
    tmp_path, connection, match
):
    with pytest.raises(DatabaseError, match=match):
        assert_connection_identity(connection, _identity(tmp_path), require_kernel=True)


def test_connect_site_has_no_public_database_override():
    assert list(inspect.signature(connect_site).parameters) == ["cfg"]


class DummyEngine:
    def dispose(self):
        pass


def test_engine_handle_records_identity_and_rejects_stale_site_key(
    tmp_path, monkeypatch
):
    cfg = create_site_config(tmp_path, "engine.local")
    monkeypatch.setattr("galaxy.db.engine.sa.create_engine", lambda *a, **k: DummyEngine())
    listeners = []
    monkeypatch.setattr(
        "galaxy.db.engine.sa.event.listen",
        lambda engine, event, callback: listeners.append((engine, event, callback)),
    )
    registry = DatabaseEngineRegistry()
    registry.register_dialect("postgresql", PostgresDialect())
    handle = registry.create_engine(cfg)
    assert handle.identity == cfg.identity
    assert handle.db_name == cfg.db_name
    assert handle.db_user == cfg.db_user
    assert handle.dialect.name() == cfg.db_type
    assert listeners[0][:2] == (handle.engine, "connect")
    cfg.db_name = "galaxy_changed"
    with pytest.raises(RuntimeError, match="identity changed"):
        registry.create_engine(cfg)


def test_failed_provisioning_does_not_publish_admin_credentials(tmp_path, monkeypatch):
    admin = SimpleNamespace(close=lambda: None)
    monkeypatch.setattr("galaxy.cli.connect_admin", lambda **kwargs: admin)

    def fail(*args):
        raise DatabaseError("provision failed")

    monkeypatch.setattr("galaxy.database.provision_site_database", fail)
    args = SimpleNamespace(
        site_name="failed.local",
        db_name=None,
        sites_dir=str(tmp_path),
        developer_mode=False,
        production_mode=False,
        environment="local",
        db_host="localhost",
        db_port=5432,
        db_user="postgres",
        db_password="admin-secret",
        db_type="postgresql",
    )
    with pytest.raises(DatabaseError, match="provision failed"):
        cmd_site_create(args)
    assert not (tmp_path / "failed.local" / "site_config.json").exists()


def test_mariadb_site_creation_is_gated_before_provisioning(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "galaxy.cli.connect_admin",
        lambda **kwargs: pytest.fail("MariaDB must not use PostgreSQL provisioning"),
    )
    args = SimpleNamespace(
        site_name="maria.local",
        db_name=None,
        sites_dir=str(tmp_path),
        developer_mode=False,
        production_mode=False,
        environment="local",
        db_host="localhost",
        db_port=None,
        db_user="root",
        db_password="secret",
        db_type="mariadb",
    )
    with pytest.raises(ValueError, match="MariaDB is selectable but not yet conformant"):
        cmd_site_create(args)
    assert not (tmp_path / "maria.local" / "site_config.json").exists()
