"""Regression test for BUG-054: all 54 DOCFIELD_FIELDS persist across loader, meta_service, compiler, and kernel."""

from __future__ import annotations

from dataclasses import fields
from pathlib import Path

from galaxy.core.metadata import DOCFIELD_FIELDS
from galaxy.model.compiler import CompiledField, _append_compiled

GALAXY_ROOT = Path(__file__).resolve().parents[1] / "galaxy"
_SYSTEM_COLS = frozenset({
    "id", "name", "owner", "created_at", "created_by", "modified_at",
    "modified_by", "revision", "idx", "parent_id", "parent_doctype", "parent_field",
})

_SEVENTEEN_FLAGS = (
    "fetch_from",
    "fetch_if_empty",
    "mandatory_depends_on",
    "read_only_depends_on",
    "ignore_user_permissions",
    "allow_on_submit",
    "translatable",
    "set_only_once",
    "no_copy",
    "print_hide",
    "report_hide",
    "in_standard_filter",
    "in_global_search",
    "bold",
    "allow_in_quick_entry",
    "allow_bulk_edit",
    "link_filters",
)


def test_v0420_all_docfield_settings_present_in_loader_compiler_meta_service():
    meta_names = [
        f["fieldname"] for f in DOCFIELD_FIELDS
        if f.get("fieldtype") not in ("Tab Break", "Section Break", "Column Break")
        and f["fieldname"] not in _SYSTEM_COLS
    ]
    loader_src = (GALAXY_ROOT / "core" / "loader.py").read_text(encoding="utf-8")
    meta_svc_src = (GALAXY_ROOT / "model" / "meta_service.py").read_text(encoding="utf-8")
    kernel_src = (GALAXY_ROOT / "bootstrap" / "kernel.py").read_text(encoding="utf-8")
    compiled_names = {f.name for f in fields(CompiledField)}

    missing_loader = [n for n in meta_names if f'"{n}"' not in loader_src]
    missing_meta_svc = [n for n in meta_names if f'"{n}"' not in meta_svc_src]
    missing_compiler = [n for n in meta_names if n not in compiled_names]
    missing_kernel = [n for n in _SEVENTEEN_FLAGS if n not in kernel_src]

    assert missing_loader == [], f"Missing in loader.py: {missing_loader}"
    assert missing_meta_svc == [], f"Missing in meta_service.py: {missing_meta_svc}"
    assert missing_compiler == [], f"Missing in CompiledField: {missing_compiler}"
    assert missing_kernel == [], f"Missing in kernel.py: {missing_kernel}"


def test_v0420_compiled_field_to_dict_round_trips_all_17_settings():
    from galaxy.model.field_type_registry import FieldTypeRegistry

    registry = FieldTypeRegistry()
    raw = {
        "fieldname": "customer_name",
        "label": "Customer Name",
        "fieldtype": "Data",
        "fetch_from": "customer.customer_name",
        "fetch_if_empty": True,
        "mandatory_depends_on": "eval:doc.is_vip",
        "read_only_depends_on": "eval:doc.locked",
        "ignore_user_permissions": True,
        "allow_on_submit": True,
        "translatable": True,
        "set_only_once": True,
        "no_copy": True,
        "print_hide": True,
        "report_hide": True,
        "in_standard_filter": True,
        "in_global_search": True,
        "bold": True,
        "allow_in_quick_entry": True,
        "allow_bulk_edit": True,
        "link_filters": '{"active": 1}',
    }
    out: list[CompiledField] = []
    _append_compiled(out, set(), raw, registry, is_system=False)
    cf = out[0]
    d = cf.to_dict()
    for name in _SEVENTEEN_FLAGS:
        assert d[name] == raw[name], f"{name} mismatch: {d[name]!r} != {raw[name]!r}"
