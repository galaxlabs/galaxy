"""Tests for v0.44.0: UI-01 (HTMX), UI-02 (@alpinejs/csp), UI-03 (typed TS API client)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from galaxy.codegen.generators import SUPPORTED_TARGETS, generate_code

GALAXY_ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_v0440_ui01_htmx_vendored_and_wired_on_records_list():
    htmx = GALAXY_ROOT / "static" / "vendor" / "htmx.min.js"
    assert htmx.is_file() and htmx.stat().st_size > 10_000
    records_html = (GALAXY_ROOT / "web" / "templates" / "desk" / "records.html").read_text(encoding="utf-8")
    assert "/static/vendor/htmx.min.js?v=2.0.11" in records_html
    assert 'hx-boost="true"' in records_html
    assert 'hx-target="#gx-records-panel"' in records_html


def test_v0440_ui02_alpine_csp_vendored_and_no_unsafe_eval():
    alpine = GALAXY_ROOT / "static" / "vendor" / "alpine-csp.min.js"
    assert alpine.is_file() and alpine.stat().st_size > 10_000
    helper = (GALAXY_ROOT / "static" / "galaxy-alpine.js").read_text(encoding="utf-8")
    assert 'Alpine.data("gxDisclosure"' in helper
    assert "eval(" not in helper
    base_html = (GALAXY_ROOT / "web" / "templates" / "base.html").read_text(encoding="utf-8")
    assert "/static/vendor/alpine-csp.min.js?v=3.14.9" in base_html
    assert "/static/galaxy-alpine.js?v=20261227v44" in base_html
    web_init = (GALAXY_ROOT / "web" / "__init__.py").read_text(encoding="utf-8")
    assert "unsafe-eval" not in web_init


def test_v0440_ui03_ts_client_codegen_emits_typed_crud_and_lifecycle():
    assert "ts-client" in SUPPORTED_TARGETS
    bundle = SimpleNamespace(
        doctype="Vehicle Trip",
        table_name="tabVehicleTrip",
        fields=(
            SimpleNamespace(fieldname="plate", fieldtype="Data", required=True, sensitive=False, is_layout=False, is_child_table=False),
            SimpleNamespace(fieldname="distance_km", fieldtype="Int", required=False, sensitive=False, is_layout=False, is_child_table=False),
            SimpleNamespace(fieldname="fare", fieldtype="Currency", required=False, sensitive=False, is_layout=False, is_child_table=False),
            SimpleNamespace(fieldname="secret_pin", fieldtype="Secret", required=False, sensitive=True, is_layout=False, is_child_table=False),
        ),
    )
    filename, src = generate_code(bundle, target="ts-client")
    assert filename == "vehicle_trip.client.ts"
    assert "export interface VehicleTripRecord" in src
    assert "export class VehicleTripClient" in src
    assert "plate: string | null;" in src
    assert "distance_km?: number | null;" in src
    assert "fare?: string | null;" in src
    assert "secret_pin" not in src
    for method in ("async list(", "async get(", "async create(", "async update(", "async remove(", "async action("):
        assert method in src
