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
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|VACUUM|REINDEX|SET|DO|CALL|EXECUTE|INTO|LOCK|LISTEN|NOTIFY|LOAD|DISCARD|RESET|CHECKPOINT|CLUSTER|ANALYZE|EXPLAIN|PREPARE|DEALLOCATE)\b",
    re.IGNORECASE,
)
_FORBIDDEN_FOR_LOCK_RE = re.compile(
    r"\bFOR\s+(UPDATE|NO\s+KEY\s+UPDATE|SHARE|KEY\s+SHARE)\b",
    re.IGNORECASE,
)
_FORBIDDEN_FUNCTIONS_RE = re.compile(
    r"\b(lo_create|lo_import|lo_export|lo_unlink|lo_put|lo_get|lo_from_bytea|"
    r"pg_terminate_backend|pg_cancel_backend|pg_reload_conf|pg_rotate_logfile|"
    r"pg_read_file|pg_read_binary_file|pg_ls_dir|pg_stat_file|pg_sleep|"
    r"set_config|dblink\w*|query_to_xml\w*|copy_\w*|nextval|setval)\s*\(",
    re.IGNORECASE,
)
_FORBIDDEN_IDENTIFIERS_RE = re.compile(
    r"\b(password_hash|token_hash|api_secret|totp_secret|secret_hash|"
    r"__User|__Session|__API\s+Token|__API\s+Key|"
    r"pg_shadow|pg_authid|pg_roles|pg_catalog|information_schema)\b",
    re.IGNORECASE,
)


class QueryReportError(ValueError):
    """Raised when a report query violates read-only safety rules."""


def validate_select_sql(sql_text: str) -> str:
    """Validate that ``sql_text`` is a single safe read-only SELECT/WITH statement."""
    cleaned = (sql_text or "").strip()
    if not cleaned:
        raise QueryReportError("Report SQL cannot be empty.")
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if ";" in cleaned:
        raise QueryReportError("Multiple SQL statements are not allowed.")
    # Reject SQL comments outright to prevent nested-comment smuggling (BUG-042)
    if "/*" in cleaned or "*/" in cleaned or "--" in cleaned:
        raise QueryReportError("SQL comments are not allowed in Query Reports.")
    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        raise QueryReportError("Only SELECT or WITH queries are permitted in Query Reports.")
    if _FORBIDDEN_RE.search(cleaned) or _FORBIDDEN_FOR_LOCK_RE.search(cleaned):
        raise QueryReportError("Report SQL contains a forbidden mutating or DDL keyword.")
    if _FORBIDDEN_FUNCTIONS_RE.search(cleaned):
        raise QueryReportError("Report SQL calls a forbidden system or side-effecting function.")
    unquoted = cleaned.replace('"', "")
    if _FORBIDDEN_IDENTIFIERS_RE.search(unquoted):
        raise QueryReportError("Report SQL references a protected system table or credential column.")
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
    if hasattr(conn, "transaction"):
        with conn.transaction():
            try:
                conn.execute("SET LOCAL TRANSACTION READ ONLY")
                conn.execute("SET LOCAL statement_timeout = '5000ms'")
            except Exception:
                pass
            cur = conn.execute(wrapped, params or ())
            rows_raw = cur.fetchall()
    else:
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
