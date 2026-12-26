"""Strict app.json parsing and canonical manifest hashing."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any

from galaxy.db.capabilities import CAPABILITY_NAMES
from galaxy.db.identifiers import InvalidIdentifierError, default_policy
from galaxy.migration.models import canonical_hash

from .models import AppDependency, AppManifest, FrameworkCompatibility
from .semver import SemVer, VersionConstraint, VersionError


class ManifestError(ValueError):
    """Raised when an app manifest is malformed or invalid."""


_FIELDS = {
    "schema_version",
    "app_name",
    "label",
    "version",
    "publisher",
    "framework",
    "dependencies",
    "required_db_capabilities",
    "tenancy_compatibility",
    "modules",
    "fixture_sets",
    "public_assets",
    "www_pages",
    "trusted_hooks",
}
_REQUIRED_FIELDS = _FIELDS - {"trusted_hooks"}
_TENANCY_MODES = {"database_per_site", "shared_tenant", "schema_per_tenant"}


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ManifestError(f"duplicate manifest key {key!r}")
        result[key] = value
    return result


def _string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ManifestError(f"{field} must be a non-empty trimmed string")
    return value


def _list(value: Any, field: str) -> list[Any]:
    if not isinstance(value, list):
        raise ManifestError(f"{field} must be an array")
    return value


def _unique_strings(value: Any, field: str) -> tuple[str, ...]:
    items = tuple(_string(item, field) for item in _list(value, field))
    if len(items) != len(set(items)):
        raise ManifestError(f"{field} contains duplicate values")
    return items


def _path(value: str, field: str) -> str:
    if "\\" in value:
        raise ManifestError(f"{field} path must use POSIX separators")
    path = PurePosixPath(value)
    if path.is_absolute() or value in {".", ".."} or any(part in {"", ".", ".."} for part in path.parts):
        raise ManifestError(f"{field} contains unsafe relative path {value!r}")
    return value


def parse_manifest_text(text: str) -> AppManifest:
    try:
        data = json.loads(text, object_pairs_hook=_object)
    except ManifestError:
        raise
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ManifestError(f"invalid app.json: {exc}") from exc
    if not isinstance(data, dict):
        raise ManifestError("app.json must contain one JSON object")
    unknown = set(data) - _FIELDS
    missing = _REQUIRED_FIELDS - set(data)
    if unknown:
        raise ManifestError(f"unknown manifest fields: {sorted(unknown)}")
    if missing:
        raise ManifestError(f"missing manifest fields: {sorted(missing)}")
    if type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise ManifestError("schema_version must be integer 1")

    try:
        app_name = default_policy().validate(data["app_name"], "app")
        version = str(SemVer.parse(data["version"]))
    except (InvalidIdentifierError, VersionError) as exc:
        raise ManifestError(str(exc)) from exc

    framework_data = data["framework"]
    if not isinstance(framework_data, dict) or set(framework_data) != {"min", "max"}:
        raise ManifestError("framework must contain exactly min and max")
    try:
        framework_min = str(SemVer.parse(framework_data["min"]))
        framework_max = str(SemVer.parse(framework_data["max"]))
    except VersionError as exc:
        raise ManifestError(str(exc)) from exc
    if SemVer.parse(framework_min) > SemVer.parse(framework_max):
        raise ManifestError("framework min must not exceed max")

    dependencies = []
    seen_dependencies = set()
    for item in _list(data["dependencies"], "dependencies"):
        if not isinstance(item, dict) or set(item) != {"app_name", "version"}:
            raise ManifestError("each dependency must contain exactly app_name and version")
        try:
            dependency_name = default_policy().validate(item["app_name"], "app")
            VersionConstraint.parse(item["version"])
        except (InvalidIdentifierError, VersionError) as exc:
            raise ManifestError(str(exc)) from exc
        if dependency_name == app_name:
            raise ManifestError("an app cannot depend on itself")
        if dependency_name in seen_dependencies:
            raise ManifestError(f"duplicate dependency {dependency_name!r}")
        seen_dependencies.add(dependency_name)
        dependencies.append(AppDependency(dependency_name, item["version"]))

    capabilities = _unique_strings(data["required_db_capabilities"], "required_db_capabilities")
    unknown_capabilities = set(capabilities) - CAPABILITY_NAMES
    if unknown_capabilities:
        raise ManifestError(f"unknown database capabilities: {sorted(unknown_capabilities)}")
    tenancy = _unique_strings(data["tenancy_compatibility"], "tenancy_compatibility")
    if not tenancy or set(tenancy) - _TENANCY_MODES:
        raise ManifestError("tenancy_compatibility contains an unknown or empty mode set")
    modules = _unique_strings(data["modules"], "modules")
    try:
        modules = tuple(default_policy().validate(item, "module") for item in modules)
    except InvalidIdentifierError as exc:
        raise ManifestError(str(exc)) from exc
    fixture_sets = tuple(_path(item, "fixture_sets") for item in _unique_strings(data["fixture_sets"], "fixture_sets"))
    if any(
        PurePosixPath(item).parts[0] != "fixtures"
        or PurePosixPath(item).suffix != ".json"
        for item in fixture_sets
    ):
        raise ManifestError("fixture_sets entries must be JSON files under fixtures/")
    public_assets = tuple(_path(item, "public_assets") for item in _unique_strings(data["public_assets"], "public_assets"))
    www_pages = tuple(_path(item, "www_pages") for item in _unique_strings(data["www_pages"], "www_pages"))
    trusted_hooks = tuple(
        _path(item, "trusted_hooks")
        for item in _unique_strings(data.get("trusted_hooks", []), "trusted_hooks")
    )

    canonical_data = dict(data)
    canonical_data.setdefault("trusted_hooks", [])
    return AppManifest(
        schema_version=1,
        app_name=app_name,
        label=_string(data["label"], "label"),
        version=version,
        publisher=_string(data["publisher"], "publisher"),
        framework=FrameworkCompatibility(framework_min, framework_max),
        dependencies=tuple(dependencies),
        required_db_capabilities=capabilities,
        tenancy_compatibility=tenancy,
        modules=modules,
        fixture_sets=fixture_sets,
        public_assets=public_assets,
        www_pages=www_pages,
        trusted_hooks=trusted_hooks,
        manifest_hash=canonical_hash(canonical_data),
    )


def parse_manifest(path: str | Path) -> AppManifest:
    manifest_path = Path(path)
    try:
        text = manifest_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ManifestError(f"cannot read manifest {manifest_path}: {exc}") from exc
    return parse_manifest_text(text)
