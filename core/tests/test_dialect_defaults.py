"""Pure tests for safe PostgreSQL/MySQL default compilation."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from galaxy.db.dialects import DefaultExpression, DialectError
from galaxy.db.dialects.mysql import MySQLDialect
from galaxy.db.dialects.postgres import PostgresDialect


@pytest.mark.parametrize(
    "value,postgres,mysql",
    [
        ("O'Reilly", "'O''Reilly'", "'O''Reilly'"),
        (42, "42", "42"),
        (Decimal("12.340"), "12.340", "12.340"),
        (True, "TRUE", "1"),
        (False, "FALSE", "0"),
        (None, "NULL", "NULL"),
        (date(2026, 8, 10), "'2026-08-10'", "'2026-08-10'"),
        (DefaultExpression.CURRENT_TIMESTAMP, "CURRENT_TIMESTAMP", "CURRENT_TIMESTAMP"),
    ],
)
def test_default_literals_and_approved_expressions(value, postgres, mysql):
    assert PostgresDialect().compile_default(value) == postgres
    assert MySQLDialect().compile_default(value) == mysql


def test_string_that_looks_like_expression_remains_a_literal():
    assert PostgresDialect().compile_default("now()") == "'now()'"


@pytest.mark.parametrize(
    "value",
    ["x; DROP TABLE customer", "x -- comment", "x /* comment */", float("inf"), object()],
)
def test_unsafe_or_unsupported_defaults_are_rejected(value):
    with pytest.raises(DialectError):
        PostgresDialect().compile_default(value)


def test_ddl_uses_safe_default_renderer():
    sql = PostgresDialect().compile_add_column(
        {
            "table": "customer",
            "column": {
                "name": "status",
                "logical_type": "Data",
                "default": "O'Reilly",
            },
        }
    )
    assert sql.endswith("DEFAULT 'O''Reilly'")


def test_ddl_distinguishes_missing_default_from_explicit_null():
    postgres = PostgresDialect()
    base = {"name": "note", "logical_type": "Data"}
    without_default = postgres.compile_add_column({"table": "customer", "column": base})
    with_null = postgres.compile_add_column(
        {"table": "customer", "column": {**base, "default": None}}
    )
    assert " DEFAULT " not in without_default
    assert with_null.endswith("DEFAULT NULL")
