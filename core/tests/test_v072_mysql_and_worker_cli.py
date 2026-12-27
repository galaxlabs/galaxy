"""Tests for v0.7.2: MySQL compile_create_table nullable bug fix and worker CLI."""

from __future__ import annotations

from galaxy.db.dialects.mysql import MySQLDialect


def test_mysql_compile_create_table_handles_none_default_without_name_error():
    dialect = MySQLDialect()
    stmts = dialect.compile_create_table({
        "table": "sample_items",
        "columns": [
            {"name": "id", "logical_type": "Data", "nullable": False, "default": None},
            {"name": "note", "logical_type": "Text", "nullable": True, "default": None},
            {"name": "title", "logical_type": "Data", "nullable": False, "default": "Untitled"},
        ],
    })
    assert len(stmts) == 1
    ddl = stmts[0]
    assert "`id`" in ddl
    assert "NOT NULL" in ddl
    assert "DEFAULT NULL" in ddl
    assert "'Untitled'" in ddl
