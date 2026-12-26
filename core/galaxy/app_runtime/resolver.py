"""Deterministic application dependency resolution and reverse checks."""

from __future__ import annotations

from collections.abc import Iterable

from .models import AppManifest, DiscoveredApp
from .semver import SemVer, VersionConstraint


class DependencyError(ValueError):
    """Raised for missing, incompatible, or cyclic application dependencies."""


def _manifest(item: AppManifest | DiscoveredApp) -> AppManifest:
    return item.manifest if isinstance(item, DiscoveredApp) else item


class DependencyResolver:
    def resolve(self, apps: Iterable[AppManifest | DiscoveredApp]) -> tuple[AppManifest, ...]:
        manifests = tuple(_manifest(item) for item in apps)
        by_name = {manifest.app_name: manifest for manifest in manifests}
        if len(by_name) != len(manifests):
            raise DependencyError("duplicate application keys in dependency set")
        for manifest in manifests:
            for dependency in manifest.dependencies:
                installed = by_name.get(dependency.app_name)
                if installed is None:
                    raise DependencyError(
                        f"{manifest.app_name} requires missing dependency {dependency.app_name}"
                    )
                if not VersionConstraint.parse(dependency.version).matches(installed.version):
                    raise DependencyError(
                        f"{manifest.app_name} requires {dependency.app_name} {dependency.version}, "
                        f"found {installed.version}"
                    )

        state: dict[str, int] = {}
        ordered = []
        stack: list[str] = []

        def visit(name: str) -> None:
            if state.get(name) == 2:
                return
            if state.get(name) == 1:
                start = stack.index(name)
                chain = [*stack[start:], name]
                raise DependencyError("dependency cycle: " + " -> ".join(chain))
            state[name] = 1
            stack.append(name)
            for dependency in sorted(by_name[name].dependencies, key=lambda item: item.app_name):
                visit(dependency.app_name)
            stack.pop()
            state[name] = 2
            ordered.append(by_name[name])

        for name in sorted(by_name):
            visit(name)
        return tuple(ordered)

    def check_upgrade(
        self,
        app_name: str,
        new_version: str,
        installed: Iterable[AppManifest | DiscoveredApp],
    ) -> None:
        SemVer.parse(new_version)
        manifests = tuple(_manifest(item) for item in installed)
        if app_name not in {manifest.app_name for manifest in manifests}:
            raise DependencyError(f"application {app_name!r} is not installed")
        conflicts = []
        for manifest in sorted(manifests, key=lambda item: item.app_name):
            for dependency in manifest.dependencies:
                if dependency.app_name == app_name and not VersionConstraint.parse(dependency.version).matches(new_version):
                    conflicts.append(f"{manifest.app_name} requires {app_name} {dependency.version}")
        if conflicts:
            raise DependencyError("upgrade blocked by reverse dependencies: " + "; ".join(conflicts))

    def check_uninstall(
        self,
        app_name: str,
        installed: Iterable[AppManifest | DiscoveredApp],
    ) -> None:
        manifests = tuple(_manifest(item) for item in installed)
        if app_name not in {manifest.app_name for manifest in manifests}:
            raise DependencyError(f"application {app_name!r} is not installed")
        dependents = sorted(
            manifest.app_name
            for manifest in manifests
            if any(dependency.app_name == app_name for dependency in manifest.dependencies)
        )
        if dependents:
            raise DependencyError(
                f"uninstall blocked; {app_name} is required by {', '.join(dependents)}"
            )
