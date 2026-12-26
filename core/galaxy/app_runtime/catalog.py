"""Deterministic, import-free application discovery."""

from __future__ import annotations

from pathlib import Path

from .manifest import parse_manifest
from .models import DiscoveredApp


class AppCatalogError(ValueError):
    """Raised when configured roots or discovered packages are unsafe."""


class AppCatalog:
    def __init__(self, roots: tuple[str | Path, ...] | list[str | Path]) -> None:
        configured = tuple(Path(root) for root in roots)
        if any(not root.is_absolute() for root in configured):
            raise AppCatalogError("application roots must be absolute")
        self.roots = tuple(sorted((root.resolve(strict=False) for root in configured), key=str))
        if len(self.roots) != len(set(self.roots)):
            raise AppCatalogError("application roots must be unique")

    @staticmethod
    def _contained(path: Path, root: Path) -> bool:
        try:
            path.relative_to(root)
        except ValueError:
            return False
        return True

    def discover(self) -> tuple[DiscoveredApp, ...]:
        found = []
        names = set()
        for root in self.roots:
            if not root.is_dir():
                raise AppCatalogError(f"application root does not exist: {root}")
            for candidate in sorted(root.iterdir(), key=lambda item: item.name):
                manifest_path = candidate / "app.json"
                if not manifest_path.is_file():
                    continue
                resolved = candidate.resolve(strict=True)
                resolved_manifest = manifest_path.resolve(strict=True)
                if not self._contained(resolved, root) or not self._contained(resolved_manifest, resolved):
                    raise AppCatalogError(f"application path escapes configured root: {candidate}")
                manifest = parse_manifest(resolved_manifest)
                declared_paths = (
                    manifest.fixture_sets
                    + manifest.public_assets
                    + manifest.www_pages
                    + manifest.trusted_hooks
                )
                for relative in declared_paths:
                    declared = resolved / relative
                    if declared.exists() and not self._contained(declared.resolve(strict=True), resolved):
                        raise AppCatalogError(f"manifest path escapes application: {relative}")
                if manifest.app_name in names:
                    raise AppCatalogError(f"duplicate application key {manifest.app_name!r}")
                names.add(manifest.app_name)
                found.append(DiscoveredApp(root, resolved, manifest))
        return tuple(sorted(found, key=lambda app: (app.manifest.app_name, str(app.path))))
