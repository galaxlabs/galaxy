"""Regression tests for v0.46.0: BUG-061, BUG-062, CORE-10, and UI-03."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from galaxy.codegen.generators import generate_code

GALAXY_ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_v0460_bug061_hx_boost_scoped_only_to_pagination():
    html = (GALAXY_ROOT / "web" / "templates" / "desk" / "records.html").read_text(encoding="utf-8")
    # Section itself must NOT hijack record detail links
    assert '<section class="panel list-panel" id="gx-records-panel" aria-labelledby="record-list-title" data-list-view>' in html
    # Pagination container DOES use hx-boost
    assert 'data-server-pagination hx-boost="true"' in html


def test_v0460_bug062_list_view_rebinds_after_htmx_swap():
    js = (GALAXY_ROOT / "static" / "list-view.js").read_text(encoding="utf-8")
    assert "function initListViews(scope)" in js
    assert 'dataset.gxListInit === "1"' in js
    assert 'document.addEventListener("htmx:afterSwap"' in js
    assert 'document.addEventListener("htmx:load"' in js


def test_v0460_core10_cli_worker_passes_cfg_to_registry():
    cli = (GALAXY_ROOT / "cli.py").read_text(encoding="utf-8")
    assert "registry = build_default_registry(cfg)" in cli


def test_v0460_ui03_ts_client_wraps_data_envelope_and_revision():
    bundle = SimpleNamespace(
        doctype="Vehicle Trip",
        table_name="tabVehicleTrip",
        fields=(
            SimpleNamespace(fieldname="plate", fieldtype="Data", required=True, sensitive=False, is_layout=False, is_child_table=False),
        ),
    )
    _name, src = generate_code(bundle, target="ts-client")
    assert "JSON.stringify({ data: payload })" in src
    assert "expectedRevision?: number" in src
    assert "envelope.expected_revision = expectedRevision" in src
    assert "X-CSRF-Token" in src
    assert "data.items ?? data.documents ?? []" in src
