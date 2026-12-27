"""Regression tests for v0.27.0 (BUG-002: identity_guard wired into planner/service)."""

from pathlib import Path

from galaxy.db.dialects.postgres import PostgresDialect
from galaxy.db.introspection import ActualSchema, ColumnSchema
from galaxy.migration.planner import DesiredSchema, diff_schema
from galaxy.model.compiler import compile_doctype

ROOT = Path(__file__).resolve().parents[1]


def _schemas():
    bundle = compile_doctype(
        {"name": "Legacy Book", "storage_mode": "table", "table_name": "tabLegacyBook"},
        fields=[{"fieldname": "isbn", "label": "ISBN", "fieldtype": "Data", "nullable": False, "unique": True, "idx": 1}],
    )
    desired = DesiredSchema.from_bundle(bundle, site_fingerprint="test-fp")
    dialect = PostgresDialect()
    actual = ActualSchema(
        table=desired.table,
        columns=tuple(
            ColumnSchema(name=c.name, type=dialect.map_field_type(c), nullable=True, default=None)
            for c in desired.columns
        ),
        indexes=(),
        unique_constraints=(),
    )
    return desired, actual, dialect


def test_bug_002_verified_legacy_identity_is_class_a_while_non_identity_stays_b():
    desired, actual, dialect = _schemas()
    diff_safe = diff_schema(desired, actual, dialect, table_exists=True, identity_safe=True)
    by_col_null = {op.column_name: op.risk for op in diff_safe.operations if op.kind == "alter_nullability"}
    assert by_col_null["id"] == "A"
    assert by_col_null["name"] == "A"
    assert by_col_null["isbn"] == "B"

    by_idx = {op.columns: op.risk for op in diff_safe.operations if op.kind == "create_index"}
    assert by_idx[("id",)] == "A"
    assert by_idx[("name",)] == "A"
    assert by_idx[("isbn",)] == "B"


def test_bug_002_unverified_legacy_identity_remains_class_b():
    desired, actual, dialect = _schemas()
    diff_unsafe = diff_schema(desired, actual, dialect, table_exists=True, identity_safe=False)
    by_col_null = {op.column_name: op.risk for op in diff_unsafe.operations if op.kind == "alter_nullability"}
    assert by_col_null["id"] == "B"
    assert by_col_null["name"] == "B"
    assert by_col_null["isbn"] == "B"


def test_bug_002_migration_service_wires_identity_guard():
    src = (ROOT / "galaxy" / "migration" / "service.py").read_text(encoding="utf-8")
    assert "inspect_identity_column_readiness" in src
    assert "identity_safe=identity_safe" in src
