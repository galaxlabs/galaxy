"""Scoped Runtime Feature Flags & Configuration Registry (inspired by platform-engine)."""

from __future__ import annotations

from threading import Lock
from typing import Any


class FeatureFlagRegistry:
    """Thread-safe feature flag registry with global defaults & per-site overrides."""

    def __init__(self, defaults: dict[str, bool] | None = None) -> None:
        self._lock = Lock()
        self._defaults: dict[str, bool] = dict(defaults or {
            "studio.codegen_enabled": True,
            "studio.scaffolder_enabled": True,
            "desk.rtl_print_enabled": True,
            "desk.data_import_enabled": True,
            "views.kanban_enabled": False,
            "views.calendar_enabled": False,
            "views.pivot_enabled": False,
            "social.comments_enabled": True,
        })
        self._overrides: dict[tuple[str, str], bool] = {}

    def is_enabled(self, flag: str, *, site_key: str | None = None, default: bool = False) -> bool:
        with self._lock:
            if site_key is not None and (site_key, flag) in self._overrides:
                return self._overrides[(site_key, flag)]
            return self._defaults.get(flag, default)

    def set_override(self, flag: str, value: bool, *, site_key: str) -> None:
        with self._lock:
            self._overrides[(site_key, flag)] = bool(value)

    def clear_override(self, flag: str, *, site_key: str) -> None:
        with self._lock:
            self._overrides.pop((site_key, flag), None)

    def snapshot(self, *, site_key: str | None = None) -> dict[str, bool]:
        with self._lock:
            result = dict(self._defaults)
            if site_key is not None:
                for (s, key), val in self._overrides.items():
                    if s == site_key:
                        result[key] = val
            return result
