"""Regression tests for v0.22.3 SQL WHERE if_owner pushdown."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from galaxy.document.policy import RoleBasedAuthorizationPolicy


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _FakeConn:
    def __init__(self, perm_rows):
        self._perm_rows = perm_rows

    def execute(self, sql, params=()):
        if '"__User Role"' in sql:
            return _FakeResult([{"role_name": "Sales User"}])
        if '"__DocPerm"' in sql:
            return _FakeResult(self._perm_rows)
        return _FakeResult([])


def test_owner_filter_pushdown_when_all_rules_if_owner():
    bundle = SimpleNamespace(doctype="Invoice")
    ctx = SimpleNamespace(system=False, principal="bilal")

    # All rules have if_owner=True -> must return "bilal" for SQL WHERE owner = %s
    p1 = RoleBasedAuthorizationPolicy(_FakeConn([{"if_owner": True}]))
    assert p1.owner_filter(ctx, "read", bundle) == "bilal"

    # At least one rule allows all records -> must return None
    p2 = RoleBasedAuthorizationPolicy(_FakeConn([{"if_owner": True}, {"if_owner": False}]))
    assert p2.owner_filter(ctx, "read", bundle) is None

    # Administrator bypasses owner filter
    admin_ctx = SimpleNamespace(system=False, principal="Administrator")
    assert p1.owner_filter(admin_ctx, "read", bundle) is None


def test_service_list_uses_owner_filter_in_sql():
    svc = (Path(__file__).resolve().parents[1] / "galaxy" / "document" / "service.py").read_text(encoding="utf-8")
    assert "self.policy.owner_filter(context, \"read\", bundle)" in svc
