"""MariaDB/MySQL dialect adapter (Foundation sections 12-14, F3).

The second SQL backend (FD-004).  Implements the same logical
``GalaxyDialect`` contract as PostgreSQL; vendor differences (backtick
quoting, TINYINT booleans, DATETIME, GET_LOCK, non-transactional DDL) are
contained here so core services never branch on the vendor.

The live driver (``pymysql``) is only required when actually connecting;
importing this module and exercising type mapping / DDL compilation does
not need it.
"""

from __future__ import annotations

import re
from typing import Any

from galaxy.db.capabilities import SUPPORTED, Capabilities
from galaxy.db.dialects.base import DialectError, GalaxyDialect
from galaxy.db.identifiers import IdentifierRule

# MySQL identifiers allow up to 64 characters.
_MYSQL_IDENT = IdentifierRule(re.compile(r"^[a-z_][a-z0-9_]*$"), 64, "MySQL identifier")

_MYSQL_TYPE_MAP: dict[str, str] = {
    "Data": "VARCHAR(140)",
    "Small Text": "VARCHAR(512)",
    "Text": "TEXT",
    "Long Text": "LONGTEXT",
    "Markdown": "LONGTEXT",
    "Code": "LONGTEXT",
    "Email": "VARCHAR(140)",
    "Phone": "VARCHAR(140)",
    "URL": "VARCHAR(255)",
    "Color": "VARCHAR(140)",
    "Int": "INT",
    "BigInt": "BIGINT",
    "Float": "DOUBLE",
    "Decimal": "DECIMAL",
    "Currency": "DECIMAL",
    "Percent": "DECIMAL",
    "Rating": "SMALLINT",
    "Duration": "BIGINT",
    "Check": "TINYINT(1)",
    "Date": "DATE",
    "Time": "TIME",
    "Datetime": "DATETIME(6)",
    "Select": "VARCHAR(140)",
    "Multi Select": "TEXT",
    "Link": "VARCHAR(140)",
    "Dynamic Link": "VARCHAR(140)",
    "JSON": "JSON",
    "Attach": "VARCHAR(512)",
    "Attach Image": "VARCHAR(512)",
    "Secret": "VARCHAR(512)",
}

_MYSQL_CAPABILITIES = Capabilities(
    json=True,
    schema_tenants=False,
    advisory_lock=True,
    generated_columns=True,
    partial_index=False,
    full_text=True,
    returning=False,
    transactional_ddl=False,
    support_level=SUPPORTED,
)


def _mysql_column_type(logical_type: str, precision: int | None, scale: int | None) -> str | None:
    base = _MYSQL_TYPE_MAP.get(logical_type)
    if base is None:
        return None
    if base == "DECIMAL":
        if precision and precision > 0:
            return f"DECIMAL({int(precision)},{int(scale or 0)})"
        return "DECIMAL(18,6)"
    return base


class MySQLDialect(GalaxyDialect):
    """MariaDB adapter. Oracle MySQL compatibility is not claimed."""

    def name(self) -> str:
        return "mariadb"

    @property
    def capabilities(self) -> Capabilities:
        return _MYSQL_CAPABILITIES

    # -- identifiers --------------------------------------------------------
    def identifier_rules(self) -> IdentifierRule:
        return _MYSQL_IDENT

    def quote_identifier(self, name: str) -> str:
        if "`" in name:
            raise DialectError(f"invalid identifier {name!r}")
        return f"`{name}`"

    # -- type mapping -------------------------------------------------------
    def map_field_type(self, compiled_field: Any) -> str:
        fieldtype = getattr(compiled_field, "fieldtype", None)
        if fieldtype is None:
            raise DialectError("compiled field missing 'fieldtype'")
        physical = _mysql_column_type(
            fieldtype,
            getattr(compiled_field, "precision", None),
            getattr(compiled_field, "scale", None),
        )
        if physical is None:
            raise DialectError(f"no MySQL type for logical type {fieldtype!r}")
        return physical

    # -- value normalization ------------------------------------------------
    def normalize_boolean(self, value: Any) -> int:
        return 1 if value else 0

    def default_boolean_literal(self, value: bool) -> str:
        return "1" if value else "0"

    # -- DDL compilation ----------------------------------------------------
    def compile_create_table(self, schema: dict) -> list[str]:
        table = self.normalize_table_identifier(schema["table"])
        col_defs = []
        for col in schema.get("columns", []):
            physical = _mysql_column_type(col["logical_type"], col.get("precision"), col.get("scale"))
            if physical is None:
                raise DialectError(f"no MySQL type for {col['logical_type']!r}")
            name = self.quote_identifier(self.normalize_identifier(col["name"]))
            fragment = f"{name} {physical}"
            is_nullable = col.get("nullable", True)
            if not is_nullable:
                fragment += " NOT NULL"
            if "default" in col and (col["default"] is not None or is_nullable):
                fragment += f" DEFAULT {self.compile_default(col['default'])}"
            col_defs.append(fragment)
        body = ",\n    ".join(col_defs)
        return [f"CREATE TABLE IF NOT EXISTS {self.quote_identifier(table)} (\n    {body}\n)"]

    def compile_add_column(self, operation: dict) -> str:
        table = self.quote_identifier(self.normalize_table_identifier(operation["table"]))
        col = operation["column"]
        physical = _mysql_column_type(col["logical_type"], col.get("precision"), col.get("scale"))
        if physical is None:
            raise DialectError(f"no MySQL type for {col['logical_type']!r}")
        name = self.quote_identifier(self.normalize_identifier(col["name"]))
        fragment = f"ALTER TABLE {table} ADD COLUMN {name} {physical}"
        if not col.get("nullable", True):
            fragment += " NOT NULL"
        if "default" in col:
            fragment += f" DEFAULT {self.compile_default(col['default'])}"
        return fragment

    def compile_index(self, operation: dict) -> str:
        table = self.normalize_table_identifier(operation["table"])
        name = self.normalize_identifier(operation["name"])
        columns = ", ".join(self.quote_identifier(self.normalize_identifier(c)) for c in operation["columns"])
        unique = "UNIQUE " if operation.get("unique") else ""
        return (
            f"CREATE {unique}INDEX {self.quote_identifier(name)} ON "
            f"{self.quote_identifier(table)} ({columns})"
        )

    def compile_constraint(self, operation: dict) -> str:
        table = self.quote_identifier(self.normalize_table_identifier(operation["table"]))
        kind = operation.get("kind")
        name = self.quote_identifier(self.normalize_identifier(operation["name"]))
        if kind == "unique":
            columns = ", ".join(
                self.quote_identifier(self.normalize_identifier(c)) for c in operation["columns"]
            )
            return f"ALTER TABLE {table} ADD CONSTRAINT {name} UNIQUE ({columns})"
        if kind == "foreign_key":
            columns = ", ".join(
                self.quote_identifier(self.normalize_identifier(c)) for c in operation["columns"]
            )
            ref_table = self.quote_identifier(self.normalize_identifier(operation["referred_table"]))
            ref_cols = ", ".join(
                self.quote_identifier(self.normalize_identifier(c)) for c in operation["referred_columns"]
            )
            return (
                f"ALTER TABLE {table} ADD CONSTRAINT {name} FOREIGN KEY "
                f"({columns}) REFERENCES {ref_table} ({ref_cols})"
            )
        raise DialectError(f"unsupported constraint kind {kind!r}")

    def compile_migration_operation(self, operation: dict) -> list[str]:
        kind = operation["kind"]
        if kind == "create_table":
            return self.compile_create_table(operation)
        if kind == "add_column":
            return [self.compile_add_column(operation)]
        if kind == "create_index":
            return [self.compile_index(operation)]

        table = self.quote_identifier(self.normalize_table_identifier(operation["table"]))
        if kind in {"alter_nullability", "alter_type"}:
            column = operation["column"]
            physical = _mysql_column_type(
                column["logical_type"], column.get("precision"), column.get("scale")
            )
            if physical is None:
                raise DialectError(f"no MySQL type for {column['logical_type']!r}")
            name = self.quote_identifier(self.normalize_identifier(column["name"]))
            nullable = "NULL" if column.get("nullable", True) else "NOT NULL"
            return [f"ALTER TABLE {table} MODIFY COLUMN {name} {physical} {nullable}"]
        if kind == "drop_column":
            column = self.quote_identifier(self.normalize_identifier(operation["column_name"]))
            return [f"ALTER TABLE {table} DROP COLUMN {column}"]
        if kind == "drop_index":
            name = self.quote_identifier(self.normalize_identifier(operation["name"]))
            return [f"DROP INDEX {name} ON {table}"]
        raise DialectError(f"unsupported migration operation {kind!r}")

    def types_equivalent(self, expected: str, actual: str) -> bool:
        aliases = {"INT": "INTEGER", "DECIMAL": "NUMERIC"}

        def normalize(value: str) -> str:
            return " ".join(value.upper().split())

        expected_normalized = aliases.get(normalize(expected), normalize(expected))
        actual_normalized = aliases.get(normalize(actual), normalize(actual))
        return expected_normalized == actual_normalized

    # -- introspection ------------------------------------------------------
    def inspect_schema(self, connection: Any, table: str) -> dict:
        from sqlalchemy import inspect as sa_inspect

        from galaxy.db.introspection import (
            ActualSchema,
            normalize_columns,
            normalize_foreign_keys,
            normalize_indexes,
            normalize_unique_constraints,
        )

        inspector = sa_inspect(connection)
        if not inspector.has_table(table):
            raise DialectError(f"table {table!r} does not exist")
        schema = ActualSchema(
            table=table,
            columns=normalize_columns(inspector.get_columns(table)),
            indexes=normalize_indexes(inspector.get_indexes(table)),
            unique_constraints=normalize_unique_constraints(inspector.get_unique_constraints(table)),
            foreign_keys=normalize_foreign_keys(inspector.get_foreign_keys(table)),
        )
        return {
            "table": schema.table,
            "columns": schema.column_names(),
            "signature": schema.signature(),
            "schema": schema,
        }

    def table_exists(self, connection: Any, table: str) -> bool:
        from sqlalchemy import inspect as sa_inspect

        return bool(sa_inspect(connection).has_table(table))

    # -- migration locking (GET_LOCK) ---------------------------------------
    def _lock_name(self, key: int) -> str:
        return f"galaxy_migration_{int(key)}"

    def acquire_migration_lock(self, connection: Any, key: int) -> bool:
        from sqlalchemy import text

        row = connection.execute(text("SELECT GET_LOCK(:name, 0)"), {"name": self._lock_name(key)}).fetchone()
        return bool(row[0] == 1)

    def release_migration_lock(self, connection: Any, key: int) -> None:
        from sqlalchemy import text

        connection.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": self._lock_name(key)})

    # -- connection ---------------------------------------------------------
    def connection_url(self, site_config: Any) -> str:
        from urllib.parse import quote_plus

        return (
            f"mysql+pymysql://{quote_plus(site_config.db_user)}:"
            f"{quote_plus(site_config.db_password)}@"
            f"{site_config.db_host}:{site_config.db_port}/"
            f"{site_config.db_name}"
        )

    # -- provisioning -------------------------------------------------------
    def database_exists(self, admin_connection: Any, db_name: str) -> bool:
        from sqlalchemy import text

        self.normalize_identifier(db_name)
        row = admin_connection.execute(
            text("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = :name"),
            {"name": db_name},
        ).fetchone()
        return row is not None

    def create_database(self, admin_connection: Any, db_name: str, owner: str | None = None) -> None:
        from sqlalchemy import text

        self.normalize_identifier(db_name)
        if self.database_exists(admin_connection, db_name):
            return
        # MySQL has no per-database OWNER clause; ownership is expressed via
        # GRANTs to the runtime role after creation.
        admin_connection.execute(text(f"CREATE DATABASE {self.quote_identifier(db_name)}"))

    def create_runtime_role(self, admin_connection: Any, role: str, password: str) -> None:
        from sqlalchemy import text

        self.normalize_identifier(role)
        escaped = password.replace("'", "''")
        admin_connection.execute(text(f"CREATE USER IF NOT EXISTS '{role}'@'%' IDENTIFIED BY '{escaped}'"))
