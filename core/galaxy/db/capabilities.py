"""Database capability reporting (Foundation sections 14, F3).

Each dialect reports what the underlying database can actually do.  Feature
code asks ``dialect.supports("partial_index")`` instead of branching on the
database vendor name.  A database is not "supported" merely because a
connection succeeds; capability and support level are explicit.
"""

from __future__ import annotations

from dataclasses import dataclass

# Support maturity for a dialect/database pairing (section 14).
EXPERIMENTAL = "experimental"
SUPPORTED = "supported"
CONFORMANT = "conformant"

SUPPORT_LEVELS = frozenset({EXPERIMENTAL, SUPPORTED, CONFORMANT})

# Canonical capability names (doc 08 / doc 31 section 14).  The public
# feature key drops the ``supports_`` prefix used in the spec text.
CAPABILITY_NAMES = frozenset(
    {
        "json",
        "schema_tenants",
        "advisory_lock",
        "generated_columns",
        "partial_index",
        "full_text",
        "returning",
        "transactional_ddl",
    }
)


class UnknownCapabilityError(ValueError):
    """Raised when code asks about a capability that is not defined."""


@dataclass(frozen=True)
class Capabilities:
    """Immutable capability report for one dialect/database pairing."""

    json: bool = False
    schema_tenants: bool = False
    advisory_lock: bool = False
    generated_columns: bool = False
    partial_index: bool = False
    full_text: bool = False
    returning: bool = False
    transactional_ddl: bool = False
    support_level: str = EXPERIMENTAL

    def __post_init__(self) -> None:
        if self.support_level not in SUPPORT_LEVELS:
            raise ValueError(
                f"invalid support_level {self.support_level!r}; expected one "
                f"of {sorted(SUPPORT_LEVELS)}"
            )

    def supports(self, feature: str) -> bool:
        """Return True if the database supports the named feature."""
        if feature not in CAPABILITY_NAMES:
            raise UnknownCapabilityError(
                f"unknown capability {feature!r}; expected one of "
                f"{sorted(CAPABILITY_NAMES)}"
            )
        return bool(getattr(self, feature))

    def to_dict(self) -> dict:
        out = {name: bool(getattr(self, name)) for name in CAPABILITY_NAMES}
        out["support_level"] = self.support_level
        return out
