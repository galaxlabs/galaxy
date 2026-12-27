"""Tests for v0.14.0 Metadata-Driven Multi-View Factory (List, Report, Kanban, Calendar)."""

from __future__ import annotations

from galaxy.core.views import (
    aggregate_report,
    group_records_for_kanban,
    resolve_doctype_views,
)
from galaxy.model.compiler import compile_doctype


def test_resolve_doctype_views_adapts_to_fields():
    # DocType with Select + Date + Currency -> all 4 views available
    full = compile_doctype(
        {"name": "Task", "storage_mode": "table"},
        fields=[
            {"fieldname": "title", "label": "Title", "fieldtype": "Data", "idx": 1},
            {"fieldname": "status", "label": "Status", "fieldtype": "Select", "options": "Open\nDone", "idx": 2},
            {"fieldname": "due_date", "label": "Due Date", "fieldtype": "Date", "idx": 3},
            {"fieldname": "budget", "label": "Budget", "fieldtype": "Currency", "idx": 4},
        ],
    )
    views = {v.key: v for v in resolve_doctype_views(full)}
    assert views["list"].available is True
    assert views["report"].available is True
    assert views["kanban"].available is True
    assert views["calendar"].available is True
    assert "group_by" in views["report"].actions
    assert "switch_status_field" in views["kanban"].actions

    # Plain DocType without Select/Date -> only List & Report
    plain = compile_doctype(
        {"name": "Tag", "storage_mode": "table"},
        fields=[{"fieldname": "title", "label": "Title", "fieldtype": "Data", "idx": 1}],
    )
    pviews = {v.key: v for v in resolve_doctype_views(plain)}
    assert pviews["list"].available is True
    assert pviews["report"].available is True
    assert pviews["kanban"].available is False
    assert pviews["calendar"].available is False


def test_kanban_grouping_and_decimal_report_aggregation():
    records = [
        {"name": "T1", "status": "Open", "amount": "10.25"},
        {"name": "T2", "status": "Open", "amount": "5.75"},
        {"name": "T3", "status": "Done", "amount": "20.00"},
        {"name": "T4", "status": "", "amount": "1.00"},
    ]
    cols = group_records_for_kanban(records, "status", ["Open", "In Progress", "Done"])
    assert [c["label"] for c in cols] == ["Open", "In Progress", "Done", "Unassigned"]
    assert cols[0]["count"] == 2
    assert cols[1]["count"] == 0
    assert cols[3]["count"] == 1

    agg = {r["group"]: r["value"] for r in aggregate_report(records, group_by="status", value_field="amount", agg="sum")}
    assert agg["Open"] == "16.00"
    assert agg["Done"] == "20.00"
