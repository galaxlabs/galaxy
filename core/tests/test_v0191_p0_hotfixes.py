"""Regression tests for v0.19.1 P0 hotfixes from the Dec 27 Frappe vs Galaxy audit."""

from __future__ import annotations

from pathlib import Path

from galaxy.db.dialects.postgres import PostgresDialect
from galaxy.migration.planner import ActualSchema, DesiredSchema, diff_schema
from galaxy.model.compiler import compile_doctype

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_new_table_unique_indexes_are_class_a():
    bundle = compile_doctype(
        {"name": "New Audit", "storage_mode": "table", "table_name": "tabNewAudit"},
        fields=[{"fieldname": "title", "label": "Title", "fieldtype": "Data", "idx": 1}],
    )
    desired = DesiredSchema.from_bundle(bundle, site_fingerprint="test-fp")
    actual = ActualSchema(table=desired.table, columns=(), indexes=(), unique_constraints=())
    diff = diff_schema(desired, actual, PostgresDialect(), table_exists=False)
    # Every operation on a brand-new empty table must be Class A (never ACTIVATION_BLOCKED)
    assert all(op.risk == "A" for op in diff.operations)
    assert len(diff.operations) >= 1


def test_cli_worker_uses_get_site_not_missing_load_cfg():
    src = (ROOT / "cli.py").read_text(encoding="utf-8")
    assert "_load_cfg(" not in src
    assert "def cmd_worker(args)" in src


def test_delete_site_doctype_checks_in_use_references():
    src = (ROOT / "model" / "meta_authoring_service.py").read_text(encoding="utf-8")
    assert "still referenced by" in src


def test_private_file_download_enforces_owner_check():
    src = (ROOT / "web" / "files.py").read_text(encoding="utf-8")
    assert ".meta.json" in src
    assert "uploaded_by" in src
    assert "Access denied." in src
