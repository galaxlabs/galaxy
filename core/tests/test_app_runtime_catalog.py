"""Pure F6 catalog and service filesystem tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from galaxy.app_runtime import (
    AppCatalog,
    AppCatalogError,
    AppCreateSpec,
    AppService,
    AppServiceError,
)
from test_app_runtime_manifest import manifest_data


def write_app(root: Path, directory: str, app_name: str) -> Path:
    path = root / directory
    path.mkdir()
    (path / "app.json").write_text(json.dumps(manifest_data(app_name)), encoding="utf-8")
    return path


def test_catalog_requires_absolute_configured_roots():
    with pytest.raises(AppCatalogError):
        AppCatalog([Path("relative/apps")])


def test_catalog_discovers_deterministically_without_imports(tmp_path, monkeypatch):
    write_app(tmp_path, "z-directory", "alpha_app")
    write_app(tmp_path, "a-directory", "zeta_app")
    (tmp_path / "plain_python.py").write_text("raise RuntimeError('must not import')", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    apps = AppCatalog([tmp_path]).discover()
    assert [app.manifest.app_name for app in apps] == ["alpha_app", "zeta_app"]


def test_catalog_rejects_duplicate_app_keys(tmp_path):
    write_app(tmp_path, "one", "same_app")
    write_app(tmp_path, "two", "same_app")
    with pytest.raises(AppCatalogError, match="duplicate"):
        AppCatalog([tmp_path]).discover()


def test_catalog_rejects_symlink_escape(tmp_path):
    root = tmp_path / "apps"
    outside = tmp_path / "outside"
    root.mkdir()
    write_app(tmp_path, "outside", "escaped_app")
    try:
        (root / "escaped").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks are unavailable")
    with pytest.raises(AppCatalogError, match="escapes"):
        AppCatalog([root]).discover()


def test_service_creates_minimal_app_atomically_and_never_overwrites(tmp_path):
    service = AppService([tmp_path])
    app = service.create_app(AppCreateSpec("demo_app", "Demo", "Galaxy"))
    assert app.path == tmp_path / "demo_app"
    assert {item.name for item in app.path.iterdir()} == {
        "app.json",
        "fixtures",
        "modules",
        "public",
        "www",
    }
    assert service.discover() == (app,)
    original = (app.path / "app.json").read_bytes()
    with pytest.raises(AppServiceError, match="already exists"):
        service.create_app(AppCreateSpec("demo_app", "Other", "Other"))
    assert (app.path / "app.json").read_bytes() == original


def test_service_validation_is_report_based_and_root_confined(tmp_path):
    service = AppService([tmp_path])
    valid = service.create_app(AppCreateSpec("demo_app", "Demo", "Galaxy"))
    assert service.validate_app(valid.path).valid
    invalid = write_app(tmp_path, "invalid", "Bad App")
    report = service.validate_app(invalid)
    assert not report.valid
    assert report.errors
    outside = tmp_path.parent / "outside-app"
    assert not service.validate_app(outside).valid
