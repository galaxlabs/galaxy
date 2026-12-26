"""File-based DocType authoring tests (Phase 5)."""

from __future__ import annotations

from pathlib import Path

import pytest
from galaxy.model.file_authoring import FileAuthoringError, FileAuthoringService


def bootstrap(cfg):
    from galaxy.bootstrap.site import bootstrap_site
    result = bootstrap_site(cfg)
    assert result.ok, f"bootstrap failed: {result.error} steps={result.steps}"
    return result


@pytest.fixture()
def modules_root(tmp_path):
    root = tmp_path / "modules"
    root.mkdir()
    return root


@pytest.fixture()
def authoring(site_config, conn, modules_root):
    bootstrap(site_config)
    from galaxy.model.meta_service import MetaService
    return FileAuthoringService(
        conn, site_config.identity, modules_root,
        MetaService(conn, site_config.identity),
    )


# File-only tests (no database sync required)

def test_list_files(modules_root):
    dir1 = modules_root / "ModuleA" / "doctype" / "DocA"
    dir1.mkdir(parents=True)
    (dir1 / "DocA.json").write_text("{}")

    dir2 = modules_root / "ModuleB" / "doctype" / "DocB"
    dir2.mkdir(parents=True)
    (dir2 / "DocB.json").write_text("{}")

    authoring = FileAuthoringService(None, None, modules_root)
    files = authoring.list_files()
    assert len(files) == 2
    assert all(f.suffix == ".json" for f in files)


def test_invalid_json_raises_error(modules_root):
    bad_path = modules_root / "bad.json"
    bad_path.write_text("not valid json {{{")

    authoring = FileAuthoringService(None, None, modules_root)
    with pytest.raises(FileAuthoringError, match="Failed to load"):
        authoring.sync_file(bad_path)


def test_missing_name_raises_error(modules_root):
    doctype_dir = modules_root / "Test" / "doctype" / "NoName"
    doctype_dir.mkdir(parents=True)
    json_path = doctype_dir / "NoName.json"
    json_path.write_text('{"label": "No Name"}')

    authoring = FileAuthoringService(None, None, modules_root)
    with pytest.raises(FileAuthoringError, match="missing 'name'"):
        authoring.sync_file(json_path)


def test_compute_hash_is_deterministic():
    authoring = FileAuthoringService(None, None, Path("/tmp"))
    def1 = {"name": "Test", "label": "Test"}
    def2 = {"name": "Test", "label": "Test"}
    def3 = {"name": "Test", "label": "Different"}

    h1 = authoring._compute_hash(def1)
    h2 = authoring._compute_hash(def2)
    h3 = authoring._compute_hash(def3)

    assert h1 == h2
    assert h1 != h3
