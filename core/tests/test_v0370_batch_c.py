"""Behavioral tests for v0.37.0 Batch C (DESK-06, DESK-07, DESK-20, BUG-040)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from galaxy.core.password_reset import create_reset_token, verify_reset_token
from galaxy.core.query_report import (
    QueryReportError,
    build_saved_report,
    format_report_export,
    run_query_report,
    validate_select_sql,
)


def test_desk07_validate_select_sql_blocks_mutations_and_multi_statement():
    assert validate_select_sql('SELECT name FROM "__DocType";') == 'SELECT name FROM "__DocType"'
    assert validate_select_sql('WITH x AS (SELECT 1) SELECT * FROM x').startswith("WITH")
    for bad in (
        "",
        'DELETE FROM "__User"',
        'SELECT 1; DROP TABLE "__User"',
        'SELECT * FROM "__DocType" -- comment\n; SELECT 1',
        'UPDATE "__User" SET enabled = false',
        'INSERT INTO "__User" (name) VALUES (\'x\')',
    ):
        with pytest.raises(QueryReportError):
            validate_select_sql(bad)


def test_desk07_run_query_report_and_export_csv_json():
    conn = MagicMock()
    cur = MagicMock()
    cur.fetchall.return_value = [{"name": "Book", "count": 5}, {"name": "Author", "count": 2}]
    cur.description = [("name",), ("count",)]
    conn.execute.return_value = cur

    res = run_query_report(conn, 'SELECT name, count FROM stats', max_rows=100)
    assert res["columns"] == ["name", "count"]
    assert res["row_count"] == 2
    assert res["truncated"] is False

    mt, csv_text = format_report_export(res, fmt="csv")
    assert "text/csv" in mt
    assert "name,count" in csv_text and "Book,5" in csv_text

    mt_j, json_text = format_report_export(res, fmt="json")
    assert mt_j == "application/json"
    assert '"Book"' in json_text


def test_desk06_build_saved_report_validates_type_and_sql():
    rep = build_saved_report(
        name="Books Summary",
        doctype="Book",
        report_type="query",
        sql="SELECT name FROM tabBook",
        sort_order="desc",
    )
    assert rep["report_type"] == "query"
    assert rep["sort_order"] == "desc"
    with pytest.raises(QueryReportError):
        build_saved_report(name="Bad", doctype="Book", report_type="query", sql="DROP TABLE tabBook")


def test_desk20_reset_token_accepts_valid_and_rejects_tampered_or_expired():
    secret = "test-secret-key-1234567890"
    tok = create_reset_token("bilal", secret=secret, ttl_seconds=600, now=1000)
    assert verify_reset_token(tok, secret=secret, now=1200) == "bilal"
    # Expired
    assert verify_reset_token(tok, secret=secret, now=1700) is None
    # Wrong secret
    assert verify_reset_token(tok, secret="other-secret", now=1200) is None
    # Tampered signature
    b64, _, sig = tok.partition(".")
    assert verify_reset_token(f"{b64}.{'0' * len(sig)}", secret=secret, now=1200) is None
