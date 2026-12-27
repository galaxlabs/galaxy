"""Deterministic logical schema diff and migration planning."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime, timedelta

from galaxy.db.dialects.base import GalaxyDialect
from galaxy.db.introspection import ActualSchema, IndexSchema
from galaxy.migration.models import (
    RISK_ORDER,
    DesiredSchema,
    MigrationOperation,
    MigrationPlan,
    SchemaDiff,
    canonical_hash,
)


def _index_name(table: str, column: str, unique: bool) -> str:
    stem = re.sub(r"[^a-z0-9_]+", "_", f"{'uq' if unique else 'idx'}_{table}_{column}".lower())
    if len(stem) <= 63:
        return stem
    suffix = hashlib.sha256(stem.encode()).hexdigest()[:8]
    return f"{stem[:54]}_{suffix}"


def _type_family(value: str) -> str:
    upper = value.upper()
    if any(token in upper for token in ("INT", "NUMERIC", "DECIMAL", "FLOAT", "DOUBLE", "REAL")):
        return "numeric"
    if any(token in upper for token in ("CHAR", "TEXT")):
        return "text"
    if any(token in upper for token in ("TIME", "DATE")):
        return "datetime"
    return upper


def _matching_index(indexes: tuple[IndexSchema, ...], columns: tuple[str, ...], unique: bool) -> bool:
    return any(index.columns == columns and index.unique == unique for index in indexes)


_OPERATION_ORDER = {
    "create_table": 0,
    "add_column": 1,
    "alter_type": 2,
    "alter_nullability": 3,
    "drop_index": 4,
    "drop_column": 5,
    "create_index": 6,
}


def diff_schema(
    desired: DesiredSchema,
    actual: ActualSchema,
    dialect: GalaxyDialect,
    *,
    table_exists: bool,
    identity_safe: bool = False,
) -> SchemaDiff:
    operations: list[MigrationOperation] = []
    if not table_exists:
        operations.append(MigrationOperation("create_table", desired.table, "A"))
        actual_indexes: tuple[IndexSchema, ...] = ()
    else:
        desired_columns = desired.column_map()
        actual_columns = actual.column_map()
        for name in sorted(desired_columns.keys() - actual_columns.keys()):
            column = desired_columns[name]
            risk = "A" if column.nullable else "B"
            warning = (
                None if column.nullable else "NOT NULL requires an empty table, backfill, or staged migration"
            )
            operations.append(
                MigrationOperation("add_column", desired.table, risk, column=column, warning=warning)
            )
        for name in sorted(desired_columns.keys() & actual_columns.keys()):
            column = desired_columns[name]
            installed = actual_columns[name]
            expected_type = dialect.map_field_type(column)
            if not dialect.types_equivalent(expected_type, installed.type):
                compatible = _type_family(expected_type) == _type_family(installed.type)
                operations.append(
                    MigrationOperation(
                        "alter_type",
                        desired.table,
                        "B" if compatible else "C",
                        column=column,
                        column_name=name,
                        from_type=installed.type,
                        warning="type conversion requires data compatibility review",
                        supported=compatible,
                    )
                )
            if column.nullable != installed.nullable:
                is_verified_identity = (
                    identity_safe
                    and name in {"id", "name"}
                    and not column.nullable
                )
                risk = "A" if (column.nullable or is_verified_identity) else "B"
                warning = (
                    None
                    if risk == "A"
                    else "NOT NULL requires an empty table, backfill, or staged migration"
                )
                operations.append(
                    MigrationOperation(
                        "alter_nullability",
                        desired.table,
                        risk,
                        column=column,
                        column_name=name,
                        from_nullable=installed.nullable,
                        warning=warning,
                    )
                )
        for name in sorted(actual_columns.keys() - desired_columns.keys()):
            operations.append(
                MigrationOperation(
                    "drop_column",
                    desired.table,
                    "C",
                    column_name=name,
                    warning="dropping a column permanently removes stored data",
                )
            )
        actual_indexes = tuple(
            sorted(
                actual.indexes + actual.unique_constraints,
                key=lambda item: (item.name, item.columns, item.unique),
            )
        )

    desired_indexes: set[tuple[tuple[str, ...], bool]] = set()
    for column in sorted(desired.columns, key=lambda item: item.name):
        if column.unique or column.indexed:
            unique = column.unique
            columns = (column.name,)
            desired_indexes.add((columns, unique))
            if not _matching_index(actual_indexes, columns, unique):
                is_new_table_index = not table_exists
                is_verified_identity_idx = identity_safe and columns in {("id",), ("name",)}
                risk = "A" if (is_new_table_index or not unique or is_verified_identity_idx) else "B"
                operations.append(
                    MigrationOperation(
                        "create_index",
                        desired.table,
                        risk,
                        name=_index_name(desired.table, column.name, unique),
                        columns=columns,
                        unique=unique,
                        warning="unique index creation requires duplicate-value review" if risk == "B" else None,
                    )
                )
    for index in actual_indexes:
        if index.name and (index.columns, index.unique) not in desired_indexes:
            operations.append(
                MigrationOperation(
                    "drop_index",
                    desired.table,
                    "C",
                    name=index.name,
                    columns=index.columns,
                    unique=index.unique,
                    warning="dropping an index can remove uniqueness or affect performance",
                )
            )

    operations.sort(
        key=lambda operation: (
            operation.table,
            _OPERATION_ORDER[operation.kind],
            operation.column_name or "",
            operation.name or "",
        )
    )
    return SchemaDiff(desired.schema_hash, actual.signature(), tuple(operations))


def build_plan(
    site: str,
    site_fingerprint: str,
    dialect: GalaxyDialect,
    desired: tuple[DesiredSchema, ...],
    diffs: tuple[SchemaDiff, ...],
    *,
    ttl_seconds: int = 900,
    now: datetime | None = None,
) -> MigrationPlan:
    operations = tuple(operation for diff in diffs for operation in diff.operations)
    desired_by_table = {schema.table: schema for schema in desired}
    sql_preview = tuple(
        tuple(
            dialect.compile_migration_operation(operation.dialect_payload(desired_by_table[operation.table]))
        )
        for operation in operations
    )
    risk = max((operation.risk for operation in operations), key=RISK_ORDER.get, default="A")
    actual_hash = canonical_hash([diff.actual_hash for diff in diffs])
    metadata_hash = canonical_hash([schema.metadata_hash for schema in desired])
    schema_hash = canonical_hash([schema.schema_hash for schema in desired])
    payload = {
        "site": site,
        "site_fingerprint": site_fingerprint,
        "dialect": dialect.name(),
        "desired": [schema.to_dict() for schema in desired],
        "actual_hash": actual_hash,
        "operations": [operation.to_dict() for operation in operations],
    }
    generated_at = now or datetime.now(UTC)
    return MigrationPlan(
        plan_hash=canonical_hash(payload),
        site=site,
        site_fingerprint=site_fingerprint,
        dialect=dialect.name(),
        desired=desired,
        operations=operations,
        sql_preview=sql_preview,
        risk=risk,
        warnings=tuple(operation.warning for operation in operations if operation.warning),
        required_backfill=any(
            operation.kind in {"add_column", "alter_nullability"}
            and operation.column is not None
            and not operation.column.nullable
            for operation in operations
        ),
        lock_impact="exclusive migration lock; DDL may lock affected tables",
        approval_required=risk in {"B", "C"},
        actual_hash=actual_hash,
        metadata_hash=metadata_hash,
        schema_hash=schema_hash,
        generated_at=generated_at,
        expires_at=generated_at + timedelta(seconds=ttl_seconds),
    )
