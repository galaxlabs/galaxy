"""Metadata-driven Multi-View Factory (List, Report, Kanban, Calendar).

Clean-room pattern inspired by Frappe 16 views/factory.js:
Each view declares its own eligibility rule, options, and actions derived
directly from ``CompiledMetaBundle`` (zero hardcoded DocType names).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from galaxy.model.compiler import CompiledMetaBundle


@dataclass(frozen=True)
class ViewSpec:
    key: str
    label: str
    available: bool
    options: dict[str, Any]
    actions: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "available": self.available,
            "options": self.options,
            "actions": list(self.actions),
        }


def _select_options(field: Any) -> list[str]:
    if not getattr(field, "options", None):
        return []
    return [o.strip() for o in str(field.options).splitlines() if o.strip()]


def resolve_doctype_views(bundle: CompiledMetaBundle) -> list[ViewSpec]:
    """Compute available views + per-view options & actions for a DocType."""
    select_fields = [
        {"fieldname": f.fieldname, "label": f.label or f.fieldname, "options": _select_options(f)}
        for f in bundle.fields
        if f.fieldtype == "Select" and not f.hidden and not f.sensitive
    ]
    date_fields = [
        {"fieldname": f.fieldname, "label": f.label or f.fieldname, "fieldtype": f.fieldtype}
        for f in bundle.fields
        if f.fieldtype in {"Date", "Datetime"} and not f.hidden and not f.sensitive and not f.is_system
    ]
    numeric_fields = [
        {"fieldname": f.fieldname, "label": f.label or f.fieldname, "fieldtype": f.fieldtype}
        for f in bundle.fields
        if f.fieldtype in {"Int", "BigInt", "Float", "Decimal", "Currency", "Percent", "Rating"}
        and not f.hidden and not f.sensitive
    ]
    groupable_fields = [
        {"fieldname": f.fieldname, "label": f.label or f.fieldname}
        for f in bundle.fields
        if f.fieldtype in {"Select", "Link", "Check", "Data"}
        and not f.hidden and not f.sensitive and not f.is_layout
    ]

    return [
        ViewSpec(
            key="list",
            label="List",
            available=True,
            options={"searchable": True, "selectable": True},
            actions=("new_record", "bulk_select", "export_csv", "export_json"),
        ),
        ViewSpec(
            key="report",
            label="Report",
            available=True,
            options={
                "groupable_fields": groupable_fields,
                "numeric_fields": numeric_fields,
                "aggregations": ["count", "sum", "avg"],
            },
            actions=("group_by", "aggregate", "export_csv", "export_json"),
        ),
        ViewSpec(
            key="kanban",
            label="Kanban",
            available=bool(select_fields),
            options={"status_fields": select_fields},
            actions=("switch_status_field", "new_record", "quick_open"),
        ),
        ViewSpec(
            key="calendar",
            label="Calendar",
            available=bool(date_fields),
            options={"date_fields": date_fields},
            actions=("switch_date_field", "new_record"),
        ),
    ]


def group_records_for_kanban(
    records: list[dict[str, Any]],
    fieldname: str,
    options: list[str],
) -> list[dict[str, Any]]:
    """Bucket records into ordered Kanban columns preserving Select option order."""
    buckets: dict[str, list[dict[str, Any]]] = {opt: [] for opt in options}
    unassigned: list[dict[str, Any]] = []
    for rec in records:
        val = rec.get(fieldname)
        key = str(val).strip() if val not in (None, "") else ""
        if key in buckets:
            buckets[key].append(rec)
        elif key:
            buckets.setdefault(key, []).append(rec)
        else:
            unassigned.append(rec)
    columns = [{"label": k, "items": v, "count": len(v)} for k, v in buckets.items()]
    if unassigned:
        columns.append({"label": "Unassigned", "items": unassigned, "count": len(unassigned)})
    return columns


def _to_decimal(val: Any) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        return Decimal(str(val))
    except (InvalidOperation, ValueError):
        return None


def aggregate_report(
    records: list[dict[str, Any]],
    *,
    group_by: str | None = None,
    value_field: str | None = None,
    agg: str = "count",
) -> list[dict[str, Any]]:
    """Decimal-accurate group aggregation for Report View."""
    op = (agg or "count").lower().strip()
    if op not in {"count", "sum", "avg"}:
        op = "count"
    groups: dict[str, list[dict[str, Any]]] = {}
    for rec in records:
        key = str(rec.get(group_by)) if (group_by and rec.get(group_by) not in (None, "")) else ("All" if not group_by else "(Empty)")
        groups.setdefault(key, []).append(rec)

    rows: list[dict[str, Any]] = []
    for key, items in groups.items():
        if op == "count" or not value_field:
            metric: Any = len(items)
        else:
            nums = [n for n in (_to_decimal(r.get(value_field)) for r in items) if n is not None]
            if not nums:
                metric = "0"
            elif op == "sum":
                metric = str(sum(nums, Decimal("0")))
            else:
                metric = str((sum(nums, Decimal("0")) / Decimal(len(nums))).quantize(Decimal("0.01")))
        rows.append({"group": key, "count": len(items), "value": metric})
    return rows


def build_calendar_month(
    records: list[dict[str, Any]],
    date_field: str,
    *,
    year: int,
    month: int,
) -> dict[str, Any]:
    """Group records into a 7-column month grid for Calendar View."""
    import calendar as _cal

    y = max(1970, min(int(year), 2100))
    m = max(1, min(int(month), 12))
    by_day: dict[str, list[dict[str, Any]]] = {}
    for rec in records:
        raw = rec.get(date_field)
        if not raw:
            continue
        day_key = str(raw)[:10]
        by_day.setdefault(day_key, []).append(rec)

    cal = _cal.Calendar(firstweekday=0)
    weeks: list[list[dict[str, Any]]] = []
    for week in cal.monthdatescalendar(y, m):
        cells = []
        for d in week:
            key = d.isoformat()
            cells.append({
                "date": key,
                "day": d.day,
                "in_month": d.month == m,
                "events": by_day.get(key, []),
            })
        weeks.append(cells)

    prev_y, prev_m = (y - 1, 12) if m == 1 else (y, m - 1)
    next_y, next_m = (y + 1, 1) if m == 12 else (y, m + 1)
    return {
        "year": y,
        "month": m,
        "month_name": _cal.month_name[m],
        "prev_year": prev_y,
        "prev_month": prev_m,
        "next_year": next_y,
        "next_month": next_m,
        "weeks": weeks,
        "date_field": date_field,
    }
