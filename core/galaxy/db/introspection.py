"""Normalized schema introspection (Foundation section 19, F3).

SQLAlchemy Inspector output is vendor specific.  The migration engine must
compare *logical* schemas, so inspector dictionaries are normalized into a
Galaxy ``ActualSchema`` first.  ``ActualSchema.signature`` is the stable
drift-detection hash and intentionally covers more than columns
(section 2.19): types, nullability, defaults, indexes, unique constraints
and foreign keys.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass


@dataclass(frozen=True)
class ColumnSchema:
    """One normalized physical column."""

    name: str
    type: str
    nullable: bool
    default: str | None


@dataclass(frozen=True)
class IndexSchema:
    """One normalized index or unique constraint."""

    name: str
    columns: tuple[str, ...]
    unique: bool


@dataclass(frozen=True)
class ForeignKeySchema:
    """One normalized foreign key."""

    name: str | None
    columns: tuple[str, ...]
    referred_table: str
    referred_columns: tuple[str, ...]


@dataclass(frozen=True)
class ActualSchema:
    """Normalized physical schema for one table."""

    table: str
    columns: tuple[ColumnSchema, ...] = ()
    indexes: tuple[IndexSchema, ...] = ()
    unique_constraints: tuple[IndexSchema, ...] = ()
    foreign_keys: tuple[ForeignKeySchema, ...] = ()

    def column_map(self) -> dict[str, ColumnSchema]:
        return {c.name: c for c in self.columns}

    def column_names(self) -> list[str]:
        return [c.name for c in self.columns]

    def signature(self) -> str:
        """Stable hash covering columns, indexes and constraints."""
        payload = {
            "table": self.table,
            "columns": [
                {
                    "name": c.name,
                    "type": c.type,
                    "nullable": c.nullable,
                    "default": c.default or "",
                }
                for c in sorted(self.columns, key=lambda c: c.name)
            ],
            "indexes": [
                {"name": i.name, "columns": list(i.columns), "unique": i.unique}
                for i in sorted(self.indexes, key=lambda i: i.name)
            ],
            "unique_constraints": [
                {"name": u.name, "columns": list(u.columns)}
                for u in sorted(self.unique_constraints, key=lambda u: u.name)
            ],
            "foreign_keys": [
                {
                    "columns": list(fk.columns),
                    "referred_table": fk.referred_table,
                    "referred_columns": list(fk.referred_columns),
                }
                for fk in sorted(self.foreign_keys, key=lambda f: (f.columns, f.referred_table))
            ],
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def normalize_columns(raw_columns: list[dict]) -> tuple[ColumnSchema, ...]:
    """Normalize SQLAlchemy Inspector ``get_columns`` rows."""
    out = []
    for col in raw_columns:
        col_type = col.get("type")
        normalized_type = str(col_type).upper() if col_type is not None else ""
        if normalized_type == "TIMESTAMP" and bool(getattr(col_type, "timezone", False)):
            normalized_type = "TIMESTAMP WITH TIME ZONE"
        out.append(
            ColumnSchema(
                name=col["name"],
                type=normalized_type,
                nullable=bool(col.get("nullable", True)),
                default=col.get("default"),
            )
        )
    return tuple(out)


def normalize_indexes(raw_indexes: list[dict]) -> tuple[IndexSchema, ...]:
    """Normalize SQLAlchemy Inspector ``get_indexes`` rows."""
    out = []
    for idx in raw_indexes:
        out.append(
            IndexSchema(
                name=idx.get("name", ""),
                columns=tuple(idx.get("column_names", [])),
                unique=bool(idx.get("unique", False)),
            )
        )
    return tuple(out)


def normalize_unique_constraints(
    raw_constraints: list[dict],
) -> tuple[IndexSchema, ...]:
    """Normalize Inspector ``get_unique_constraints`` rows."""
    out = []
    for con in raw_constraints:
        out.append(
            IndexSchema(
                name=con.get("name", ""),
                columns=tuple(con.get("column_names", [])),
                unique=True,
            )
        )
    return tuple(out)


def normalize_foreign_keys(
    raw_fks: list[dict],
) -> tuple[ForeignKeySchema, ...]:
    """Normalize Inspector ``get_foreign_keys`` rows."""
    out = []
    for fk in raw_fks:
        referred = fk.get("referred_table", "")
        referred_cols = fk.get("referred_columns", [])
        out.append(
            ForeignKeySchema(
                name=fk.get("name"),
                columns=tuple(fk.get("constrained_columns", [])),
                referred_table=referred,
                referred_columns=tuple(referred_cols),
            )
        )
    return tuple(out)
