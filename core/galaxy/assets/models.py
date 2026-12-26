"""Immutable contracts for public asset discovery and publication."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AssetRoot:
    """A trusted public directory owned by one namespace."""

    app_key: str
    path: Path
    kind: str = "app"
    source_identity: str = ""


@dataclass(frozen=True)
class AssetEntry:
    logical_key: str
    app_key: str
    relative_path: str
    output_url: str
    sha256: str
    size: int
    source_kind: str
    source_identity: str
    source_root: Path
    source_path: Path


@dataclass(frozen=True)
class AssetManifest:
    entries: tuple[AssetEntry, ...]
    manifest_hash: str
    site_fingerprint: str | None = None
    scope: str = "source"
