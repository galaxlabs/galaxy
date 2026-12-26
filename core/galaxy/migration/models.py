"""Immutable logical contracts for Galaxy schema migrations."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from galaxy.model.compiler import CompiledMetaBundle

RISK_ORDER = {"A": 0, "B": 1, "C": 2}


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


@dataclass(frozen=True)
class DesiredColumn:
    name: str
    logical_type: str
    nullable: bool
    default: Any = None
    precision: int | None = None
    scale: int | None = None
    indexed: bool = False
    unique: bool = False

    @property
    def fieldtype(self) -> str:
        return self.logical_type

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "logical_type": self.logical_type,
            "nullable": self.nullable,
            "default": self.default,
            "precision": self.precision,
            "scale": self.scale,
            "indexed": self.indexed,
            "unique": self.unique,
        }


@dataclass(frozen=True)
class DesiredSchema:
    site_fingerprint: str
    doctype: str
    table: str
    application: str
    schema_hash: str
    metadata_hash: str
    columns: tuple[DesiredColumn, ...]

    @classmethod
    def from_bundle(
        cls, bundle: CompiledMetaBundle, site_fingerprint: str
    ) -> DesiredSchema:
        storage = bundle.storage_schema
        if storage["storage_mode"] != "table" or not storage["table_name"]:
            raise ValueError(f"DocType {bundle.doctype!r} has no managed table")
        columns = tuple(
            DesiredColumn(
                name=column["fieldname"],
                logical_type=column["fieldtype"],
                nullable=bool(column["nullable"]),
                default=column["default"],
                precision=column["precision"],
                scale=column["scale"],
                indexed=bool(column["indexed"]),
                unique=bool(column["unique"]),
            )
            for column in storage["columns"]
        )
        return cls(
            site_fingerprint=site_fingerprint,
            doctype=bundle.doctype,
            table=storage["table_name"],
            application=bundle.application,
            schema_hash=bundle.schema_hash,
            metadata_hash=bundle.effective_metadata_hash,
            columns=columns,
        )

    def column_map(self) -> dict[str, DesiredColumn]:
        return {column.name: column for column in self.columns}

    def to_dict(self) -> dict[str, Any]:
        return {
            "site_fingerprint": self.site_fingerprint,
            "doctype": self.doctype,
            "table": self.table,
            "application": self.application,
            "schema_hash": self.schema_hash,
            "metadata_hash": self.metadata_hash,
            "columns": [column.to_dict() for column in self.columns],
        }


@dataclass(frozen=True)
class MigrationOperation:
    kind: str
    table: str
    risk: str
    column: DesiredColumn | None = None
    column_name: str | None = None
    name: str | None = None
    columns: tuple[str, ...] = ()
    unique: bool = False
    from_type: str | None = None
    from_nullable: bool | None = None
    warning: str | None = None
    supported: bool = True

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "kind": self.kind,
            "table": self.table,
            "risk": self.risk,
            "supported": self.supported,
        }
        if self.column is not None:
            result["column"] = self.column.to_dict()
        if self.column_name is not None:
            result["column_name"] = self.column_name
        if self.name is not None:
            result["name"] = self.name
        if self.columns:
            result["columns"] = list(self.columns)
        if self.unique:
            result["unique"] = True
        if self.from_type is not None:
            result["from_type"] = self.from_type
        if self.from_nullable is not None:
            result["from_nullable"] = self.from_nullable
        if self.warning is not None:
            result["warning"] = self.warning
        return result

    def dialect_payload(self, desired: DesiredSchema) -> dict[str, Any]:
        payload = self.to_dict()
        payload.pop("risk")
        payload.pop("supported")
        if self.kind == "create_table":
            payload["columns"] = [column.to_dict() for column in desired.columns]
        elif self.kind == "alter_nullability" and self.column is not None:
            payload["nullable"] = self.column.nullable
        elif self.kind == "alter_type" and self.column is not None:
            payload.update(
                {
                    "logical_type": self.column.logical_type,
                    "precision": self.column.precision,
                    "scale": self.column.scale,
                }
            )
        payload.pop("warning", None)
        payload.pop("from_type", None)
        payload.pop("from_nullable", None)
        return payload


@dataclass(frozen=True)
class SchemaDiff:
    desired_hash: str
    actual_hash: str
    operations: tuple[MigrationOperation, ...]


@dataclass(frozen=True)
class MigrationPlan:
    plan_hash: str
    site: str
    site_fingerprint: str
    dialect: str
    desired: tuple[DesiredSchema, ...]
    operations: tuple[MigrationOperation, ...]
    sql_preview: tuple[tuple[str, ...], ...]
    risk: str
    warnings: tuple[str, ...]
    required_backfill: bool
    lock_impact: str
    approval_required: bool
    actual_hash: str
    metadata_hash: str
    schema_hash: str
    generated_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class MigrationApproval:
    approved_by: str
    risk_b_approved: bool = False
    elevated_approved: bool = False
    step_up_authenticated: bool = False
    reason: str | None = None
    recovery_plan: str | None = None
    recovery_acknowledged: bool = False
    explicit_confirmation: bool = False


@dataclass(frozen=True)
class DataPatchRecord:
    patch_id: str
    application: str
    version: str
    status: str
    executed_by: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None


@dataclass(frozen=True)
class DriftReport:
    drifted: bool
    plan_hash: str
    operations: tuple[MigrationOperation, ...] = field(default_factory=tuple)
