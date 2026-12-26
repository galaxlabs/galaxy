"""PostgreSQL dialect adapter (Foundation sections 12-14, F3).

PostgreSQL is the reference database (FD-003).  This adapter implements the
full ``GalaxyDialect`` contract: type mapping, identifier quoting, DDL
compilation from logical operations, normalized introspection, advisory
migration locks, and database/role provisioning.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import text

from galaxy.db.capabilities import CONFORMANT, Capabilities
from galaxy.db.dialects.base import DialectError, GalaxyDialect
from galaxy.db.identifiers import IdentifierRule
from galaxy.db.introspection import (
    ActualSchema,
    normalize_columns,
    normalize_foreign_keys,
    normalize_indexes,
    normalize_unique_constraints,
)

# Physical identifier rule for PostgreSQL (63-char ceiling).
_PG_IDENT = IdentifierRule(__import__("re").compile(r"^[a-z_][a-z0-9_]*$"), 63, "PostgreSQL identifier")

# Logical field type -> PostgreSQL physical type (section 13).  NUMERIC is
# handled specially to honor precision/scale.
_PG_TYPE_MAP: dict[str, str] = {
    "Data": "TEXT",
    "Small Text": "TEXT",
    "Text": "TEXT",
    "Long Text": "TEXT",
    "Markdown": "TEXT",
    "Code": "TEXT",
    "Email": "TEXT",
    "Phone": "TEXT",
    "URL": "TEXT",
    "Color": "TEXT",
    "Int": "INTEGER",
    "BigInt": "BIGINT",
    "Float": "DOUBLE PRECISION",
    "Decimal": "NUMERIC",
    "Currency": "NUMERIC",
    "Percent": "NUMERIC",
    "Rating": "SMALLINT",
    "Duration": "BIGINT",
    "Check": "BOOLEAN",
    "Date": "DATE",
    "Time": "TIME",
    "Datetime": "TIMESTAMPTZ",
    "Select": "TEXT",
    "Multi Select": "TEXT",
    "Link": "TEXT",
    "Dynamic Link": "TEXT",
    "JSON": "JSONB",
    "Attach": "TEXT",
    "Attach Image": "TEXT",
    "Secret": "TEXT",
}

_PG_CAPABILITIES = Capabilities(
    json=True,
    schema_tenants=True,
    advisory_lock=True,
    generated_columns=True,
    partial_index=True,
    full_text=True,
    returning=True,
    transactional_ddl=True,
    support_level=CONFORMANT,
)


def _pg_column_type(logical_type: str, precision: int | None, scale: int | None) -> str | None:
    """Physical PostgreSQL type for a logical field type."""
    base = _PG_TYPE_MAP.get(logical_type)
    if base is None:
        return None
    if base == "NUMERIC":
        if precision and precision > 0:
            return f"NUMERIC({int(precision)},{int(scale or 0)})"
        return "NUMERIC"
    return base


class PostgresDialect(GalaxyDialect):
    """Reference PostgreSQL adapter."""

    def name(self) -> str:
        return "postgresql"

    @property
    def capabilities(self) -> Capabilities:
        return _PG_CAPABILITIES

    # -- identifiers --------------------------------------------------------
    def identifier_rules(self) -> IdentifierRule:
        return _PG_IDENT

    def quote_identifier(self, name: str) -> str:
        if '"' in name:
            raise DialectError(f"invalid identifier {name!r}")
        return f'"{name}"'

    # -- type mapping -------------------------------------------------------
    def map_field_type(self, compiled_field: Any) -> str:
        fieldtype = getattr(compiled_field, "fieldtype", None)
        if fieldtype is None:
            raise DialectError("compiled field missing 'fieldtype'")
        physical = _pg_column_type(
            fieldtype,
            getattr(compiled_field, "precision", None),
            getattr(compiled_field, "scale", None),
        )
        if physical is None:
            raise DialectError(f"no PostgreSQL type for logical type {fieldtype!r}")
        return physical

    # -- value normalization ------------------------------------------------
    def normalize_boolean(self, value: Any) -> Any:
        return bool(value)

    # -- DDL compilation ----------------------------------------------------
    def compile_create_table(self, schema: dict) -> list[str]:
        table = self.normalize_table_identifier(schema["table"])
        col_defs = []
        for col in schema.get("columns", []):
            physical = _pg_column_type(col["logical_type"], col.get("precision"), col.get("scale"))
            if physical is None:
                raise DialectError(f"no PostgreSQL type for {col['logical_type']!r}")
            name = self.quote_identifier(self.normalize_identifier(col["name"]))
            nullable = col.get("nullable", True)
            fragment = f"{name} {physical}"
            if not nullable:
                fragment += " NOT NULL"
            if "default" in col and (col["default"] is not None or nullable):
                fragment += f" DEFAULT {self.compile_default(col['default'])}"
            col_defs.append(fragment)
        body = ",\n    ".join(col_defs)
        return [f"CREATE TABLE IF NOT EXISTS {self.quote_identifier(table)} (\n    {body}\n)"]

    def compile_add_column(self, operation: dict) -> str:
        table = self.quote_identifier(self.normalize_table_identifier(operation["table"]))
        col = operation["column"]
        physical = _pg_column_type(col["logical_type"], col.get("precision"), col.get("scale"))
        if physical is None:
            raise DialectError(f"no PostgreSQL type for {col['logical_type']!r}")
        name = self.quote_identifier(self.normalize_identifier(col["name"]))
        fragment = f"ALTER TABLE {table} ADD COLUMN {name} {physical}"
        nullable = col.get("nullable", True)
        if not nullable:
            fragment += " NOT NULL"
        if "default" in col and (col["default"] is not None or nullable):
            fragment += f" DEFAULT {self.compile_default(col['default'])}"
        return fragment

    def compile_index(self, operation: dict) -> str:
        table = self.normalize_table_identifier(operation["table"])
        name = self.normalize_identifier(operation["name"])
        columns = ", ".join(self.quote_identifier(self.normalize_identifier(c)) for c in operation["columns"])
        unique = "UNIQUE " if operation.get("unique") else ""
        return (
            f"CREATE {unique}INDEX IF NOT EXISTS "
            f"{self.quote_identifier(name)} ON "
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
        if kind == "alter_nullability":
            column = self.quote_identifier(self.normalize_identifier(operation["column_name"]))
            action = "DROP NOT NULL" if operation["nullable"] else "SET NOT NULL"
            return [f"ALTER TABLE {table} ALTER COLUMN {column} {action}"]
        if kind == "alter_type":
            column = self.quote_identifier(self.normalize_identifier(operation["column_name"]))
            physical = _pg_column_type(
                operation["logical_type"],
                operation.get("precision"),
                operation.get("scale"),
            )
            if physical is None:
                raise DialectError(f"no PostgreSQL type for {operation['logical_type']!r}")
            return [f"ALTER TABLE {table} ALTER COLUMN {column} TYPE {physical}"]
        if kind == "drop_column":
            column = self.quote_identifier(self.normalize_identifier(operation["column_name"]))
            return [f"ALTER TABLE {table} DROP COLUMN {column}"]
        if kind == "drop_index":
            name = self.quote_identifier(self.normalize_identifier(operation["name"]))
            return [f"DROP INDEX {name}"]
        raise DialectError(f"unsupported migration operation {kind!r}")

    def types_equivalent(self, expected: str, actual: str) -> bool:
        aliases = {
            "TIMESTAMPTZ": "TIMESTAMP WITH TIME ZONE",
            "INT": "INTEGER",
            "INT4": "INTEGER",
            "INT8": "BIGINT",
            "FLOAT8": "DOUBLE PRECISION",
            "DECIMAL": "NUMERIC",
        }

        def normalize(value: str) -> str:
            return " ".join(value.upper().split())

        expected_normalized = aliases.get(normalize(expected), normalize(expected))
        actual_normalized = aliases.get(normalize(actual), normalize(actual))
        return expected_normalized == actual_normalized

    # -- introspection ------------------------------------------------------
    def inspect_schema(self, connection: Any, table: str) -> dict:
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
        return bool(sa_inspect(connection).has_table(table))

    # -- migration locking --------------------------------------------------
    def acquire_migration_lock(self, connection: Any, key: int) -> bool:
        row = connection.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": key}).fetchone()
        return bool(row[0])

    def release_migration_lock(self, connection: Any, key: int) -> None:
        connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})

    # -- connection ---------------------------------------------------------
    def connection_url(self, site_config: Any) -> str:
        from urllib.parse import quote_plus

        return (
            f"postgresql+psycopg://{quote_plus(site_config.db_user)}:"
            f"{quote_plus(site_config.db_password)}@"
            f"{site_config.db_host}:{site_config.db_port}/"
            f"{site_config.db_name}"
        )

    # -- provisioning -------------------------------------------------------
    def database_exists(self, admin_connection: Any, db_name: str) -> bool:
        self.normalize_identifier(db_name)
        row = admin_connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": db_name},
        ).fetchone()
        return row is not None

    def create_database(self, admin_connection: Any, db_name: str, owner: str | None = None) -> None:
        self.normalize_identifier(db_name)
        if owner:
            self.normalize_identifier(owner)
        quoted_db = self.quote_identifier(db_name)
        if not self.database_exists(admin_connection, db_name):
            if owner:
                statement = (
                    f"CREATE DATABASE {quoted_db} OWNER {self.quote_identifier(owner)}"
                )
            else:
                statement = f"CREATE DATABASE {quoted_db}"
            admin_connection.execute(text(statement))
        if owner:
            admin_connection.execute(text(
                f"ALTER DATABASE {quoted_db} OWNER TO {self.quote_identifier(owner)}"
            ))
        admin_connection.execute(text(
            f"REVOKE CONNECT ON DATABASE {quoted_db} FROM PUBLIC"
        ))

    def create_runtime_role(self, admin_connection: Any, role: str, password: str) -> None:
        self.normalize_identifier(role)
        quoted_role = self.quote_identifier(role)
        escaped = password.replace("'", "''")
        exists = admin_connection.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": role}
        ).fetchone()
        action = "ALTER" if exists else "CREATE"
        admin_connection.execute(text(
            f"{action} ROLE {quoted_role} WITH LOGIN NOSUPERUSER "
            f"NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS "
            f"PASSWORD '{escaped}'"
        ))

    def inspect_runtime_role(self, admin_connection: Any, role: str) -> dict[str, bool]:
        self.normalize_identifier(role)
        row = admin_connection.execute(text(
            "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
            "rolreplication, rolbypassrls FROM pg_roles WHERE rolname = :role"
        ), {"role": role}).mappings().fetchone()
        if row is None:
            raise DialectError(f"runtime role does not exist: {role}")
        return {key: bool(value) for key, value in row.items()}
