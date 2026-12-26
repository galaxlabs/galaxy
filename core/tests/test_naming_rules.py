"""Tests for clean 3-mode naming_rule engine and v16 PII mask helper."""

from __future__ import annotations

import uuid

import pytest

from galaxy.model.naming import (
    NamingRuleError,
    SUPPORTED_NAMING_RULES,
    format_naming_series,
    generate_docname,
    mask_display_value,
)


def test_supported_naming_rules_are_exactly_three():
    assert SUPPORTED_NAMING_RULES == ("By fieldname", "Naming Series", "UUID")


def test_uuid_rule_returns_valid_uuid4():
    docname = generate_docname(naming_rule="UUID")
    parsed = uuid.UUID(docname)
    assert parsed.version == 4


def test_by_fieldname_rule():
    docname = generate_docname(
        naming_rule="By fieldname",
        fieldname="phone",
        record={"phone": "  923001234567  "},
    )
    assert docname == "923001234567"

    with pytest.raises(NamingRuleError, match="non-empty"):
        generate_docname(naming_rule="By fieldname", fieldname="phone", record={"phone": "  "})


def test_naming_series_rule():
    assert format_naming_series("BOOK-#####", 1) == "BOOK-00001"
    assert format_naming_series("INV-.####", 42) == "INV-.0042"
    assert generate_docname(naming_rule="Naming Series", series_pattern="DOC-#####", next_number=7) == "DOC-00007"

    with pytest.raises(NamingRuleError, match="Invalid naming series"):
        format_naming_series("NOHASH", 1)


def test_unsupported_rule_rejected():
    with pytest.raises(NamingRuleError, match="Unsupported"):
        generate_docname(naming_rule="By script")


def test_mask_display_value():
    assert mask_display_value("35202-1234567-1") == "•••••••••••67-1"
    assert mask_display_value("1234") == "••••"
    assert mask_display_value(None) == ""
