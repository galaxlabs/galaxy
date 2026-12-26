"""Immutable contracts for filesystem website routes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class WebsiteRoot:
    app_key: str
    path: Path
    priority: int = 400
    source_identity: str = ""


@dataclass(frozen=True)
class WebsiteRouteEntry:
    route: str
    app_key: str
    priority: int
    source_identity: str
    relative_path: str
    sha256: str
    size: int
    source_root: Path
    source_path: Path


@dataclass(frozen=True)
class WebsiteRoutePlan:
    entries: tuple[WebsiteRouteEntry, ...]
    plan_hash: str
    site_fingerprint: str | None = None
    scope: str = "source"
