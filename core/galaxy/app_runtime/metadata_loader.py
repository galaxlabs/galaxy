"""Strict JSON-only application metadata loading and compilation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from galaxy.core.loader import MetadataError, _validate_doctype, metadata_hash
from galaxy.model.compiler import CompiledMetaBundle, compile_doctype
from galaxy.model.field_type_registry import FieldTypeRegistry
from galaxy.model.meta_service import MetaService

from .models import AppManifest


@dataclass(frozen=True)
class CandidateMetadata:
    bundles: tuple[CompiledMetaBundle, ...]
    payload: dict[str, Any]
    metadata_hash: str


class AppMetadataLoader:
    """Read declared module/DocType JSON without importing application code."""

    def __init__(
        self,
        meta_service: MetaService | None = None,
        registry: FieldTypeRegistry | None = None,
    ) -> None:
        self.meta_service = meta_service
        self.registry = registry or FieldTypeRegistry.instance()

    def load(self, app_path: str | Path, manifest: AppManifest) -> CandidateMetadata:
        root = Path(app_path).resolve(strict=True)
        modules: list[dict[str, Any]] = []
        doctypes: list[dict[str, Any]] = []
        for module_name in manifest.modules:
            module_root = self._inside(root, root / "modules" / module_name)
            module = self._json(module_root / "module.json")
            allowed = {"name", "module_name", "label", "description", "icon", "sequence"}
            if set(module) - allowed:
                raise MetadataError(
                    f"module {module_name}: unknown fields {sorted(set(module) - allowed)}"
                )
            declared = module.get("module_name", module.get("name"))
            if declared != module_name:
                raise MetadataError(f"module {module_name}: module.json ownership mismatch")
            module_row = dict(module)
            module_row.setdefault("name", module_name)
            module_row.setdefault("module_name", module_name)
            module_row.setdefault("label", module_name)
            module_row["application"] = manifest.label
            module_row["is_core"] = False
            modules.append(module_row)
            doctype_root = module_root / "doctypes"
            if not doctype_root.exists():
                continue
            if not doctype_root.is_dir() or doctype_root.is_symlink():
                raise MetadataError(f"module {module_name}: doctypes must be a real directory")
            for directory in sorted(doctype_root.iterdir(), key=lambda item: item.name):
                if not directory.is_dir() or directory.is_symlink():
                    raise MetadataError(f"module {module_name}: invalid doctype entry {directory.name!r}")
                definition = self._json(directory / f"{directory.name}.json")
                if definition.get("name") != directory.name:
                    raise MetadataError(f"doctype directory ownership mismatch: {directory.name}")
                if definition.get("module", module_name) != module_name:
                    raise MetadataError(f"doctype {directory.name}: module ownership mismatch")
                if definition.get("application", manifest.label) != manifest.label:
                    raise MetadataError(f"doctype {directory.name}: application ownership mismatch")
                definition["module"] = module_name
                definition["application"] = manifest.label
                doctypes.append(definition)

        names = [item["name"] for item in doctypes]
        if len(names) != len(set(names)):
            raise MetadataError("duplicate DocType names in application metadata")
        module_names = {item["name"] for item in modules} | {
            item["module_name"] for item in modules
        }
        app_labels = {manifest.label}
        for definition in doctypes:
            _validate_doctype(definition, self.registry, app_labels, module_names)
        known = set(names)
        if self.meta_service is not None:
            known.update(bundle.doctype for bundle in self.meta_service.list_meta())
        for definition in doctypes:
            for field in definition.get("fields", []):
                target = field.get("relation_target") or field.get("child_doctype")
                if field.get("fieldtype") in ("Table", "Table MultiSelect"):
                    target = target or field.get("options")
                if target and target not in known:
                    raise MetadataError(
                        f"doctype {definition['name']}: field {field['fieldname']} "
                        f"references unknown DocType {target!r}"
                    )

        bundles = []
        for definition in sorted(doctypes, key=lambda item: item["name"]):
            custom_fields = []
            overrides = []
            customization_version = 0
            if self.meta_service is not None:
                custom_fields = self.meta_service._custom_field_rows(definition["name"])
                overrides = self.meta_service._property_override_rows(definition["name"])
                customization_version = self.meta_service._version_token(definition["name"])[2]
            bundles.append(
                compile_doctype(
                    definition,
                    registry=self.registry,
                    custom_fields=custom_fields,
                    property_overrides=overrides,
                    customization_version=customization_version,
                )
            )
        payload = {
            "applications": [{
                "name": manifest.label,
                "app_name": manifest.app_name,
                "label": manifest.label,
                "version": manifest.version,
                "publisher": manifest.publisher,
                "manifest_version": str(manifest.schema_version),
                "framework_version_min": manifest.framework.min,
                "framework_version_max": manifest.framework.max,
                "is_core": False,
                "enabled": True,
                "source_path": str(root),
            }],
            "modules": modules,
            "doctypes": sorted(doctypes, key=lambda item: item["name"]),
        }
        return CandidateMetadata(tuple(bundles), payload, metadata_hash(payload))

    @staticmethod
    def _inside(root: Path, path: Path) -> Path:
        resolved = path.resolve(strict=True)
        try:
            resolved.relative_to(root)
        except ValueError:
            raise MetadataError(f"metadata path escapes application root: {path}") from None
        if resolved.is_symlink() or not resolved.is_dir():
            raise MetadataError(f"metadata directory must be real: {path}")
        return resolved

    @staticmethod
    def _json(path: Path) -> dict[str, Any]:
        if path.is_symlink() or not path.is_file():
            raise MetadataError(f"metadata file must be a real JSON file: {path}")
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MetadataError(f"invalid metadata JSON {path}: {exc}") from exc
        if not isinstance(value, dict):
            raise MetadataError(f"metadata JSON must contain an object: {path}")
        return value
