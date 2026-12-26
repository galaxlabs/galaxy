"""Pure F6 manifest and semantic-version contract tests."""

from __future__ import annotations

import json
from dataclasses import FrozenInstanceError

import pytest
from galaxy.app_runtime import (
    ManifestError,
    SemVer,
    VersionConstraint,
    VersionError,
    parse_manifest_text,
)


def manifest_data(app_name: str = "demo_app", version: str = "1.2.3") -> dict:
    return {
        "schema_version": 1,
        "app_name": app_name,
        "label": "Demo App",
        "version": version,
        "publisher": "Galaxy",
        "framework": {"min": "0.1.0", "max": "1.0.0"},
        "dependencies": [],
        "required_db_capabilities": ["json"],
        "tenancy_compatibility": ["database_per_site"],
        "modules": ["sales"],
        "fixture_sets": ["fixtures/base.json"],
        "public_assets": ["public/app.css"],
        "www_pages": ["www/index.html"],
    }


def test_manifest_is_immutable_and_hash_is_canonical():
    data = manifest_data()
    first = parse_manifest_text(json.dumps(data, indent=2))
    second = parse_manifest_text(json.dumps(dict(reversed(list(data.items())))))
    assert first == second
    assert first.manifest_hash == second.manifest_hash
    assert first.trusted_hooks == ()
    with pytest.raises(FrozenInstanceError):
        first.app_name = "changed"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda data: data.update(extra=True),
        lambda data: data.pop("publisher"),
        lambda data: data.update(schema_version="1"),
        lambda data: data.update(app_name="Bad App"),
        lambda data: data.update(version="1.2"),
        lambda data: data.update(fixture_sets=["../secret"]),
        lambda data: data.update(public_assets=["C:\\secret"]),
        lambda data: data.update(required_db_capabilities=["magic"]),
        lambda data: data.update(tenancy_compatibility=[]),
    ],
)
def test_manifest_rejects_invalid_contract(mutation):
    data = manifest_data()
    mutation(data)
    with pytest.raises(ManifestError):
        parse_manifest_text(json.dumps(data))


def test_manifest_rejects_duplicate_json_keys():
    with pytest.raises(ManifestError, match="duplicate manifest key"):
        parse_manifest_text('{"schema_version": 1, "schema_version": 1}')


def test_manifest_validates_dependencies_strictly():
    data = manifest_data()
    data["dependencies"] = [{"app_name": "core_app", "version": ">=1.0.0,<2.0.0"}]
    manifest = parse_manifest_text(json.dumps(data))
    assert manifest.dependencies[0].app_name == "core_app"
    data["dependencies"][0]["unknown"] = True
    with pytest.raises(ManifestError):
        parse_manifest_text(json.dumps(data))


def test_semver_precedence_and_constraints():
    assert SemVer.parse("1.0.0-alpha.1") < SemVer.parse("1.0.0") < SemVer.parse("2.0.0")
    constraint = VersionConstraint.parse(">=1.2.0, <2.0.0")
    assert constraint.matches("1.9.9")
    assert not constraint.matches("2.0.0")
    assert VersionConstraint.parse("==1.0.0").matches("1.0.0+build.4")


@pytest.mark.parametrize("value", ["1", "1.0", "01.0.0", "1.0.0-01", "^1.0.0", ""])
def test_invalid_semver_or_constraint_is_rejected(value):
    with pytest.raises(VersionError):
        if value.startswith("^") or value == "":
            VersionConstraint.parse(value)
        else:
            SemVer.parse(value)
