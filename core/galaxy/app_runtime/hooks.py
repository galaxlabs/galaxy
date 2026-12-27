"""Dynamic installed-app hooks & plugin loader (CORE-08, CORE-09, BUG-025).

Safely discovers an installed app's ``hooks.py`` module (declarative mappings:
``doc_events``, ``whitelisted_methods``, ``job_handlers``, ``event_handlers``)
and wires them into Galaxy's lifecycle, method, and worker registries.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any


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
