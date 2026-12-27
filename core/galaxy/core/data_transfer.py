"""Data Import & Export Engine (CSV / JSON) — ported clean-room from legacy galaxy.

Always routes through DocumentService so RBAC, validation, sensitive-field
exclusion, and SHA-256 hash-chained audit logs apply to every row.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from galaxy.document.models import DocumentContext
from galaxy.document.service import DocumentService


def _detect_delimiter(sample: str) -> str:
    return "\t" if "\t" in sample else ","


def parse_import_rows(
    fmt: str,
    content: str | bytes,
    *,
    delimiter: str | None = None,
) -> list[dict[str, Any]]:
    text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
    f = fmt.lower().strip()
    if f == "csv":
        delim = delimiter or _detect_delimiter(text[:2000])
        reader = csv.DictReader(io.StringIO(text), delimiter=delim)
        return [
            {str(k).strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k is not None}
            for row in reader
            if any(v not in (None, "") for v in row.values())
        ]
    if f == "json":
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            parsed = [parsed]
        if not isinstance(parsed, list):
            raise ValueError("JSON import payload must be an object or array of objects.")
        return [dict(item) for item in parsed if isinstance(item, dict)]
    raise ValueError(f"Unsupported import format: {fmt!r}. Use 'csv' or 'json'.")


def import_records(
    service: DocumentService,
    context: DocumentContext,
    doctype: str,
    fmt: str,
    content: str | bytes,
    *,
    field_mapping: dict[str, str] | None = None,
    delimiter: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    rows = parse_import_rows(fmt, content, delimiter=delimiter)
    created: list[str] = []
    errors: list[dict[str, Any]] = []
    preview: list[dict[str, Any]] = []

    for idx, raw_row in enumerate(rows, start=1):
        data = {
            (field_mapping or {}).get(k, k): v
            for k, v in raw_row.items()
            if v not in (None, "")
        }
        if not data:
            continue
        if dry_run:
            preview.append({"row": idx, "data": data})
            continue
        try:
            doc = service.create(context, doctype, data)
            created.append(doc.name or str(doc.id))
        except Exception as exc:
            errors.append({"row": idx, "error": str(exc), "data": data})

    return {
        "doctype": doctype,
        "format": fmt.lower(),
        "dry_run": dry_run,
        "total": len(rows),
        "success_count": len(preview) if dry_run else len(created),
        "error_count": len(errors),
        "created": created,
        "preview": preview[:50] if dry_run else [],
        "errors": errors[:100],
    }


def export_records(
    service: DocumentService,
    context: DocumentContext,
    doctype: str,
    fmt: str = "csv",
    *,
    limit: int = 1000,
) -> tuple[str, str, str]:
    """Return ``(filename, media_type, content_text)``. Strictly omits sensitive fields."""
    bundle = service.meta_service.get_meta(doctype)
    allowed_fields = [
        f.fieldname
        for f in bundle.fields
        if not f.is_layout
        and not f.is_child_table
        and not f.sensitive
        and not getattr(f, "hidden", False)
        and not getattr(f, "report_hide", False)
        and f.fieldtype != "Secret"
    ]
    if "name" not in allowed_fields:
        allowed_fields.insert(0, "name")

    result = service.list(context, doctype, {"limit": max(1, min(limit, 5000)), "sort": "name"})
    rows = [
        {k: ("" if item.data.get(k) is None else str(item.data.get(k))) for k in allowed_fields}
        for item in result.items
    ]
    slug = doctype.lower().replace(" ", "_")
    f = fmt.lower().strip()
    if f == "json":
        return f"{slug}.json", "application/json", json.dumps(rows, indent=2, ensure_ascii=False)
    if f == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=allowed_fields)
        writer.writeheader()
        writer.writerows(rows)
        return f"{slug}.csv", "text/csv; charset=utf-8", buf.getvalue()
    raise ValueError(f"Unsupported export format: {fmt!r}. Use 'csv' or 'json'.")
