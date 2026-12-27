"""Tests for v0.48.0: BUG-064 (multi-level DocPerm), BUG-066 (dict JSON), and BUG-067 (hook unload)."""

from __future__ import annotations

from pathlib import Path

import pytest

from galaxy.app_runtime.hooks import (
    _LOADED_HOOK_PATHS,
    _REGISTERED_BY_HOOK_PATH,
    unload_app_hooks,
)
from galaxy.core.decorators import (
    register_whitelisted_method,
    resolve_whitelisted_method,
    unregister_whitelisted_method,
    whitelist,
)
from galaxy.core.loader import MetadataError, _json_or_str, _normalize_perm_level
from galaxy.model.lifecycle import LifecycleRegistry


def test_v0480_bug064_normalize_perm_level_preserves_ints_and_rejects_negative():
    assert _normalize_perm_level(0) == "0"
    assert _normalize_perm_level(1) == "1"
    assert _normalize_perm_level(2) == "2"
    assert _normalize_perm_level("Admin") == "admin"
    assert _normalize_perm_level(None) == "read"
    assert _normalize_perm_level("") == "read"
    with pytest.raises(MetadataError):
        _normalize_perm_level(-1)
    with pytest.raises(MetadataError):
        _normalize_perm_level(True)


def test_v0480_bug066_json_or_str_serializes_dicts_and_lists():
    assert _json_or_str(None) is None
    assert _json_or_str('{"op":"eq"}') == '{"op":"eq"}'
    assert _json_or_str({"b": 2, "a": 1}) == '{"a": 1, "b": 2}'
    assert _json_or_str([1, 2]) == "[1, 2]"


def test_v0480_bug067_unload_app_hooks_removes_methods_and_doc_events(tmp_path: Path):
    hooks_file = (tmp_path / "hooks.py").resolve()
    reg = LifecycleRegistry()

    def fn(doc, ctx):
        doc["hit"] = True

    @whitelist(methods=("GET",), permission="read")
    def api_fn():
        return {"ok": True}

    reg.register("before_save", "Trip", fn)
    register_whitelisted_method("demo.api_fn", api_fn)
    _LOADED_HOOK_PATHS.add(hooks_file)
    _REGISTERED_BY_HOOK_PATH[hooks_file] = {
        "doc_events": [("before_save", "Trip", fn)],
        "whitelisted_methods": ["demo.api_fn"],
    }

    assert resolve_whitelisted_method("demo.api_fn") is not None
    assert unload_app_hooks(hooks_file, lifecycle_registry=reg) is True
    assert resolve_whitelisted_method("demo.api_fn") is None
    assert hooks_file not in _LOADED_HOOK_PATHS

    doc = {}
    reg.run("before_save", "Trip", doc)
    assert "hit" not in doc
    assert unregister_whitelisted_method("demo.nonexistent") is False
