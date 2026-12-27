"""Tests for v0.12.0: safe Decimal computed fields, declarative rules, and Portal scope."""

from __future__ import annotations

from decimal import Decimal

import pytest

from galaxy.core.computed import evaluate_computed, validate_field_rules
from galaxy.document.portal import (
    filter_portal_records,
    is_portal_only_user,
    portal_scope_allowed,
)


def test_evaluate_computed_decimal_exact_and_blocks_unsafe_code():
    assert evaluate_computed("0.1 + 0.2", {}) == Decimal("0.3")
    assert evaluate_computed("qty * rate - discount", {"qty": 3, "rate": "19.99", "discount": "5.00"}) == Decimal("54.97")
    assert evaluate_computed("amount / count", {"amount": 100, "count": 0}) == Decimal("0")

    for bad in ("__import__('os').system('id')", "eval('1+1')", "foo.bar", "a[0]", "abs(-1)"):
        with pytest.raises(ValueError):
            evaluate_computed(bad, {"a": [1]})


def test_validate_field_rules():
    rules = [
        {"field": "age", "min": 18, "max": 65},
        {"field": "phone", "pattern": r"03\d{9}"},
        {"field": "name", "min_length": 3},
        {"field": "status", "allowed": ["Draft", "Active"]},
    ]
    assert validate_field_rules(rules, {"age": 25, "phone": "03001234567", "name": "Ali", "status": "Active"}) == []

    errs = validate_field_rules(rules, {"age": 12, "phone": "123", "name": "Al", "status": "Banned"})
    assert {e["field"] for e in errs} == {"age", "phone", "name", "status"}


def test_portal_permission_scoping_default_deny():
    assert is_portal_only_user(["Portal User", "All"]) is True
    assert is_portal_only_user(["Portal User", "System Manager"]) is False
    assert is_portal_only_user(["All"]) is False

    records = [
        {"name": "INV-1", "customer": "ali@example.com"},
        {"name": "INV-2", "customer": "umar@example.com"},
        {"name": "INV-3", "owner": "ali@example.com"},
        {"name": "INV-4"},
    ]
    assert portal_scope_allowed("Guest", records[0]) is False
    assert portal_scope_allowed("ali@example.com", records[0]) is True
    assert portal_scope_allowed("ali@example.com", records[1]) is False
    assert [r["name"] for r in filter_portal_records("ali@example.com", records)] == ["INV-1", "INV-3"]
