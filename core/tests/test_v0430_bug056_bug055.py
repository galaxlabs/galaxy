"""Tests for v0.43.0: BUG-056 (Perm Level enforcement) and BUG-055 (Naming Series)."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

from galaxy.document.models import DocumentContext
from galaxy.document.policy import RoleBasedAuthorizationPolicy
from galaxy.document.service import DocumentService
from galaxy.model.naming import format_naming_series


class _FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _PermConn:
    def __init__(self, roles, perm_rows):
        self._roles = roles
        self._perm_rows = perm_rows

    def execute(self, sql, params=None):
        if "__Has Role" in sql or "__User Role" in sql:
            return _FakeCursor([(r,) for r in self._roles])
        if "__DocPerm" in sql:
            if "permission_level" in sql:
                return _FakeCursor([(lvl,) for lvl in self._perm_rows])
            return _FakeCursor([(True, False)])
        return _FakeCursor([])


def test_v0430_bug056_perm_level_filters_readable_and_writable_fields():
    bundle = SimpleNamespace(
        doctype="Salary Slip",
        readable_fields=("employee", "gross_pay", "bank_secret"),
        writable_fields=("employee", "gross_pay", "bank_secret"),
        field_map={
            "employee": SimpleNamespace(permission_level="0"),
            "gross_pay": SimpleNamespace(permission_level="read"),
            "bank_secret": SimpleNamespace(permission_level="1"),
        },
        fields=(),
    )
    ctx = DocumentContext(site="test", fingerprint="fp", principal="sara@example.com")

    # User with only level 0 / read permission cannot read or write level 1 field
    basic_policy = RoleBasedAuthorizationPolicy(_PermConn(["Employee"], ["0"]))
    basic_policy.user_roles = lambda _p: ("Employee",)
    assert basic_policy.readable_fields(ctx, bundle) == ("employee", "gross_pay")
    assert basic_policy.writable_fields(ctx, bundle) == ("employee", "gross_pay")

    # User explicitly granted level 1 CAN read and write level 1 field
    hr_policy = RoleBasedAuthorizationPolicy(_PermConn(["HR Manager"], ["0", "1"]))
    hr_policy.user_roles = lambda _p: ("HR Manager",)
    assert hr_policy.readable_fields(ctx, bundle) == ("employee", "gross_pay", "bank_secret")
    assert hr_policy.writable_fields(ctx, bundle) == ("employee", "gross_pay", "bank_secret")


def test_v0430_bug055_format_naming_series_strips_frappe_dot():
    assert format_naming_series("ZN-.####", 1) == "ZN-0001"
    assert format_naming_series("ZN-.####", 12) == "ZN-0012"
    assert format_naming_series("TRIP-2026-.####", 3) == "TRIP-2026-0003"
    assert format_naming_series("INV-#####", 7) == "INV-00007"


def test_v0430_bug055_next_series_name_increments_from_existing_rows():
    class _SeriesConn:
        def execute(self, query, params=None):
            return _FakeCursor([("ZN-0001",), ("ZN-0004",), ("OTHER-99",)])

    svc = object.__new__(DocumentService)
    svc.conn = _SeriesConn()
    bundle = SimpleNamespace(
        table_name="tabZone",
        doctype_properties={"business_name_pattern": "ZN-.####"},
    )
    assert svc._next_series_name(bundle, datetime(2026, 12, 27, tzinfo=UTC)) == "ZN-0005"

    # Without a pattern, returns None so UUID fallback remains
    empty_bundle = SimpleNamespace(table_name="tabZone", doctype_properties={})
    assert svc._next_series_name(empty_bundle, datetime(2026, 12, 27, tzinfo=UTC)) is None
