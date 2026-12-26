"""Config/runtime tests (spec section 2, 65)."""

from __future__ import annotations

import pytest

from galaxy.config import (
    RuntimeSettings,
    SiteConfigError,
    create_site_config,
)


def test_default_runtime_settings_secure():
    s = RuntimeSettings.local_normal()
    assert s.environment == "local"
    assert s.production_mode is False
    assert s.developer_mode is False  # FD004
    assert s.allow_server_scripts is False  # FD005
    assert s.cloud_mode is False


def test_production_server_profile():
    s = RuntimeSettings.production_server()
    assert s.environment == "server"
    assert s.production_mode is True
    assert s.developer_mode is False


def test_cloud_requires_cloud_mode():
    with pytest.raises(ValueError):
        RuntimeSettings(environment="cloud", cloud_mode=False)


def test_invalid_environment():
    with pytest.raises(ValueError):
        RuntimeSettings(environment="mars")


def test_create_site_config_defaults_off(tmp_path):
    cfg = create_site_config(str(tmp_path), "test.local")
    assert cfg.developer_mode is False
    assert cfg.environment == "local"
    assert not cfg.raw["developer_mode"]
    assert not cfg.raw["allow_server_scripts"]
    assert cfg.path.exists()


def test_create_site_config_developer_mode(tmp_path):
    cfg = create_site_config(str(tmp_path), "dev.local",
                             developer_mode=True)
    assert cfg.raw["developer_mode"] is True
    # Developer Mode must not auto-enable server scripts.
    assert cfg.raw["allow_server_scripts"] is False


def test_create_site_config_rejects_mariadb_until_conformant(tmp_path):
    with pytest.raises(SiteConfigError, match="unsupported db_type"):
        create_site_config(str(tmp_path), "maria.local", db_type="mariadb")


def test_invalid_site_name(tmp_path):
    with pytest.raises(ValueError):
        create_site_config(str(tmp_path), "bad/name")


def test_load_missing_site(tmp_path):
    with pytest.raises(SiteConfigError):
        from galaxy.config import SiteConfig
        SiteConfig.load(str(tmp_path), "missing.local")
