"""Deterministic install-time registry for app-owned ``www`` pages."""

from __future__ import annotations

import hashlib
import os
import re
import unicodedata
from pathlib import Path, PurePosixPath

from galaxy.config import SiteIdentity
from galaxy.db.identifiers import InvalidIdentifierError, default_policy
from galaxy.migration.models import canonical_hash

from .models import WebsiteRoot, WebsiteRouteEntry, WebsiteRoutePlan


class WebsiteRouteError(ValueError):
    """Raised when a filesystem page cannot safely claim a route."""


PROTECTED_FIRST_SEGMENTS = frozenset({"api", "desk", "studio", "platform", "assets", "private"})
_ENCODED = re.compile(r"%[0-9a-fA-F]{2}")


def _contained(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _has_control(value: str) -> bool:
    return any(unicodedata.category(character) == "Cc" for character in value)


def _canonical_route(value: str) -> str:
    return unicodedata.normalize("NFC", value).casefold()


def normalize_route(route: str) -> str:
    """Validate and canonicalize a route without decoding attacker input."""

    if not isinstance(route, str) or not route.startswith("/"):
        raise WebsiteRouteError("website route must start with exactly one slash")
    if route.startswith("//") or "\\" in route:
        raise WebsiteRouteError("website route contains mixed or repeated separators")
    if _has_control(route) or "?" in route or "#" in route:
        raise WebsiteRouteError("website route contains controls, query, or fragment")
    if "%" in route:
        detail = "encoded" if _ENCODED.search(route) else "malformed encoding"
        raise WebsiteRouteError(f"website route contains {detail} path data")
    if route == "/":
        return route
    stripped = route[:-1] if route.endswith("/") else route
    parts = stripped[1:].split("/")
    if any(not part or part in {".", ".."} for part in parts):
        raise WebsiteRouteError("website route contains traversal or empty segments")
    normalized = "/" + "/".join(unicodedata.normalize("NFC", part) for part in parts)
    if parts[0].casefold() in PROTECTED_FIRST_SEGMENTS:
        raise WebsiteRouteError(f"website route uses protected first segment {parts[0]!r}")
    return normalized


def _entry_payload(entry: WebsiteRouteEntry) -> dict[str, object]:
    return {
        "app_key": entry.app_key,
        "priority": entry.priority,
        "relative_path": entry.relative_path,
        "route": entry.route,
        "sha256": entry.sha256,
        "size": entry.size,
        "source_identity": entry.source_identity,
    }


class WebsiteRouteService:
    """Discover HTML pages once and resolve requests only from route plans."""

    def __init__(
        self,
        roots: tuple[WebsiteRoot, ...] | list[WebsiteRoot],
        *,
        identity: SiteIdentity | None = None,
    ) -> None:
        self.roots = tuple(roots)
        self.identity = identity
        self._active_plans: dict[str, WebsiteRoutePlan] = {}

    @property
    def _scope(self) -> str:
        return self.identity.fingerprint if self.identity is not None else "source"

    @staticmethod
    def _files(root: Path) -> tuple[Path, ...]:
        files = []
        pending = [root]
        while pending:
            directory = pending.pop()
            for child in sorted(os.scandir(directory), key=lambda item: item.name):
                path = Path(child.path)
                if child.is_symlink():
                    try:
                        target = path.resolve(strict=True)
                    except OSError:
                        target = path.resolve(strict=False)
                    detail = "escapes www root" if not _contained(target, root) else "is not a regular file"
                    raise WebsiteRouteError(f"symlink {detail}: {path}")
                if child.is_dir(follow_symlinks=False):
                    pending.append(path)
                elif child.is_file(follow_symlinks=False) and path.suffix.casefold() == ".html":
                    files.append(path)
        return tuple(sorted(files, key=lambda item: item.relative_to(root).as_posix()))

    def build_plan(self) -> WebsiteRoutePlan:
        validated = []
        identities = set()
        for configured in self.roots:
            try:
                app_key = default_policy().validate(configured.app_key, "app")
            except InvalidIdentifierError as exc:
                raise WebsiteRouteError(str(exc)) from exc
            path = Path(configured.path)
            if not path.is_absolute():
                raise WebsiteRouteError("www roots must be absolute")
            try:
                root = path.resolve(strict=True)
            except OSError as exc:
                raise WebsiteRouteError(f"www root does not exist: {path}") from exc
            if path.is_symlink() or not root.is_dir() or root.name.casefold() == "private":
                raise WebsiteRouteError(f"www root must be a real public directory: {path}")
            identity = configured.source_identity or f"app:{app_key}"
            identity_key = (app_key, identity)
            if identity_key in identities or _has_control(identity):
                raise WebsiteRouteError(f"duplicate or invalid www source identity {identity!r}")
            identities.add(identity_key)
            validated.append((configured, root, identity))

        entries = []
        claimed: dict[str, WebsiteRouteEntry] = {}
        for configured, root, identity in sorted(
            validated, key=lambda item: (item[0].priority, item[0].app_key, item[2])
        ):
            for source_path in self._files(root):
                resolved = source_path.resolve(strict=True)
                if not _contained(resolved, root):
                    raise WebsiteRouteError(f"www page escapes configured root: {source_path}")
                relative = source_path.relative_to(root).as_posix()
                posix = PurePosixPath(relative)
                if "\\" in relative or any(_has_control(part) for part in posix.parts):
                    raise WebsiteRouteError(f"unsafe www path {relative!r}")
                if posix.name.casefold() == "index.html":
                    route_path = posix.parent.as_posix()
                    route = "/" if route_path == "." else f"/{route_path}"
                else:
                    route = f"/{posix.with_suffix('').as_posix()}"
                route = normalize_route(route)
                content = source_path.read_bytes()
                entry = WebsiteRouteEntry(
                    route=route,
                    app_key=configured.app_key,
                    priority=configured.priority,
                    source_identity=identity,
                    relative_path=relative,
                    sha256=hashlib.sha256(content).hexdigest(),
                    size=len(content),
                    source_root=root,
                    source_path=resolved,
                )
                canonical = _canonical_route(route)
                previous = claimed.get(canonical)
                if previous is not None:
                    raise WebsiteRouteError(
                        "ambiguous or colliding website route "
                        f"{route!r}: {previous.app_key}:{previous.relative_path} and "
                        f"{entry.app_key}:{entry.relative_path}"
                    )
                claimed[canonical] = entry
                entries.append(entry)
        ordered = tuple(
            sorted(entries, key=lambda entry: (entry.priority, _canonical_route(entry.route), entry.app_key, entry.source_identity))
        )
        payload = {
            "site_fingerprint": (
                self.identity.fingerprint if self.identity is not None else None
            ),
            "entries": [_entry_payload(entry) for entry in ordered],
        }
        plan = WebsiteRoutePlan(
            ordered,
            canonical_hash(payload),
            self.identity.fingerprint if self.identity is not None else None,
            "site" if self.identity is not None else "source",
        )
        self._active_plans[self._scope] = plan
        return plan

    discover = build_plan

    def resolve(self, route: str, plan: WebsiteRoutePlan | None = None) -> WebsiteRouteEntry:
        normalized = normalize_route(route)
        selected = plan or self._active_plans.get(self._scope)
        if selected is None:
            raise WebsiteRouteError("no active website route plan")
        if selected.site_fingerprint != (
            self.identity.fingerprint if self.identity is not None else None
        ):
            raise WebsiteRouteError("website route plan identity does not match active scope")
        canonical = _canonical_route(normalized)
        for entry in selected.entries:
            if _canonical_route(entry.route) == canonical:
                return entry
        raise WebsiteRouteError(f"website route is not registered: {normalized!r}")

    def invalidate(self) -> None:
        self._active_plans.pop(self._scope, None)
