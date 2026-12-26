"""GalaxyDialect contract (Foundation section 12, F3).

A dialect is the only component that knows vendor-specific SQL.  Core
services call the dialect contract; they never contain ``if db_type == ...``
branches.  Logical field types and logical migration operations go in,
vendor SQL comes out.
"""

from __future__ import annotations

import abc
import math
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from galaxy.db.capabilities import Capabilities
from galaxy.db.identifiers import IdentifierPolicy, IdentifierRule, default_policy


class DialectError(ValueError):
    """Raised for dialect-level failures (unsupported feature, bad input)."""


class DefaultExpression(Enum):
    """The complete set of SQL expressions permitted as column defaults."""

    CURRENT_DATE = "CURRENT_DATE"
    CURRENT_TIME = "CURRENT_TIME"
    CURRENT_TIMESTAMP = "CURRENT_TIMESTAMP"


class GalaxyDialect(abc.ABC):
    """Logical contract implemented by every database adapter."""

    # -- identity -----------------------------------------------------------
    @abc.abstractmethod
    def name(self) -> str:
        """Stable dialect name, e.g. ``postgresql`` or ``mysql``."""

    @property
    @abc.abstractmethod
    def capabilities(self) -> Capabilities:
        """Capability report for this dialect/database pairing."""

    def supports(self, feature: str) -> bool:
        return self.capabilities.supports(feature)

    # -- identifiers --------------------------------------------------------
    def identifier_policy(self) -> IdentifierPolicy:
        return default_policy()

    @abc.abstractmethod
    def identifier_rules(self) -> IdentifierRule:
        """Physical identifier rule used by this dialect."""

    @abc.abstractmethod
    def quote_identifier(self, name: str) -> str:
        """Quote a validated identifier for this vendor."""

    def normalize_identifier(self, name: str) -> str:
        """Validate and return a physical identifier for this dialect."""
        rule = self.identifier_rules()
        sanitized = name.replace(" ", "_").lower()
        if not rule.matches(sanitized):
            raise DialectError(f"invalid identifier {name!r} for dialect {self.name()}")
        return sanitized

    def normalize_table_identifier(self, name: str) -> str:
        """Validate metadata-owned table names, including ``tabFoo`` names."""
        rule = self.identifier_rules()
        if (
            not isinstance(name, str)
            or not name
            or len(name) > rule.max_length
            or (not name[0].isalpha() and name[0] != "_")
            or any(not (char.isalnum() or char in "_ ") for char in name)
        ):
            raise DialectError(f"invalid table identifier {name!r} for dialect {self.name()}")
        return name

    # -- type mapping -------------------------------------------------------
    @abc.abstractmethod
    def map_field_type(self, compiled_field: Any) -> str:
        """Map a logical CompiledField to the vendor physical SQL type."""

    # -- value normalization ------------------------------------------------
    def normalize_default(self, value: Any) -> Any:
        return value

    def compile_default(self, value: Any) -> str:
        """Render a literal or an explicitly approved default expression."""
        if isinstance(value, DefaultExpression):
            return value.value
        if value is None:
            return "NULL"
        if isinstance(value, bool):
            return self.default_boolean_literal(value)
        if isinstance(value, int):
            return str(value)
        if isinstance(value, Decimal):
            if not value.is_finite():
                raise DialectError("default numeric literal must be finite")
            return str(value)
        if isinstance(value, float):
            if not math.isfinite(value):
                raise DialectError("default numeric literal must be finite")
            return str(value)
        if isinstance(value, datetime):
            return self._quote_default_string(value.isoformat(sep=" "))
        if isinstance(value, date):
            return self._quote_default_string(value.isoformat())
        if isinstance(value, str):
            return self._quote_default_string(value)
        raise DialectError(f"unsupported default literal type {type(value).__name__!r}")

    def default_boolean_literal(self, value: bool) -> str:
        return "TRUE" if value else "FALSE"

    @staticmethod
    def _quote_default_string(value: str) -> str:
        if "\x00" in value or ";" in value or "--" in value or "/*" in value or "*/" in value:
            raise DialectError("default string contains a forbidden SQL control token")
        return "'" + value.replace("'", "''") + "'"

    def normalize_datetime(self, value: Any) -> Any:
        return value

    def normalize_json(self, value: Any) -> Any:
        return value

    def normalize_boolean(self, value: Any) -> Any:
        return bool(value)

    # -- query composition --------------------------------------------------
    def apply_pagination(self, query: Any, limit: int | None, offset: int | None) -> Any:
        if limit is not None:
            query = query.limit(limit)
        if offset:
            query = query.offset(offset)
        return query

    # -- DDL compilation (logical operation -> vendor SQL) ------------------
    @abc.abstractmethod
    def compile_create_table(self, schema: dict) -> list[str]:
        """Compile a logical table schema into CREATE TABLE statements."""

    @abc.abstractmethod
    def compile_add_column(self, operation: dict) -> str:
        """Compile a logical ``add_column`` operation into ALTER SQL."""

    @abc.abstractmethod
    def compile_index(self, operation: dict) -> str:
        """Compile a logical index operation into CREATE INDEX SQL."""

    @abc.abstractmethod
    def compile_constraint(self, operation: dict) -> str:
        """Compile a logical constraint operation into ALTER SQL."""

    @abc.abstractmethod
    def compile_migration_operation(self, operation: dict) -> list[str]:
        """Compile one logical migration operation into vendor SQL."""

    @abc.abstractmethod
    def types_equivalent(self, expected: str, actual: str) -> bool:
        """Compare a compiled vendor type with an introspected vendor type."""

    # -- introspection ------------------------------------------------------
    @abc.abstractmethod
    def inspect_schema(self, connection: Any, table: str) -> dict:
        """Return the normalized ActualSchema for one table."""

    @abc.abstractmethod
    def table_exists(self, connection: Any, table: str) -> bool:
        """Return whether a metadata-owned table exists."""

    # -- migration locking --------------------------------------------------
    @abc.abstractmethod
    def acquire_migration_lock(self, connection: Any, key: int) -> bool:
        """Try to acquire the migration lock.  Returns True if held."""

    @abc.abstractmethod
    def release_migration_lock(self, connection: Any, key: int) -> None:
        """Release the migration lock."""

    # -- connection ---------------------------------------------------------
    @abc.abstractmethod
    def connection_url(self, site_config: Any) -> str:
        """SQLAlchemy connection URL for a site configuration."""

    # -- provisioning -------------------------------------------------------
    @abc.abstractmethod
    def database_exists(self, admin_connection: Any, db_name: str) -> bool:
        """True if the database exists (admin/maintenance connection)."""

    @abc.abstractmethod
    def create_database(self, admin_connection: Any, db_name: str, owner: str | None = None) -> None:
        """Create a site database, optionally owned by a runtime role."""

    @abc.abstractmethod
    def create_runtime_role(self, admin_connection: Any, role: str, password: str) -> None:
        """Create a constrained (non-superuser) runtime role."""
