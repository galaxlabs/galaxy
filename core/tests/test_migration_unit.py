"""Pure deterministic F5 migration planning tests."""

from __future__ import annotations

from datetime import UTC, datetime

from galaxy.db.dialects.postgres import PostgresDialect
from galaxy.db.introspection import ActualSchema, ColumnSchema
from galaxy.migration import DesiredSchema, build_plan, diff_schema
from galaxy.model.compiler import compile_doctype


def _desired(*fields: dict) -> DesiredSchema:
    bundle = compile_doctype(
        {
            "name": "Customer",
            "label": "Customer",
            "application": "demo",
            "storage_mode": "table",
            "table_name": "tabCustomer",
        },
        fields=list(fields),
        include_system_fields=False,
    )
    return DesiredSchema.from_bundle(bundle, "source-test")


def _plan(desired: DesiredSchema, actual: ActualSchema, *, exists: bool = True):
    dialect = PostgresDialect()
    diff = diff_schema(desired, actual, dialect, table_exists=exists)
    return build_plan(
        "test.local",
        "source-test",
        dialect,
        (desired,),
        (diff,),
        now=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_create_table_plan_is_deterministic_and_dialect_compiled():
    desired = _desired({"fieldname": "customer_name", "label": "Name", "fieldtype": "Data"})
    actual = ActualSchema(table=desired.table)
    first = _plan(desired, actual, exists=False)
    second = _plan(desired, actual, exists=False)
    assert first.plan_hash == second.plan_hash
    assert [operation.kind for operation in first.operations] == ["create_table"]
    assert first.risk == "A"
    assert first.sql_preview[0][0].startswith('CREATE TABLE IF NOT EXISTS "tabCustomer"')


def test_nullable_add_column_and_ordinary_index_are_risk_a():
    desired = _desired(
        {
            "fieldname": "email",
            "label": "Email",
            "fieldtype": "Data",
            "nullable": True,
            "indexed": True,
        }
    )
    plan = _plan(desired, ActualSchema(table=desired.table))
    assert [operation.kind for operation in plan.operations] == [
        "add_column",
        "create_index",
    ]
    assert plan.risk == "A"


def test_not_null_and_unique_require_risk_b_review():
    not_null = _desired(
        {
            "fieldname": "code",
            "label": "Code",
            "fieldtype": "Data",
            "nullable": False,
        }
    )
    not_null_plan = _plan(not_null, ActualSchema(table=not_null.table))
    assert not_null_plan.risk == "B"
    assert not_null_plan.required_backfill is True
    assert "NOT NULL" in not_null_plan.warnings[0]

    unique = _desired(
        {
            "fieldname": "email",
            "label": "Email",
            "fieldtype": "Data",
            "unique": True,
        }
    )
    unique_plan = _plan(
        unique,
        ActualSchema(
            table=unique.table,
            columns=(ColumnSchema("email", "TEXT", True, None),),
        ),
    )
    assert [operation.kind for operation in unique_plan.operations] == ["create_index"]
    assert unique_plan.risk == "B"
    assert "UNIQUE INDEX" in unique_plan.sql_preview[0][0]


def test_destructive_drop_is_risk_c():
    desired = _desired()
    actual = ActualSchema(
        table=desired.table,
        columns=(ColumnSchema("legacy", "TEXT", True, None),),
    )
    plan = _plan(desired, actual)
    assert [operation.kind for operation in plan.operations] == ["drop_column"]
    assert plan.risk == "C"
    assert plan.approval_required is True
