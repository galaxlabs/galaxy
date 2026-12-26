"""Secure deterministic discovery and publication of public assets."""

from __future__ import annotations

import hashlib
import os
import stat
import unicodedata
from pathlib import Path, PurePosixPath

from galaxy.config import SiteIdentity
from galaxy.db.identifiers import InvalidIdentifierError, default_policy
from galaxy.migration.models import canonical_hash

from .models import AssetEntry, AssetManifest, AssetRoot


class AssetError(ValueError):
    """Raised when an asset root or entry violates the public-file contract."""


_KINDS = {"framework", "app", "site"}


def _contained(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _has_control(value: str) -> bool:
    return any(unicodedata.category(character) == "Cc" for character in value)


def _canonical_key(value: str) -> str:
    return unicodedata.normalize("NFC", value).casefold()


def _entry_payload(entry: AssetEntry) -> dict[str, object]:
    return {
        "app_key": entry.app_key,
        "logical_key": entry.logical_key,
        "output_url": entry.output_url,
        "relative_path": entry.relative_path,
        "sha256": entry.sha256,
        "size": entry.size,
        "source_identity": entry.source_identity,
        "source_kind": entry.source_kind,
    }


class AssetService:
    """Build and use immutable manifests from explicitly trusted public roots."""

    def __init__(
        self,
        roots: tuple[AssetRoot, ...] | list[AssetRoot],
        hash_prefix: int = 16,
        *,
        identity: SiteIdentity | None = None,
    ) -> None:
        if hash_prefix < 8 or hash_prefix > 64:
            raise AssetError("hash_prefix must be between 8 and 64")
        self.roots = tuple(roots)
        self.hash_prefix = hash_prefix
        self.identity = identity
        self._active_manifests: dict[str, AssetManifest] = {}

    @property
    def _scope(self) -> str:
        return self.identity.fingerprint if self.identity is not None else "source"

    def _validated_roots(self) -> tuple[tuple[AssetRoot, Path, str], ...]:
        validated = []
        identities = set()
        for configured in self.roots:
            try:
                app_key = default_policy().validate(configured.app_key, "app")
            except InvalidIdentifierError as exc:
                raise AssetError(str(exc)) from exc
            if configured.kind not in _KINDS:
                raise AssetError(f"unknown asset root kind {configured.kind!r}")
            path = Path(configured.path)
            if not path.is_absolute():
                raise AssetError("asset roots must be absolute")
            if path.name.casefold() == "private":
                raise AssetError(f"private root cannot be an asset root: {path}")
            try:
                resolved = path.resolve(strict=True)
            except OSError as exc:
                raise AssetError(f"asset root does not exist: {path}") from exc
            if path.is_symlink() or not resolved.is_dir():
                raise AssetError(f"asset root must be a real directory: {path}")
            identity = configured.source_identity or f"{configured.kind}:{app_key}"
            if not identity or _has_control(identity):
                raise AssetError("asset source identity is invalid")
            identity_key = (configured.kind, app_key, identity)
            if identity_key in identities:
                raise AssetError(f"duplicate asset source identity {identity!r}")
            identities.add(identity_key)
            validated.append((configured, resolved, identity))
        return tuple(sorted(validated, key=lambda item: (item[0].app_key, item[0].kind, item[2])))

    @staticmethod
    def _files(root: Path) -> tuple[Path, ...]:
        files = []
        pending = [root]
        while pending:
            directory = pending.pop()
            try:
                children = sorted(os.scandir(directory), key=lambda item: item.name)
            except OSError as exc:
                raise AssetError(f"cannot scan public root {directory}: {exc}") from exc
            for child in children:
                path = Path(child.path)
                if child.is_symlink():
                    try:
                        target = path.resolve(strict=True)
                    except OSError:
                        target = path.resolve(strict=False)
                    detail = "escapes public root" if not _contained(target, root) else "is not a regular file"
                    raise AssetError(f"symlink {detail}: {path}")
                if child.is_dir(follow_symlinks=False):
                    pending.append(path)
                elif child.is_file(follow_symlinks=False):
                    files.append(path)
        return tuple(sorted(files, key=lambda item: item.relative_to(root).as_posix()))

    def build_manifest(self) -> AssetManifest:
        entries = []
        canonical_keys: dict[str, str] = {}
        for configured, root, identity in self._validated_roots():
            for source_path in self._files(root):
                resolved = source_path.resolve(strict=True)
                if not _contained(resolved, root):
                    raise AssetError(f"asset escapes public root: {source_path}")
                relative = source_path.relative_to(root).as_posix()
                parts = PurePosixPath(relative).parts
                if (
                    not parts
                    or any(part in {"", ".", ".."} for part in parts)
                    or any(_has_control(part) for part in parts)
                    or any(part.casefold() == "private" for part in parts)
                    or "\\" in relative
                ):
                    raise AssetError(f"unsafe or private asset path {relative!r}")
                logical_key = f"{configured.app_key}/{relative}"
                canonical = _canonical_key(logical_key)
                previous = canonical_keys.get(canonical)
                if previous is not None:
                    raise AssetError(f"asset logical-key collision: {previous!r} and {logical_key!r}")
                canonical_keys[canonical] = logical_key
                digest = hashlib.sha256(source_path.read_bytes()).hexdigest()
                posix = PurePosixPath(relative)
                suffix = posix.suffix
                output_name = (
                    f"{posix.stem}.{digest[:self.hash_prefix]}{suffix}"
                    if suffix
                    else f"{posix.name}.{digest[:self.hash_prefix]}"
                )
                output_relative = posix.with_name(output_name).as_posix()
                entries.append(
                    AssetEntry(
                        logical_key=logical_key,
                        app_key=configured.app_key,
                        relative_path=relative,
                        output_url=f"/assets/{configured.app_key}/{output_relative}",
                        sha256=digest,
                        size=source_path.stat().st_size,
                        source_kind=configured.kind,
                        source_identity=identity,
                        source_root=root,
                        source_path=resolved,
                    )
                )
        ordered = tuple(sorted(entries, key=lambda entry: entry.logical_key))
        payload = {
            "site_fingerprint": (
                self.identity.fingerprint if self.identity is not None else None
            ),
            "entries": [_entry_payload(entry) for entry in ordered],
        }
        manifest = AssetManifest(
            ordered,
            canonical_hash(payload),
            self.identity.fingerprint if self.identity is not None else None,
            "site" if self.identity is not None else "source",
        )
        self._active_manifests[self._scope] = manifest
        return manifest

    discover = build_manifest

    def resolve(self, logical_key_or_url: str, manifest: AssetManifest | None = None) -> AssetEntry:
        selected = manifest or self._active_manifests.get(self._scope)
        if selected is None:
            raise AssetError("no active asset manifest")
        if selected.site_fingerprint != (
            self.identity.fingerprint if self.identity is not None else None
        ):
            raise AssetError("asset manifest identity does not match active scope")
        matches = (
            entry
            for entry in selected.entries
            if logical_key_or_url in {entry.logical_key, entry.output_url}
        )
        try:
            return next(matches)
        except StopIteration as exc:
            raise AssetError(f"asset is not registered: {logical_key_or_url!r}") from exc

    def invalidate(self) -> None:
        self._active_manifests.pop(self._scope, None)

    def _write(self, manifest: AssetManifest, destination_root: str | Path) -> tuple[Path, ...]:
        if self.identity is not None and manifest.site_fingerprint != self.identity.fingerprint:
            raise AssetError("asset publication requires a matching site identity")
        destination = Path(destination_root)
        if not destination.is_absolute():
            raise AssetError("asset destination must be absolute")
        destination.mkdir(parents=True, exist_ok=True)
        destination = destination.resolve(strict=True)
        published = []
        for entry in manifest.entries:
            if entry.source_path.is_symlink():
                raise AssetError(f"asset source changed or escaped after discovery: {entry.logical_key}")
            source = entry.source_path.resolve(strict=True)
            if not _contained(source, entry.source_root):
                raise AssetError(f"asset source changed or escaped after discovery: {entry.logical_key}")
            content = source.read_bytes()
            if hashlib.sha256(content).hexdigest() != entry.sha256 or len(content) != entry.size:
                raise AssetError(f"asset source changed after discovery: {entry.logical_key}")
            expected_prefix = f"/assets/{entry.app_key}/"
            if not entry.output_url.startswith(expected_prefix) or "\\" in entry.output_url:
                raise AssetError(f"invalid manifest output path: {entry.output_url!r}")
            relative_output = PurePosixPath(entry.output_url.removeprefix("/"))
            if any(part in {"", ".", ".."} or _has_control(part) for part in relative_output.parts):
                raise AssetError(f"invalid manifest output path: {entry.output_url!r}")
            target = destination.joinpath(*relative_output.parts)
            current = destination
            for part in relative_output.parts[:-1]:
                current = current / part
                if current.exists() or current.is_symlink():
                    if current.is_symlink() or not current.is_dir():
                        raise AssetError(f"unsafe asset destination directory: {current}")
                else:
                    current.mkdir()
                if not _contained(current.resolve(strict=True), destination):
                    raise AssetError(f"asset publication path escapes destination: {entry.logical_key}")
            if target.exists():
                if target.is_symlink() or not target.is_file() or target.read_bytes() != content:
                    raise AssetError(f"immutable asset already exists with different content: {target}")
            else:
                try:
                    with target.open("xb") as handle:
                        handle.write(content)
                except FileExistsError as exc:
                    raise AssetError(f"immutable asset already exists: {target}") from exc
                target.chmod(stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
            published.append(target)
        return tuple(published)

    def stage(self, manifest: AssetManifest, staging_root: str | Path) -> tuple[Path, ...]:
        return self._write(manifest, staging_root)

    def publish(self, manifest: AssetManifest, public_root: str | Path) -> tuple[Path, ...]:
        return self._write(manifest, public_root)
