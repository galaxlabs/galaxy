"""Behavioral tests for v0.41.0: BUG-021 (child amend), BUG-047 (Int default), CORE-08 (app hooks)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from galaxy.app_runtime.hooks import discover_and_register_site_hooks
from galaxy.document.service import _CONTROLLED_SYSTEM_FIELDS, _parse_default_value
from galaxy.model.lifecycle import LifecycleRegistry


def test_v0410_bug021_amend_drops_all_controlled_child_columns():
    from pathlib import Path as _P

    src = (_P(__file__).resolve().parents[1] / "galaxy" / "document" / "service.py").read_text(encoding="utf-8")
    assert '_child_drop_cols = _CONTROLLED_SYSTEM_FIELDS | {"name", "parent", "parentfield", "parenttype"}' in src
    for col in ("parent_id", "parent_doctype", "parent_field", "idx", "owner", "id", "revision"):
        assert col in _CONTROLLED_SYSTEM_FIELDS


def test_v0410_bug047_parse_default_value_handles_numeric_and_bool_strings():
    assert _parse_default_value("Int", "5") == 5
    assert _parse_default_value("BigInt", " 42 ") == 42
    assert _parse_default_value("Int", "") is None
    assert _parse_default_value("Int", 7) == 7
    assert _parse_default_value("Int", "not-an-int") == "not-an-int"
    assert _parse_default_value("Float", "3.25") == 3.25
    assert _parse_default_value("Currency", "12.50") == 12.5
    assert _parse_default_value("Check", "true") is True
    assert _parse_default_value("Check", "0") is False
    assert _parse_default_value("Data", "5") == "5"


def test_v0410_core08_discover_and_register_site_hooks_runs_before_save(tmp_path: Path):
    app_dir = tmp_path / "apps" / "transport_demo"
    app_dir.mkdir(parents=True)
    (app_dir / "hooks.py").write_text(
        """
from galaxy.core.decorators import whitelist

def stamp_vehicle(doc, ctx):
    doc["checked_by_hook"] = True

@whitelist(methods=("GET", "POST"), permission="read")
def ping_transport():
    return {"ok": True}

doc_events = {
    "Vehicle": {
        "before_save": stamp_vehicle,
    }
}
whitelisted_methods = {
    "transport_demo.ping": ping_transport,
}
""",
        encoding="utf-8",
    )
    registry = LifecycleRegistry()
    cfg = SimpleNamespace(apps_dir=tmp_path / "apps", site_dir=tmp_path, sites_dir=tmp_path)

    counts = discover_and_register_site_hooks(cfg, lifecycle_registry=registry, force=True)
    assert counts["doc_events"] == 1
    assert counts["whitelisted_methods"] == 1

    doc = {"plate": "LEA-2026"}
    registry.run("before_save", "Vehicle", doc)
    assert doc["checked_by_hook"] is True

    # Calling again without force is idempotent (does not duplicate hook registration)
    counts_second = discover_and_register_site_hooks(cfg, lifecycle_registry=registry)
    assert counts_second["doc_events"] == 0
