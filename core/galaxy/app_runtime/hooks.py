"""Dynamic installed-app hooks & plugin loader (CORE-08, CORE-09, BUG-025).

Safely discovers an installed app's ``hooks.py`` module (declarative mappings:
``doc_events``, ``whitelisted_methods``, ``job_handlers``, ``event_handlers``)
and wires them into Galaxy's lifecycle, method, and worker registries.
"""

from __future__ import annotations

import importlib.util
import logging
from pathlib import Path
from types import ModuleType
from typing import Any

logger = logging.getLogger(__name__)


def load_hooks_module(app_root: Path, *, module_name: str | None = None) -> ModuleType | None:
    """Load ``<app_root>/hooks.py`` if present, else return ``None``."""
    hooks_path = Path(app_root) / "hooks.py"
    if not hooks_path.is_file():
        return None
    name = module_name or f"galaxy_app_hooks_{Path(app_root).name}"
    spec = importlib.util.spec_from_file_location(name, str(hooks_path))
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def register_app_hooks(
    app_root: Path,
    *,
    lifecycle_registry: Any = None,
    worker_registry: Any = None,
    register_method_fn: Any = None,
) -> dict[str, int]:
    """Load and register declarative hooks from an installed app's ``hooks.py``."""
    counts = {"doc_events": 0, "whitelisted_methods": 0, "job_handlers": 0, "event_handlers": 0}
    module = load_hooks_module(app_root)
    if module is None:
        return counts

    doc_events = getattr(module, "doc_events", None) or {}
    if lifecycle_registry is not None and isinstance(doc_events, dict):
        for doctype, events in doc_events.items():
            if not isinstance(events, dict):
                continue
            target_dt = None if doctype == "*" else str(doctype)
            for event_name, handlers in events.items():
                handler_list = handlers if isinstance(handlers, (list, tuple)) else [handlers]
                for fn in handler_list:
                    if callable(fn):
                        lifecycle_registry.register(str(event_name), target_dt, fn)
                        counts["doc_events"] += 1

    methods = getattr(module, "whitelisted_methods", None) or {}
    if isinstance(methods, dict):
        if register_method_fn is None:
            from galaxy.core.decorators import register_whitelisted_method

            register_method_fn = register_whitelisted_method
        for dotted_path, fn in methods.items():
            if callable(fn):
                register_method_fn(str(dotted_path), fn)
                counts["whitelisted_methods"] += 1

    job_handlers = getattr(module, "job_handlers", None) or {}
    if worker_registry is not None and isinstance(job_handlers, dict):
        for job_type, fn in job_handlers.items():
            if callable(fn):
                worker_registry.register_job(str(job_type), fn)
                counts["job_handlers"] += 1

    event_handlers = getattr(module, "event_handlers", None) or {}
    if worker_registry is not None and isinstance(event_handlers, dict):
        for event_type, fn in event_handlers.items():
            if callable(fn):
                worker_registry.register_event(str(event_type), fn)
                counts["event_handlers"] += 1

    return counts


_LOADED_HOOK_PATHS: set[Path] = set()
_REGISTERED_BY_HOOK_PATH: dict[Path, dict[str, list[Any]]] = {}


def unload_app_hooks(
    hooks_file: Path,
    *,
    lifecycle_registry: Any = None,
    unregister_method_fn: Any = None,
) -> bool:
    """Unload all lifecycle hooks and ``@whitelist`` methods registered by ``hooks_file`` (BUG-067)."""
    resolved = Path(hooks_file).resolve()
    entry = _REGISTERED_BY_HOOK_PATH.pop(resolved, None)
    _LOADED_HOOK_PATHS.discard(resolved)
    if entry is None:
        return False
    if lifecycle_registry is None:
        from galaxy.model.lifecycle import lifecycle as _lifecycle

        lifecycle_registry = _lifecycle
    if unregister_method_fn is None:
        from galaxy.core.decorators import unregister_whitelisted_method

        unregister_method_fn = unregister_whitelisted_method
    for event_name, target_dt, fn in entry.get("doc_events", []):
        if hasattr(lifecycle_registry, "unregister"):
            lifecycle_registry.unregister(event_name, target_dt, fn)
    for dotted_path in entry.get("whitelisted_methods", []):
        unregister_method_fn(dotted_path)
    return True


def installed_app_source_paths(conn: Any) -> list[tuple[str, Path]]:
    """Return ``(app_name, source_path)`` for enabled, installed apps only.

    Reads ``"__Installed Application"`` joined with ``"__Application"`` so
    uninstalled or disabled apps can never have their Python hooks loaded.
    """
    rows = conn.execute(
        """
        SELECT DISTINCT a.app_name, a.source_path
        FROM "__Installed Application" ia
        JOIN "__Application" a
          ON (a.name = ia.application OR a.app_name = ia.app_name)
        WHERE ia.enabled = TRUE
          AND ia.status = 'installed'
          AND a.enabled = TRUE
          AND a.source_path IS NOT NULL
          AND a.source_path <> ''
        ORDER BY a.app_name
        """
    ).fetchall()
    result: list[tuple[str, Path]] = []
    for row in rows:
        if isinstance(row, dict):
            app_name, source_path = row.get("app_name"), row.get("source_path")
        else:
            app_name, source_path = row[0], row[1]
        if source_path:
            result.append((str(app_name or ""), Path(str(source_path))))
    return result


def discover_and_register_site_hooks(
    cfg: Any,
    *,
    conn: Any = None,
    lifecycle_registry: Any = None,
    worker_registry: Any = None,
    force: bool = False,
) -> dict[str, int]:
    """Discover enabled, installed app ``hooks.py`` files and register them once.

    Uses ``"__Installed Application"`` JOIN ``"__Application"`` (authoritative
    source of truth) when ``cfg`` is a real ``SiteConfig`` or ``conn`` is given.
    Broken ``hooks.py`` modules are logged loudly per app instead of silently
    swallowed or crashing server startup.
    """
    totals = {"doc_events": 0, "whitelisted_methods": 0, "job_handlers": 0, "event_handlers": 0}
    if lifecycle_registry is None:
        from galaxy.model.lifecycle import lifecycle as _lifecycle

        lifecycle_registry = _lifecycle

    app_roots: list[Path] = []
    owns_conn = False
    db_conn = conn
    if db_conn is None and hasattr(cfg, "identity") and hasattr(cfg, "path"):
        from galaxy.database import connect_site

        db_conn = connect_site(cfg)
        owns_conn = True

    try:
        if db_conn is not None:
            for _app_name, src in installed_app_source_paths(db_conn):
                app_roots.append(src)
        else:
            # Fallback only for unit tests providing explicit apps_dir namespace
            explicit_apps_dir = getattr(cfg, "apps_dir", None)
            if explicit_apps_dir and Path(explicit_apps_dir).is_dir():
                for child in sorted(Path(explicit_apps_dir).iterdir()):
                    if child.is_dir():
                        app_roots.append(child)
    finally:
        if owns_conn and db_conn is not None:
            db_conn.close()

    seen: set[Path] = set()
    for app_root in app_roots:
        hooks_file = (app_root / "hooks.py").resolve()
        if not hooks_file.is_file() or hooks_file in seen:
            continue
        seen.add(hooks_file)
        if not force and hooks_file in _LOADED_HOOK_PATHS:
            continue
        try:
            counts = register_app_hooks(
                app_root,
                lifecycle_registry=lifecycle_registry,
                worker_registry=worker_registry,
            )
            _LOADED_HOOK_PATHS.add(hooks_file)
            for key, value in counts.items():
                totals[key] += value
        except Exception:
            logger.exception("Failed to load app hooks from %s", hooks_file)
    return totals
