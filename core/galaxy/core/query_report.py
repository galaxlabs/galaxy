"""Safe read-only Query Report Runner (SELECT-only validation).

Inspired by Frappe's Query Report + legacy galaxy report validation.
Blocks any mutating/DDL/multi-statement SQL before execution.
"""

from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

_FORBIDDEN_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|VACUUM|REINDEX|SET|DO|CALL|EXECUTE)\b",
    re.IGNORECASE,
)


class QueryReportError(ValueError):
    """Raised when a report query violates read-only safety rules."""


def validate_select_sql(sql_text: str) -> str:
    """Validate that ``sql_text`` is a single read-only SELECT/WITH statement."""
    cleaned = (sql_text or "").strip()
    if not cleaned:
        raise QueryReportError("Report SQL cannot be empty.")
    # Strip trailing semicolon only; reject embedded semicolons (multi-statement).
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if ";" in cleaned:
        raise QueryReportError("Multiple SQL statements are not allowed.")
    # Strip line comments and block comments before keyword checks
    no_comments = re.sub(r"--[^\n]*", " ", cleaned)
    no_comments = re.sub(r"/\*.*?\*/", " ", no_comments, flags=re.DOTALL).strip()
    if not re.match(r"^(SELECT|WITH)\b", no_comments, re.IGNORECASE):
        raise QueryReportError("Only SELECT or WITH queries are permitted in Query Reports.")
    if _FORBIDDEN_RE.search(no_comments):
        raise QueryReportError("Report SQL contains a forbidden mutating or DDL keyword.")
    return cleaned


def run_query_report(
    conn: Any,
    sql_text: str,
    params: dict[str, Any] | tuple[Any, ...] | None = None,
    *,
    max_rows: int = 500,
) -> dict[str, Any]:
    """Execute a validated read-only Query Report and return columns + rows."""
    safe_sql = validate_select_sql(sql_text)
    limit = max(1, min(int(max_rows), 5000))
    wrapped = f"SELECT * FROM ({safe_sql}) AS _galaxy_report LIMIT {limit}"
    cur = conn.execute(wrapped, params or ())
    rows_raw = cur.fetchall()
    rows: list[dict[str, Any]] = []
    columns: list[str] = []
    for r in rows_raw:
        d = dict(r) if isinstance(r, dict) else r
        if not columns and isinstance(d, dict):
            columns = list(d.keys())
        rows.append(d)
    if not columns and cur.description:
        columns = [desc[0] for desc in cur.description]
    return {
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "truncated": len(rows) >= limit,
    }


def format_report_export(result: dict[str, Any], fmt: str = "csv") -> tuple[str, str]:
    """Return ``(media_type, serialized_text)`` for CSV or JSON export."""
    f = (fmt or "csv").lower().strip()
    if f == "json":
        return "application/json", json.dumps(result["rows"], indent=2, default=str, ensure_ascii=False)
    if f == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=result["columns"])
        writer.writeheader()
        for row in result["rows"]:
            writer.writerow({k: ("" if row.get(k) is None else str(row.get(k))) for k in result["columns"]})
        return "text/csv; charset=utf-8", buf.getvalue()
    raise ValueError(f"Unsupported report export format: {fmt!r}")


def build_saved_report(
    *,
    name: str,
    doctype: str,
    report_type: str = "builder",
    columns: list[str] | None = None,
    filters: dict[str, Any] | None = None,
    sort_field: str | None = None,
    sort_order: str = "asc",
    sql: str | None = None,
) -> dict[str, Any]:
    """Validate and normalize a Saved Report definition (DESK-06)."""
    clean_name = (name or "").strip()
    if not clean_name:
        raise QueryReportError("Saved report name is required.")
    rtype = (report_type or "builder").strip().lower()
    if rtype not in {"builder", "query"}:
        raise QueryReportError(f"Unsupported report_type: {report_type!r}")
    order = (sort_order or "asc").strip().lower()
    if order not in {"asc", "desc"}:
        raise QueryReportError("sort_order must be 'asc' or 'desc'.")
    safe_sql = validate_select_sql(sql) if rtype == "query" else None
    return {
        "name": clean_name,
        "doctype": (doctype or "").strip(),
        "report_type": rtype,
        "columns": list(columns or []),
        "filters": dict(filters or {}),
        "sort_field": (sort_field or "").strip() or None,
        "sort_order": order,
        "sql": safe_sql,
    }
