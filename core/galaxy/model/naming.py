"""Clean 3-mode naming_rule engine (no legacy scripts or expression eval).

Supported rules (selected from Frappe v16):
- "By fieldname"  — derives document name from a chosen field value
- "Naming Series" — formatted sequence such as `BOOK-00001`
- "UUID"          — random UUIDv4 string (default fallback)
"""

from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any
import uuid

SUPPORTED_NAMING_RULES: tuple[str, ...] = (
    "By fieldname",
    "Naming Series",
    "UUID",
)

_SERIES_RE = re.compile(r"^(?P<prefix>[A-Za-z0-9._-]+?)(?P<digits>#+)$")


class NamingRuleError(ValueError):
    """Raised when a naming rule or series pattern is invalid."""


def format_naming_series(pattern: str, next_number: int) -> str:
    """Format a series pattern like `BOOK-.#####`, `ZN-.####`, or `INV-####` into `ZN-0001`."""
    cleaned = (pattern or "").strip()
    if next_number < 1:
        raise NamingRuleError("next_number must be >= 1")
    match = _SERIES_RE.match(cleaned)
    if not match:
        raise NamingRuleError(
            f"Invalid naming series pattern {pattern!r}; expected e.g. 'BOOK-#####'"
        )
    prefix = match.group("prefix")
    # Frappe convention: strip separator dot immediately before sequence digits (ZN-.#### -> ZN-0001)
    if prefix.endswith("."):
        prefix = prefix[:-1]
    width = len(match.group("digits"))
    return f"{prefix}{next_number:0{width}d}"


def generate_docname(
    *,
    naming_rule: str,
    record: Mapping[str, Any] | None = None,
    fieldname: str = "",
    series_pattern: str = "",
    next_number: int = 1,
) -> str:
    """Generate a document name using one of the 3 clean supported naming rules."""
    if naming_rule == "UUID":
        return str(uuid.uuid4())

    if naming_rule == "By fieldname":
        if not fieldname:
            raise NamingRuleError("By fieldname rule requires fieldname")
        value = (record or {}).get(fieldname)
        if not isinstance(value, str) or not value.strip():
            raise NamingRuleError(f"Field {fieldname!r} must be a non-empty string")
        return value.strip()

    if naming_rule == "Naming Series":
        return format_naming_series(series_pattern, next_number)

    raise NamingRuleError(
        f"Unsupported naming_rule {naming_rule!r}; expected one of {SUPPORTED_NAMING_RULES}"
    )


def mask_display_value(value: Any, visible_tail: int = 4) -> str:
    """Mask PII values (phone, CNIC, account numbers) showing only trailing chars."""
    if value is None:
        return ""
    text = str(value)
    if len(text) <= visible_tail:
        return "•" * len(text)
    return ("•" * (len(text) - visible_tail)) + text[-visible_tail:]
