"""Safe read-only pre-flight check before adding NOT NULL UNIQUE to legacy id/name columns."""

from __future__ import annotations

from typing import Any


def inspect_identity_column_readiness(conn: Any, table_name: str) -> dict[str, Any]:
    """Check a physical table for NULL or duplicate ``id`` / ``name`` values before DDL."""
    if not table_name or not table_name.replace("_", "").isalnum():
        raise ValueError(f"Invalid table identifier: {table_name!r}")
    query = (
        f'SELECT '
        f'COUNT(*) FILTER (WHERE "id" IS NULL) AS null_id, '
        f'COUNT(*) FILTER (WHERE "name" IS NULL) AS null_name, '
        f'(SELECT COUNT(*) FROM (SELECT "id" FROM "{table_name}" WHERE "id" IS NOT NULL GROUP BY "id" HAVING COUNT(*) > 1) t1) AS dup_id, '
        f'(SELECT COUNT(*) FROM (SELECT "name" FROM "{table_name}" WHERE "name" IS NOT NULL GROUP BY "name" HAVING COUNT(*) > 1) t2) AS dup_name '
        f'FROM "{table_name}"'
    )
    if hasattr(conn, "dialect"):
        from sqlalchemy import text

        row = conn.execute(text(query)).mappings().fetchone()
    else:
        row = conn.execute(query).fetchone()
    null_id = int(row["null_id"] if isinstance(row, dict) or hasattr(row, "keys") else row[0])
    null_name = int(row["null_name"] if isinstance(row, dict) or hasattr(row, "keys") else row[1])
    dup_id = int(row["dup_id"] if isinstance(row, dict) or hasattr(row, "keys") else row[2])
    dup_name = int(row["dup_name"] if isinstance(row, dict) or hasattr(row, "keys") else row[3])
    safe = (null_id == 0 and null_name == 0 and dup_id == 0 and dup_name == 0)
    return {
        "table": table_name,
        "null_id": null_id,
        "null_name": null_name,
        "dup_id": dup_id,
        "dup_name": dup_name,
        "safe_to_enforce": safe,
    }
