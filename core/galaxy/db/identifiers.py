"""Identifier policy (Foundation section 2.8, F3).

Logical and internal names are validated here *before* they are translated
into physical database identifiers.  SQL identifiers are never assembled
from request strings; they come from validated compiled metadata only.

The policy validates; the dialect quotes.  Quoting is vendor specific
(``"`` for PostgreSQL, backtick for MariaDB/MySQL) and lives in the
dialect adapters, not here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# PostgreSQL truncates identifiers beyond 63 characters silently, so 63 is
# the safe physical ceiling.
MAX_PHYSICAL_LENGTH = 63


class InvalidIdentifierError(ValueError):
    """Raised when a name violates its identifier category rules."""


@dataclass(frozen=True)
class IdentifierRule:
    """Validation rule for one identifier category."""

    pattern: re.Pattern
    max_length: int = MAX_PHYSICAL_LENGTH
    description: str = ""

    def matches(self, name: str) -> bool:
        if not name or len(name) > self.max_length:
            return False
        return self.pattern.match(name) is not None


# Physical identifiers: lowercase, start with a letter or underscore.  Used
# for database, schema, role, table, index and constraint names.
_PHYSICAL = re.compile(r"^[a-z_][a-z0-9_]*$")

# Logical Python-style identifiers: fieldnames and internal keys.
_LOGICAL = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# DocType names may contain spaces and capitals (e.g. "Module Def").
_DOCTYPE_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_ ]*$")

# Site names are host-like labels (e.g. "default.local").
_SITE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")

IDENTIFIER_CATEGORIES = frozenset(
    {
        "site",
        "database",
        "schema",
        "role",
        "app",
        "module",
        "doctype_key",
        "fieldname",
        "table",
        "index",
        "constraint",
    }
)

_DEFAULT_RULES: dict[str, IdentifierRule] = {
    "site": IdentifierRule(_SITE, 128, "host-like site name"),
    "database": IdentifierRule(_PHYSICAL, MAX_PHYSICAL_LENGTH, "database name"),
    "schema": IdentifierRule(_PHYSICAL, MAX_PHYSICAL_LENGTH, "schema name"),
    "role": IdentifierRule(_PHYSICAL, MAX_PHYSICAL_LENGTH, "role name"),
    "app": IdentifierRule(_PHYSICAL, MAX_PHYSICAL_LENGTH, "app name"),
    "module": IdentifierRule(_PHYSICAL, MAX_PHYSICAL_LENGTH, "module key"),
    "doctype_key": IdentifierRule(
        _DOCTYPE_KEY, 140, "DocType name / internal key"
    ),
    "fieldname": IdentifierRule(_LOGICAL, MAX_PHYSICAL_LENGTH, "fieldname"),
    "table": IdentifierRule(_PHYSICAL, MAX_PHYSICAL_LENGTH, "table name"),
    "index": IdentifierRule(_PHYSICAL, MAX_PHYSICAL_LENGTH, "index name"),
    "constraint": IdentifierRule(
        _PHYSICAL, MAX_PHYSICAL_LENGTH, "constraint name"
    ),
}


class IdentifierPolicy:
    """Validates names against per-category identifier rules."""

    def __init__(self, rules: dict[str, IdentifierRule] | None = None) -> None:
        self._rules = dict(rules or _DEFAULT_RULES)

    def rule(self, category: str) -> IdentifierRule:
        try:
            return self._rules[category]
        except KeyError:
            raise InvalidIdentifierError(
                f"unknown identifier category {category!r}; expected one of "
                f"{sorted(self._rules)}"
            ) from None

    def is_valid(self, name: str, category: str) -> bool:
        if not isinstance(name, str):
            return False
        return self.rule(category).matches(name)

    def validate(self, name: str, category: str) -> str:
        """Return ``name`` if valid for ``category``, else raise."""
        rule = self.rule(category)
        if not isinstance(name, str) or not rule.matches(name):
            raise InvalidIdentifierError(
                f"invalid {category} identifier {name!r} ({rule.description});"
                f" max length {rule.max_length}"
            )
        return name


_default_policy = IdentifierPolicy()


def default_policy() -> IdentifierPolicy:
    """Shared IdentifierPolicy with the standard category rules."""
    return _default_policy
