"""Tests for v0.23.0 Calendar month-grid view & safe identity migration guard."""

from __future__ import annotations

from pathlib import Path

from galaxy.core.views import build_calendar_month
from galaxy.migration.identity_guard import inspect_identity_column_readiness

ROOT = Path(__file__).resolve().parents[1] / "galaxy"


def test_build_calendar_month_groups_events_and_nav():
    records = [
        {"name": "EV-1", "due_date": "2026-12-15"},
        {"name": "EV-2", "due_date": "2026-12-15T14:00:00Z"},
        {"name": "EV-3", "due_date": "2027-01-02"},
    ]
    grid = build_calendar_month(records, "due_date", year=2026, month=12)
    assert grid["month_name"] == "December"
    assert (grid["prev_year"], grid["prev_month"]) == (2026, 11)
    assert (grid["next_year"], grid["next_month"]) == (2027, 1)
    dec15 = next(c for w in grid["weeks"] for c in w if c["date"] == "2026-12-15")
    assert len(dec15["events"]) == 2


def test_identity_guard_reports_safe_or_blocked():
    class _FakeRes:
        def __init__(self, row):
            self._row = row

        def fetchone(self):
            return self._row

    class _FakeConn:
        def __init__(self, row):
            self._row = row

        def execute(self, sql):
            return _FakeRes(self._row)

    ok = inspect_identity_column_readiness(
        _FakeConn({"null_id": 0, "null_name": 0, "dup_id": 0, "dup_name": 0}),
        "tabLibraryBook",
    )
    assert ok["safe_to_enforce"] is True

    bad = inspect_identity_column_readiness(
        _FakeConn({"null_id": 0, "null_name": 2, "dup_id": 0, "dup_name": 1}),
        "tabOldTable",
    )
    assert bad["safe_to_enforce"] is False


def test_calendar_template_present_and_no_inline_script():
    tpl = (ROOT / "web" / "templates" / "desk" / "records.html").read_text(encoding="utf-8")
    assert "data-calendar-view" in tpl
    assert "<script>" not in tpl
