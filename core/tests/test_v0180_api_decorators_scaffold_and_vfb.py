"""Tests for v0.18.0 pure-core decorators, app api/ scaffolding, and VFB parity."""

from __future__ import annotations

from pathlib import Path

from galaxy.codegen.scaffold import scaffold_app, scaffold_doctype
from galaxy.core.decorators import (
    agent_tool,
    get_agent_tool_spec,
    get_harness_task_spec,
    get_whitelist_spec,
    harness_task,
    resolve_allowed_api_fields,
    whitelist,
)
from galaxy.model.compiler import compile_doctype

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_pure_core_decorators_and_api_field_resolution():
    @whitelist(methods=("GET", "POST"), allow_guest=False, permission="read", allowed_fields=("title",))
    @agent_tool(name="list_books", description="List books", permission="read", read_only=True)
    @harness_task(timeout_s=15, retries=2)
    def sample_handler():
        return {"ok": True}

    ws = get_whitelist_spec(sample_handler)
    assert ws is not None and ws.methods == ("GET", "POST") and ws.allow_guest is False
    ats = get_agent_tool_spec(sample_handler)
    assert ats is not None and ats.name == "list_books" and ats.read_only is True
    hts = get_harness_task_spec(sample_handler)
    assert hts is not None and hts.timeout_s == 15 and hts.retries == 2

    bundle = compile_doctype(
        {"name": "Book", "storage_mode": "table"},
        fields=[
            {"fieldname": "title", "label": "Title", "fieldtype": "Data", "idx": 1},
            {"fieldname": "secret_note", "label": "Secret", "fieldtype": "Data", "sensitive": True, "idx": 2},
            {"fieldname": "hidden_flag", "label": "Hidden", "fieldtype": "Check", "hidden": True, "idx": 3},
        ],
    )
    allowed_get = resolve_allowed_api_fields(bundle, "get")
    assert "title" in allowed_get
    assert "secret_note" not in allowed_get
    assert "hidden_flag" not in allowed_get


def test_scaffold_app_and_doctype_generate_api_folder(tmp_path: Path):
    app = scaffold_app(tmp_path, "Library App", module_name="Catalog")
    api_init = Path(app["api_dir"]) / "__init__.py"
    assert api_init.exists()
    assert "REGISTERED_APIS" in api_init.read_text(encoding="utf-8")

    bundle = compile_doctype(
        {"name": "Book", "application": "Library App", "module": "Catalog", "storage_mode": "table"},
        fields=[
            {"fieldname": "title", "label": "Title", "fieldtype": "Data", "idx": 1},
            {"fieldname": "api_key_ref", "label": "Key", "fieldtype": "Data", "sensitive": True, "idx": 2},
        ],
    )
    dt = scaffold_doctype(tmp_path, bundle)
    api_file = Path(dt["api_file"])
    assert api_file.exists()
    code = api_file.read_text(encoding="utf-8")
    assert "@whitelist" in code
    assert "GET_FIELDS" in code
    assert "api_key_ref" not in code
    assert "REGISTERED_APIS['Book']" in api_init.read_text(encoding="utf-8")


def test_vfb_palette_parity_and_api_exposure_controls():
    vfb = (ROOT / "static" / "visual-form-builder.js").read_text(encoding="utf-8")
    # Invalid fieldtypes removed
    for bad in ('type: "Text Editor"', 'type: "Password"', 'type: "Read Only"'):
        assert bad not in vfb
    # Non-canonical in_filter replaced by filterable
    assert "in_filter" not in vfb
    assert 'data-vfb-prop="filterable"' in vfb
    # Per-field API exposure matrix + security & layout controls present
    for key in ("api_get", "api_list", "api_post", "api_patch", "api_export", "api_import", "sensitive", "permission_level", "dynamic_link_source", "nullable", "indexed"):
        assert f'data-vfb-prop="{key}"' in vfb
