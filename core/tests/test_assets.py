"""Pure-filesystem tests for deterministic public asset manifests."""

from __future__ import annotations

import hashlib
from dataclasses import FrozenInstanceError, replace

import pytest
from galaxy.assets import AssetError, AssetRoot, AssetService


def public_root(tmp_path, name: str = "app"):
    root = tmp_path / name / "public"
    root.mkdir(parents=True)
    return root


def test_manifest_is_namespaced_sorted_immutable_and_canonical(tmp_path):
    alpha = public_root(tmp_path, "alpha")
    zeta = public_root(tmp_path, "zeta")
    (alpha / "css").mkdir()
    (alpha / "css" / "app.css").write_text("body{}", encoding="utf-8")
    (zeta / "logo.svg").write_text("<svg/>", encoding="utf-8")
    roots = [
        AssetRoot("zeta_app", zeta, source_identity="zeta@1"),
        AssetRoot("alpha_app", alpha, source_identity="alpha@1"),
    ]

    first = AssetService(roots).build_manifest()
    second = AssetService(list(reversed(roots))).build_manifest()

    assert first.manifest_hash == second.manifest_hash
    assert [entry.logical_key for entry in first.entries] == [
        "alpha_app/css/app.css",
        "zeta_app/logo.svg",
    ]
    entry = first.entries[0]
    digest = hashlib.sha256(b"body{}").hexdigest()
    assert entry.sha256 == digest
    assert entry.output_url == f"/assets/alpha_app/css/app.{digest[:16]}.css"
    with pytest.raises(FrozenInstanceError):
        entry.size = 0


def test_changed_content_changes_hash_and_url_but_location_does_not(tmp_path):
    first_root = public_root(tmp_path, "one")
    second_root = public_root(tmp_path, "two")
    (first_root / "app.js").write_text("one", encoding="utf-8")
    (second_root / "app.js").write_text("one", encoding="utf-8")
    first = AssetService([AssetRoot("demo_app", first_root, source_identity="demo@1")]).discover()
    relocated = AssetService([AssetRoot("demo_app", second_root, source_identity="demo@1")]).discover()
    assert first.manifest_hash == relocated.manifest_hash
    (first_root / "app.js").write_text("two", encoding="utf-8")
    changed = AssetService([AssetRoot("demo_app", first_root, source_identity="demo@1")]).discover()
    assert changed.manifest_hash != first.manifest_hash
    assert changed.entries[0].output_url != first.entries[0].output_url


def test_cross_app_namespaces_do_not_collide_and_same_namespace_does(tmp_path):
    one = public_root(tmp_path, "one")
    two = public_root(tmp_path, "two")
    (one / "app.css").write_text("one", encoding="utf-8")
    (two / "app.css").write_text("two", encoding="utf-8")
    manifest = AssetService(
        [AssetRoot("one_app", one), AssetRoot("two_app", two)]
    ).build_manifest()
    assert len(manifest.entries) == 2
    with pytest.raises(AssetError, match="collision"):
        AssetService(
            [
                AssetRoot("one_app", one, source_identity="one"),
                AssetRoot("one_app", two, source_identity="two"),
            ]
        ).build_manifest()


@pytest.mark.parametrize("directory", ["private", "PRIVATE"])
def test_private_asset_paths_are_rejected(tmp_path, directory):
    root = public_root(tmp_path)
    (root / directory).mkdir()
    (root / directory / "secret.txt").write_text("secret", encoding="utf-8")
    with pytest.raises(AssetError, match="private"):
        AssetService([AssetRoot("demo_app", root)]).build_manifest()


def test_casefold_and_unicode_nfc_collisions_are_rejected(tmp_path):
    case_root = public_root(tmp_path, "case")
    (case_root / "Logo.svg").write_text("one", encoding="utf-8")
    (case_root / "logo.svg").write_text("two", encoding="utf-8")
    if len(list(case_root.iterdir())) == 2:
        with pytest.raises(AssetError, match="collision"):
            AssetService([AssetRoot("demo_app", case_root)]).build_manifest()

    unicode_root = public_root(tmp_path, "unicode")
    (unicode_root / "caf\N{LATIN SMALL LETTER E WITH ACUTE}.txt").write_text("one", encoding="utf-8")
    try:
        (unicode_root / "cafe\N{COMBINING ACUTE ACCENT}.txt").write_text("two", encoding="utf-8")
    except OSError:
        pytest.skip("filesystem normalizes Unicode names")
    if len(list(unicode_root.iterdir())) < 2:
        pytest.skip("filesystem normalizes Unicode names")
    with pytest.raises(AssetError, match="collision"):
        AssetService([AssetRoot("demo_app", unicode_root)]).build_manifest()


def test_symlink_escape_is_rejected_where_supported(tmp_path):
    root = public_root(tmp_path)
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    try:
        (root / "escaped.txt").symlink_to(outside)
    except OSError:
        pytest.skip("file symlinks are unavailable")
    with pytest.raises(AssetError, match="escapes"):
        AssetService([AssetRoot("demo_app", root)]).build_manifest()


def test_stage_publish_registry_resolution_and_invalidation(tmp_path):
    root = public_root(tmp_path)
    (root / "app.js").write_text("content", encoding="utf-8")
    service = AssetService([AssetRoot("demo_app", root)])
    manifest = service.build_manifest()
    entry = manifest.entries[0]
    assert service.resolve(entry.logical_key) is entry
    assert service.resolve(entry.output_url, manifest) is entry
    with pytest.raises(AssetError, match="not registered"):
        service.resolve("demo_app/../../private/key")
    staged = service.stage(manifest, tmp_path / "stage")
    published = service.publish(manifest, tmp_path / "published")
    assert staged[0].read_bytes() == published[0].read_bytes() == b"content"
    service.invalidate()
    with pytest.raises(AssetError, match="no active"):
        service.resolve(entry.logical_key)
    (root / "app.js").write_text("changed", encoding="utf-8")
    with pytest.raises(AssetError, match="changed"):
        service.publish(manifest, tmp_path / "other")


def test_publish_revalidates_caller_supplied_manifest_paths(tmp_path):
    root = public_root(tmp_path)
    (root / "app.js").write_text("content", encoding="utf-8")
    service = AssetService([AssetRoot("demo_app", root)])
    manifest = service.build_manifest()
    malicious = replace(
        manifest,
        entries=(replace(manifest.entries[0], output_url="/assets/demo_app/../../escape.js"),),
    )
    destination = tmp_path / "published"
    with pytest.raises(AssetError, match="invalid manifest output"):
        service.publish(malicious, destination)
    assert not (tmp_path / "escape.js").exists()
