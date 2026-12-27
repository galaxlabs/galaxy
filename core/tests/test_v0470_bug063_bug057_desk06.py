"""Regression tests for v0.47.0: BUG-063, BUG-057, and DESK-06."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from galaxy.core.printing import render_document_html

GALAXY_ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_v0470_bug063_child_table_inherits_parent_permission():
    src = (GALAXY_ROOT / "document" / "service.py").read_text(encoding="utf-8")
    assert 'self._authorize(context, "read", child)' not in src
    assert 'self._authorize(context, "write", child)' not in src
    assert "via_parent=True" in src
    assert "writable = set(bundle.writable_fields) if child else set(self.policy.writable_fields(context, bundle))" in src


def test_v0470_bug057_print_hide_excludes_field_from_print_html():
    bundle = SimpleNamespace(
        doctype="Invoice",
        fields=(
            SimpleNamespace(fieldname="customer", label="Customer", fieldtype="Data", is_layout=False, is_child_table=False, sensitive=False, hidden=False, print_hide=False),
            SimpleNamespace(fieldname="internal_margin", label="Internal Margin", fieldtype="Currency", is_layout=False, is_child_table=False, sensitive=False, hidden=False, print_hide=True),
        ),
    )
    html = render_document_html(bundle, {"customer": "Acme", "internal_margin": "450.00"})
    assert "Acme" in html
    assert "450.00" not in html
    assert "Internal Margin" not in html


def test_v0470_bug057_report_hide_no_copy_allow_on_submit_set_only_once_fetch_from():
    dt_src = (GALAXY_ROOT / "core" / "data_transfer.py").read_text(encoding="utf-8")
    assert 'getattr(f, "report_hide", False)' in dt_src
    assert 'getattr(f, "hidden", False)' in dt_src

    svc_src = (GALAXY_ROOT / "document" / "service.py").read_text(encoding="utf-8")
    assert "allow_on_submit" in svc_src
    assert "set_only_once" in svc_src
    assert "can only be set once" in svc_src
    assert "no_copy" in svc_src

    controls = (GALAXY_ROOT / "web" / "templates" / "desk" / "_controls.html").read_text(encoding="utf-8")
    assert "data-fetch-from=" in controls
    assert "data-fetch-if-empty=" in controls


def test_v0470_desk06_report_view_has_pagination_and_correct_colspan():
    records = (GALAXY_ROOT / "web" / "templates" / "desk" / "records.html").read_text(encoding="utf-8")
    assert "data-report-pagination" in records
    assert 'view=report&group_by=' in records
    assert 'colspan="{{ (fields|length) + 2 }}"' in records
    assert "pagination.total if pagination else records|length" in records
