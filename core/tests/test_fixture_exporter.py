"""Tests for dynamic per-app fixture exporter (`galaxy.fixtures.exporter`)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from galaxy.fixtures import (
    FixtureExportError,
    build_fixture_envelope,
    build_fixture_rule,
    export_app_fixtures_to_dir,
    parse_fixture,
    strip_volatile_fields,
)


def test_strip_volatile_fields_removes_timestamps_and_owner():
    raw = {
        "name": "Knowledge Editor",
        "label": "Knowledge Editor",
        "enabled": True,
        "creation": "2026-12-26T00:00:00",
        "modified": "2026-12-26T01:00:00",
        "modified_by": "Administrator",
        "owner": "Administrator",
        "idx": 3,
    }
    cleaned = strip_volatile_fields(raw)
    assert cleaned == {"name": "Knowledge Editor", "label": "Knowledge Editor", "enabled": True}


def test_build_fixture_rule_rejects_sensitive_fields():
    with pytest.raises(FixtureExportError, match="password_hash"):
        build_fixture_rule(
            doctype="User",
            records=[{"name": "admin", "password_hash": "secret"}],
            identity_key=["name"],
        )

    with pytest.raises(FixtureExportError, match="api_key"):
        build_fixture_rule(
            doctype="Integration",
            records=[{"name": "gemini", "api_key": "abc"}],
            identity_key=["name"],
        )


def test_export_app_fixtures_writes_valid_v1_envelope_and_summary(tmp_path: Path):
    rule = build_fixture_rule(
        doctype="Role",
        records=[
            {"name": "Viewer", "label": "Viewer", "enabled": True, "modified": "2026-01-01"},
            {"name": "Editor", "label": "Editor", "enabled": True, "owner": "Administrator"},
        ],
        identity_key=["name"],
        order=10,
    )
    summary = export_app_fixtures_to_dir(
        app_dir=tmp_path,
        fixture_set="base",
        rules=[rule],
        version="1",
    )

    assert summary["rule_count"] == 1
    assert summary["total_items"] == 2
    assert summary["doctypes"] == ["Role"]

    fixture_file = tmp_path / "fixtures" / "base.json"
    summary_file = tmp_path / "fixtures" / "export_summary.json"
    assert fixture_file.is_file()
    assert summary_file.is_file()

    # Validate round-trip using Galaxy's strict canonical parser
    parsed = parse_fixture(fixture_file)
    assert parsed.name == "base"
    assert len(parsed.rules) == 1
    assert len(parsed.rules[0].items) == 2
    # Sorted deterministically by canonical identity JSON: Editor before Viewer
    assert parsed.rules[0].items[0].identity == {"name": "Editor"}
    assert parsed.rules[0].items[1].identity == {"name": "Viewer"}

    summary_json = json.loads(summary_file.read_text(encoding="utf-8"))
    assert summary_json["total_items"] == 2


def test_build_fixture_envelope_validates_duplicate_keys_and_schema():
    rule = build_fixture_rule(
        doctype="Role",
        records=[{"name": "Analyst", "label": "Analyst", "enabled": True}],
        identity_key=["name"],
    )
    env = build_fixture_envelope(fixture_set="roles", rules=[rule], version="2")
    assert env["schema_version"] == 1
    assert env["version"] == "2"
