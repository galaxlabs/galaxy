"""Galaxy dialect adapters (Foundation milestone F3).

A dialect translates Galaxy's logical metadata into vendor-specific SQL
behavior.  ``PostgresDialect`` is the reference; ``MySQLDialect`` is the
second backend.  Both implement the same logical ``GalaxyDialect`` contract
so core services never branch on the vendor name.
"""

from galaxy.db.dialects.base import DefaultExpression, DialectError, GalaxyDialect

__all__ = ["DefaultExpression", "DialectError", "GalaxyDialect"]
